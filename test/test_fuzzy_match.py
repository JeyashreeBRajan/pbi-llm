from difflib import get_close_matches
from typing import List, Tuple

from rapidfuzz import process, fuzz

def find_closest_columns(
    user_question: str,
    schema_columns: List[str],
    top_k: int = 3,
    cutoff: float = 70,
    debug: bool = False
):
    # Direct overlap
    question_words = user_question.lower().split()
    direct_matches = [col for col in schema_columns if any(w in col.lower() for w in question_words)]
    if direct_matches:
        if debug:
            print(f"[DEBUG] Direct matches: {direct_matches}")
        return direct_matches[:top_k], []

    # Fuzzy (token-based)
    results = process.extract(user_question, schema_columns, scorer=fuzz.token_sort_ratio, limit=top_k)
    if debug:
        print(f"[DEBUG] Input='{user_question}', results={results}")

    suggestions = [col for col, score, _ in results if score >= cutoff]
    return ([], suggestions) if suggestions else ([], [])


schema_cols = ["'Sheet1'[Sales]", "'Sheet1'[Order Sales YTD]", "'Sheet1'[CustomerName]"]

# Try different terms
print(find_closest_columns("revenue", schema_cols, top_k=5, cutoff=0.5, debug=True))
print(find_closest_columns("turnover", schema_cols, top_k=5, cutoff=0.6, debug=True))
print(find_closest_columns("sales", schema_cols, top_k=5, cutoff=0.8, debug=True))
print(find_closest_columns("toy", schema_cols, top_k=5, cutoff=0.5, debug=True))
