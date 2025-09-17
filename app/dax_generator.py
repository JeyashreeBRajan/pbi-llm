import re
from difflib import get_close_matches, SequenceMatcher
from typing import Dict, List, Optional
#from app.fuzzy_matcher import find_closest_column

# --- Helpers ---------------------------------------------------------------

def _normalize(s: str) -> str:
    return re.sub(r'[^a-z0-9]', '', s.lower()) if s else ""

def _extract_columns(schema: dict):
    """Extract fully qualified column info from schema, with numeric/temporal flags."""
    cols = []
    for t in schema.get("tables", []):
        tname = t.get("Name") or t.get("name")
        for c in t.get("columns", []):
            cname = c.get("Name") or c.get("name")
            if not tname or not cname:
                continue

            raw_dtype = (c.get("DataType") or c.get("datatype") or c.get("ExplicitDataType") or "") 
            dtype = str(raw_dtype).lower()
            norm = _normalize(cname)

            # numeric?
            is_numeric = any(x in dtype for x in ["int", "decimal", "double", "float", "currency", "number", "numeric"])
            if not is_numeric:
                if any(tok in norm for tok in ["sales","amount","price","cost","total","qty","quantity","profit","value","units","count"]):
                    is_numeric = True

            # temporal?
            is_temporal = any(x in dtype for x in ["date","time","datetime","timestamp"])
            if any(tok in norm for tok in ["date","day","month","year","quarter","week","time"]):
                is_temporal = True

            cols.append({
                "table": tname,
                "column": cname,
                "full": f"'{tname}'[{cname}]",
                "norm": norm,
                "DataType": dtype,
                "is_numeric": is_numeric,
                "is_temporal": is_temporal
            })
    return cols


def _get_suggestions(term: str, columns: List[dict], topn: int = 3) -> List[str]:
    """Return top-N close matches for a missing column."""
    schema_col_names = [c["column"] for c in columns]
    return get_close_matches(term, schema_col_names, n=topn, cutoff=0.5)


def _detect_agg(ql):
    if "average" in ql or "mean" in ql:
        return "AVERAGE", False
    if "count distinct" in ql or "distinct count" in ql:
        return "DISTINCTCOUNT", False
    if "count" in ql:
        return "COUNT", True  # count rows
    if "max" in ql or "highest" in ql:
        return "MAX", False
    if "min" in ql or "lowest" in ql:
        return "MIN", False
    return "SUM", False  # default


def _detect_topn(ql):
    m = re.search(r'\btop\s+(\d+)', ql)
    if m:
        return int(m.group(1)), "DESC"
    m = re.search(r'\bbottom\s+(\d+)', ql)
    if m:
        return int(m.group(1)), "ASC"
    return None, None


# --- Main Function ---------------------------------------------------------

from sentence_transformers import SentenceTransformer
from fuzzywuzzy import fuzz
import numpy as np

import logging
logger = logging.getLogger(__name__)

# Load model once
model = SentenceTransformer('all-MiniLM-L6-v2')

def find_best_column_matches(
    question: str, 
    column_list: list, 
    top_k: int = 3, 
    threshold: float = 0.6):
    
    print("🟢 find_best_column_matches started...")
    print(f"Question: {question}")
    print(f"Column list: {column_list[:10]}... total={len(column_list)}")  # only show first 10

    if not column_list or not question:
        print("❌ Empty question or column list")
        return []

    # Encode question and columns
    question_emb = model.encode([question])[0]
    column_embs = model.encode(column_list)

    results = []
    for i, col in enumerate(column_list):
        # 1️⃣ Cosine similarity
        cos_sim = np.dot(question_emb, column_embs[i]) / (
            np.linalg.norm(question_emb) * np.linalg.norm(column_embs[i])
        )
        # 2️⃣ Fuzzy similarity
        fuzz_sim = fuzz.token_set_ratio(question, col) / 100.0

        # Combine scores (weighted avg)
        score = 0.7 * cos_sim + 0.3 * fuzz_sim
        results.append((col, score))
        print(f"[Debug] Column: {col}, Cosine: {cos_sim:.3f}, Fuzzy: {fuzz_sim:.3f}, Score: {score:.3f}")

    # Sort by score descending
    results.sort(key=lambda x: x[1], reverse=True)
    print(f"Sorted results: {results[:top_k]}")

    # Filter by threshold
    filtered = [r for r in results if r[1] >= threshold]
    print(f"Filtered (threshold {threshold}): {filtered}")

    return filtered[:top_k]



def generate_dax_from_schema(
    question: str, 
    schema: dict, 
    measure_hint_col: Optional[str] = None
) -> dict:
    """
    Generate DAX from natural language + schema.
    If measure_hint_col is provided, prioritize it as the measure.
    """
    try:
        ql = question.lower()
        columns = _extract_columns(schema)
        if not columns:
            return {"success": False, "answer": "Schema has no columns.", "dax_query": ""}

        # Avoid IDs as measures
        id_like = {"id","rowid","orderid","customerid","productid","employeeid","userid"}
        avoid_group_norms = {c["norm"] for c in columns if any(tok in c["norm"] for tok in id_like)}

        # Detect grouping (by <something>)
        group_hint = None
        m_by = re.search(r'\bby\s+([a-z0-9 _\-]+)', ql)
        if m_by:
            group_hint = re.split(r'(?:,| and |\.)', m_by.group(1).strip())[0]

        grouping_col = None
        if group_hint:
            grouping_col = next((c for c in columns if group_hint in c["norm"] and c["norm"] not in avoid_group_norms), None)
        # fallback: pick date/time/category
        if not grouping_col:
            grouping_col = next((c for c in columns if any(k in c["norm"] for k in ["year","month","date","category","region","customer","product"]) and c["norm"] not in avoid_group_norms), None)

        # Aggregation
        agg_func, count_rows_mode = _detect_agg(ql)
        # Measure column
        measure_col = None
        if not count_rows_mode:
            if measure_hint_col:
                # 🔹 Lookup the resolved column from schema columns
                measure_col = next((c for c in columns if c["full"] == measure_hint_col), None)
                logger.info(f"[Hint Applied] Using measure hint column: {measure_col}")
            # fallback: pick first numeric not temporal not grouping
            if not measure_col:
                candidates = [c for c in columns if c["is_numeric"] and not c["is_temporal"] and (not grouping_col or c["full"] != grouping_col["full"]) and c["norm"] not in avoid_group_norms]
                if candidates:
                    measure_col = candidates[0]
            if not measure_col:
                count_rows_mode = True  # fallback to COUNTROWS

        # TopN
        topn_n, order_dir = _detect_topn(ql)

        # Build measure expression
        if count_rows_mode:
            fact_table = (measure_col["table"] if measure_col else columns[0]["table"])
            measure_expr = f"COUNTROWS('{fact_table}')"
            label = "Row Count"
        else:
            label_map = {"SUM":"Total","AVERAGE":"Average","COUNT":"Count","DISTINCTCOUNT":"Distinct Count","MAX":"Max","MIN":"Min"}
            label = f"{label_map.get(agg_func,'Value')} {measure_col['column']}"
            measure_expr = f"{agg_func}({measure_col['full']})"

        # Build DAX query
        if grouping_col:
            summarize = f"SUMMARIZECOLUMNS(\n    {grouping_col['full']},\n    \"{label}\", {measure_expr}\n)"
        else:
            summarize = f"ROW(\"{label}\", {measure_expr})"

        if topn_n:
            order = order_dir or "DESC"
            dax_query = f"EVALUATE\nTOPN(\n    {topn_n},\n    {summarize},\n    [{label}],\n    {order}\n)"
        else:
            dax_query = "EVALUATE\n" + summarize

        return {"success": True, "answer": label, "dax_query": dax_query, "used_columns": [measure_col["full"]] if measure_col else []}

    except Exception as e:
        return {"success": False, "answer": f"Error: {e}", "dax_query": ""}