from __future__ import annotations

from typing import Dict, List


def search_web_no_key(query: str, max_results: int = 4) -> List[Dict[str, str]]:
    clean_query = query.strip()
    if not clean_query:
        return []

    try:
        from duckduckgo_search import DDGS
    except ImportError:
        return []

    results: List[Dict[str, str]] = []
    try:
        with DDGS() as ddgs:
            for row in ddgs.text(clean_query, max_results=max_results):
                results.append(
                    {
                        "title": str(row.get("title", "")).strip(),
                        "href": str(row.get("href", "")).strip(),
                        "body": str(row.get("body", "")).strip(),
                    }
                )
    except Exception:
        return []

    return results


def format_search_context(results: List[Dict[str, str]]) -> str:
    if not results:
        return ""
    lines = ["[Резултати от уеб търсене (DuckDuckGo):]"]
    for idx, item in enumerate(results, 1):
        lines.append(f"{idx}. {item['title']} ({item['href']})\n   {item['body']}")
    return "\n".join(lines)
