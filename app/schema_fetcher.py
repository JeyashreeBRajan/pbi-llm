from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import Dict, List
import clr
import os
import json
import logging
from datetime import datetime

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

# -----------------------
# ADOMD.NET setup
# -----------------------
dll_path = r"C:\Program Files\Microsoft.NET\ADOMD.NET\160\Microsoft.AnalysisServices.AdomdClient.dll"
os.environ["PATH"] += os.pathsep + os.path.dirname(dll_path)
clr.AddReference(dll_path)

from pyadomd import Pyadomd

def fetch_semantic_model_schema(workspace: str, dataset: str):
    """
    Fetches semantic model schema (tables, columns, relationships) dynamically from Power BI XMLA endpoint.
    """
    conn_str = (
        f"Data Source=powerbi://api.powerbi.com/v1.0/myorg/{workspace};"
        f"Initial Catalog={dataset};"
    )

    schema = {"tables": [], "relationships": []}

    with Pyadomd(conn_str) as conn:
        # --- 1️⃣ Tables ---
        with conn.cursor().execute("SELECT * FROM $SYSTEM.TMSCHEMA_TABLES") as cursor:
            tbl_desc = [col[0] for col in cursor.description]
            tables_raw = cursor.fetchall()

        tables = []
        for row in tables_raw:
            row_dict = dict(zip(tbl_desc, row))
            tables.append({
                "ID": row_dict.get("ID"),
                "Name": row_dict.get("Name") or row_dict.get("ExplicitName"),
                "columns": []
            })
        schema["tables"] = tables

        # --- 2️⃣ Columns ---
        with conn.cursor().execute("SELECT * FROM $SYSTEM.TMSCHEMA_COLUMNS") as cursor:
            col_desc = [col[0] for col in cursor.description]
            cols_raw = cursor.fetchall()

            for row in cols_raw:
                row_dict = dict(zip(col_desc, row))
                table_id = row_dict.get("TableID")

                for t in schema["tables"]:
                    if t["ID"] == table_id:
                        t["columns"].append({
                            "ID": row_dict.get("ID"),
                            "Name": row_dict.get("Name") or row_dict.get("ExplicitName"),
                            "DataType": row_dict.get("DataType") or row_dict.get("ExplicitDataType")
                        })

        # --- 3️⃣ Relationships ---
        with conn.cursor().execute("SELECT * FROM $SYSTEM.TMSCHEMA_RELATIONSHIPS") as cursor:
            rel_desc = [col[0] for col in cursor.description]
            rels_raw = cursor.fetchall()

            for row in rels_raw:
                row_dict = dict(zip(rel_desc, row))
                schema["relationships"].append({
                    "FromTableID": row_dict.get("FromTableID"),
                    "FromColumnID": row_dict.get("FromColumnID"),
                    "ToTableID": row_dict.get("ToTableID"),
                    "ToColumnID": row_dict.get("ToColumnID")
                })

    # -----------------------
    # 🔎 Build lookup dicts for name resolution
    # -----------------------
    table_lookup = {t["ID"]: t["Name"] for t in schema["tables"]}
    column_lookup = {}
    for t in schema["tables"]:
        for c in t["columns"]:
            column_lookup[c["ID"]] = f"{t['Name']}.{c['Name']}"

    # -----------------------
    # 📊 Debug prints
    # -----------------------
    print("\n📊 Schema Debug:")
    for t in schema["tables"]:
        print(f"  Table: {t['Name']}")
        for c in t["columns"]:
            print(f"    - Column: {c['Name']} ({c['DataType']})")

    print("  🔗 Relationships:")
    for r in schema["relationships"]:
        from_table = table_lookup.get(r["FromTableID"], f"UnknownTable[{r['FromTableID']}]")
        to_table = table_lookup.get(r["ToTableID"], f"UnknownTable[{r['ToTableID']}]")
        from_col = column_lookup.get(r["FromColumnID"], f"UnknownCol[{r['FromColumnID']}]")
        to_col = column_lookup.get(r["ToColumnID"], f"UnknownCol[{r['ToColumnID']}]")

        print(f"    {from_col} → {to_col} ({from_table} → {to_table})")

    print("📊 End Schema Debug\n")
    return schema

def clean_schema(schema: dict) -> dict:
    """
    Clean and normalize schema:
      - Remove system tables
      - Map datatype codes → human-readable
      - Relationships use lowercase keys
      - Tables/columns use lowercase keys consistently
      - Add derived columns for date types (Year, Month, Quarter)
    """
    datatype_map = {
        1: "boolean",
        2: "string",
        3: "binary",
        4: "date",
        5: "time",
        6: "integer",
        7: "bigint",
        8: "decimal",
        9: "datetime"
    }

    ignore_prefixes = (
        "LocalDateTable", "DateTableTemplate", "DateTable",
        "RowNumber-", "None"
    )

    cleaned = {"tables": [], "relationships": []}
    table_id_map = {}
    col_id_map = {}

    # --- Build cleaned tables ---
    for t in schema.get("tables", []):
        t_name = t.get("Name") or t.get("ExplicitName")
        if not t_name or any(t_name.startswith(p) for p in ignore_prefixes):
            continue

        new_table = {"name": t_name, "columns": []}
        table_id_map[t.get("ID")] = t_name

        for c in t.get("columns", []):
            c_name = c.get("Name") or c.get("ExplicitName")
            if not c_name:
                continue

            dtype = datatype_map.get(c.get("DataType"), f"unknown({c.get('DataType')})")
            new_table["columns"].append({
                "name": c_name,
                "datatype": dtype
            })

            col_id_map[c.get("ID")] = {"table": t_name, "name": c_name}

            # --- Add derived date columns ---
            if dtype.lower() == "date":
                for part in ["Year", "Month", "Quarter"]:
                    new_table["columns"].append({
                        "name": f"{c_name} {part}",
                        "datatype": "Integer"
                    })

        if new_table["columns"]:
            cleaned["tables"].append(new_table)

    # --- Build cleaned relationships ---
    for r in schema.get("relationships", []):
        from_table = table_id_map.get(r.get("FromTableID"))
        to_table = table_id_map.get(r.get("ToTableID"))

        from_col = col_id_map.get(r.get("FromColumnID"))
        to_col = col_id_map.get(r.get("ToColumnID"))

        if from_table and to_table and from_col and to_col:
            cleaned["relationships"].append({
                "from_table": from_table,
                "from_column": from_col["name"],
                "to_table": to_table,
                "to_column": to_col["name"]
            })

    return cleaned

# -------------------------
# Schema caching helpers
# -------------------------
def get_schema_cache_file(dataset: str) -> str:
    """Return cache filename using dataset + current date."""
    today = datetime.now().strftime("%Y%m%d")  # e.g., 20250912
    return f"schema_cache_{dataset}_{today}.json"

def load_schema_from_cache(dataset: str) -> dict:
    """Load schema if cache exists, else return None."""
    cache_file = get_schema_cache_file(dataset)
    if os.path.exists(cache_file):
        logger.info(f"📂 Loading schema from cache: {cache_file}")
        with open(cache_file, "r", encoding="utf-8") as f:
            return json.load(f)
    return None


def save_schema_to_cache(dataset: str, schema: dict) -> None:
    """Save schema to cache file."""
    cache_file = get_schema_cache_file(dataset)
    with open(cache_file, "w", encoding="utf-8") as f:
        json.dump(schema, f, indent=2)
    logger.info(f"✅ Schema cached at {cache_file}")


def get_or_load_schema(workspace: str, dataset: str, force_refresh: bool = False) -> dict:
    """
    Load schema from cache if available (and not force_refresh),
    else fetch from XMLA and cache it.
    """
    if not force_refresh:
        schema = load_schema_from_cache(dataset)
        if schema:
            return schema

    # Else fetch from XMLA
    logger.info("🔄 Fetching schema from XMLA endpoint...")
    raw_schema = fetch_semantic_model_schema(workspace, dataset)
    schema = clean_schema(raw_schema)
    save_schema_to_cache(dataset, schema)
    return schema

# -------------------------
# Unit Test
# -------------------------
if __name__ == "__main__":
    # 🔹 Replace with your actual workspace and dataset
    workspace = "PBI_Automation_Testing"
    dataset = "SalesAnalysis"

    print(f"📡 Fetching schema for Workspace: {workspace}, Dataset: {dataset}")

    raw_schema = fetch_semantic_model_schema(workspace, dataset)
    schema = clean_schema(raw_schema)

    file_path = save_schema_to_cache(dataset, schema)