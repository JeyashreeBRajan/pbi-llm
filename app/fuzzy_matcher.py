from difflib import get_close_matches
from typing import List, Tuple

def find_closest_columns(
    user_question: str,
    schema_columns: List[str],
    top_k: int = 3,
    cutoff: float = 0.75
) -> Tuple[List[str], List[str]]:
    """
    Return best matches and suggestions separately.
    """
    question_words = user_question.lower().split()
    direct_matches = set()

    # Direct word overlap
    for col in schema_columns:
        col_lower = col.lower()
        for word in question_words:
            if word in col_lower:
                direct_matches.add(col)

    if direct_matches:
        return list(direct_matches)[:top_k], []

    # Fallback: fuzzy match
    suggestions = get_close_matches(user_question, schema_columns, n=top_k, cutoff=cutoff)

    if suggestions:
        return [], suggestions  # no strong match, but give hints
    else:
        return [], []  # nothing found
