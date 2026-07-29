"""Search service — Baidu (primary) + Bing (optional fallback)."""

from backend.app.config import BING_API_KEY, BING_ENDPOINT


def search_web(query: str, count: int = 5) -> list[dict]:
    """
    Search for problem-related content.
    Tries Baidu first, falls back to Bing if key is configured.

    Returns list of dicts with keys: name, url, snippet
    """
    # Try Baidu (works in China, no key needed)
    results = _search_baidu(query, count)
    if results:
        return results

    # Fallback: Bing (requires API key)
    if BING_API_KEY:
        return _search_bing(query, count)

    return []


def _search_baidu(query: str, count: int = 5) -> list[dict]:
    """Search using Baidu."""
    try:
        from baidusearch.baidusearch import search as baidu_search
        raw = baidu_search(query, num_results=count)
        results = []
        for r in raw:
            results.append({
                "name": r.get("title", ""),
                "url": r.get("url", ""),
                "snippet": r.get("abstract", ""),
            })
        return results
    except Exception as e:
        print(f"Baidu search error: {e}")
        return []


def _search_bing(query: str, count: int = 5) -> list[dict]:
    """Search using Bing API."""
    import requests
    headers = {"Ocp-Apim-Subscription-Key": BING_API_KEY}
    params = {"q": query, "count": count, "mkt": "zh-CN", "textFormat": "Raw"}
    try:
        resp = requests.get(BING_ENDPOINT, headers=headers, params=params, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        results = []
        for item in data.get("webPages", {}).get("value", []):
            results.append({
                "name": item.get("name", ""),
                "url": item.get("url", ""),
                "snippet": item.get("snippet", ""),
            })
        return results
    except Exception as e:
        print(f"Bing search error: {e}")
        return []


def build_search_queries(problem_text: str, subject: str = "") -> list[str]:
    """Build multiple search queries from problem text to increase hit rate."""
    import re

    queries = []

    # Query 1: keywords from problem
    keywords = re.findall(r'[\u4e00-\u9fa5]{2,}', problem_text)
    unique_kw = list(dict.fromkeys(keywords))[:6]
    if unique_kw:
        q = " ".join(unique_kw)
        if subject:
            q = f"高中{subject} {q}"
        queries.append(f"{q} 解析")

    # Query 2: first sentence
    first = problem_text.split("。")[0].strip()[:80]
    if first and len(first) > 5:
        q = first
        if subject:
            q = f"高中{subject} {q}"
        queries.append(f"{q} 解析 答案")

    return queries[:2]
