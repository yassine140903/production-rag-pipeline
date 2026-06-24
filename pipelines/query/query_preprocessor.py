import re


def preprocess_query(query: str) -> dict:
    result = {
        "clean_query": query,
        "article_filter": None,
    }

    match = re.search(r"article\s+(\d+)", query, re.IGNORECASE)
    if match:
        result["article_filter"] = int(match.group(1))

    return result