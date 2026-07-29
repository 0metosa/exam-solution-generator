"""Search service — Baidu (primary) + Bing (optional fallback)."""

from backend.app.config import BING_API_KEY, BING_ENDPOINT


def search_web(query: str, count: int = 3) -> list[dict]:
    """
    Search for problem-related content.
    Tries Baidu first, falls back to Bing if key is configured.

    Returns list of dicts with keys: name, url, snippet
    """
    results = _search_baidu(query, count)
    if not results and BING_API_KEY:
        results = _search_bing(query, count)
    return results


def search_all(queries: list[str], total: int = 8) -> list[dict]:
    """Run all queries, merge, deduplicate, and prioritize educational sites."""
    EDU_DOMAINS = ['wenku.baidu.com', 'zhidao.baidu.com', 'zybang.com',
                   'jyeoo.com', 'easylearn.baidu.com', 'baidu.com/edu']

    def score(r):
        url = r.get("url", "")
        snippet = r.get("snippet", "")
        name = r.get("name", "")
        s = 0
        for d in EDU_DOMAINS:
            if d in url:
                s += 10
        # Prefer results with 解析/答案/解答 in title
        for kw in ['解析', '答案', '解答', '详解']:
            if kw in name:
                s += 3
        # Prefer longer snippets (more content)
        s += min(len(snippet) // 50, 3)
        return s

    seen_urls = set()
    all_results = []
    per_query = max(2, total // max(len(queries), 1))
    for q in queries:
        for r in search_web(q, per_query):
            url = r.get("url", "")
            if url and url not in seen_urls:
                seen_urls.add(url)
                all_results.append(r)

    # Sort by score, take top
    all_results.sort(key=score, reverse=True)
    return all_results[:total]


def _search_baidu(query: str, count: int = 5) -> list[dict]:
    """Search using Baidu — direct HTTP with HTML parsing for better results."""
    import requests
    import re
    from urllib.parse import quote

    try:
        url = f"https://www.baidu.com/s?wd={quote(query)}&rn={count}"
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "zh-CN,zh;q=0.9",
        }
        resp = requests.get(url, headers=headers, timeout=10)
        resp.encoding = "utf-8"
        html = resp.text

        results = []
        # Match result blocks: title + abstract
        blocks = re.findall(
            r'<a[^>]*href="(http[^"]+)"[^>]*>(.*?)</a>.*?<span[^>]*class="content-right[^"]*">(.*?)</span>',
            html, re.DOTALL
        )
        for url, title, snippet in blocks[:count]:
            title_clean = re.sub(r'<[^>]+>', '', title).strip()
            snippet_clean = re.sub(r'<[^>]+>', '', snippet).strip()
            if title_clean and len(title_clean) > 3:
                results.append({
                    "name": title_clean,
                    "url": url,
                    "snippet": snippet_clean,
                })

        # Fallback: try simpler pattern
        if not results:
            items = re.findall(r'<h3[^>]*>.*?<a[^>]*href="(http[^"]+)".*?>(.+?)</a>', html, re.DOTALL)
            for url, title in items[:count]:
                title_clean = re.sub(r'<[^>]+>', '', title).strip()
                if title_clean and len(title_clean) > 3:
                    results.append({
                        "name": title_clean,
                        "url": url,
                        "snippet": "",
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
    """Build search queries for finding exact problem matches.

    Strategy: short, targeted queries for better Baidu results.
    """
    import re

    queries = []
    subject_prefix = f"高中{subject} " if subject else ""

    # Clean: strip markers like (1)(2), 4., etc.
    clean = re.sub(r'\d+[\.\、]', '', problem_text)
    clean = re.sub(r'\（[一二三1-9]）|\s*\([1-9]\)', '', clean)
    clean = re.sub(r'\s+', ' ', clean).strip()

    # Query 1: Core function expression (most discriminative)
    func_match = re.search(r'[fxgh]\s*\([^)]+\)\s*=\s*[^，。;]+', clean)
    if func_match:
        core = func_match.group(0).strip()
        queries.append(f"{subject_prefix}{core}")

    # Query 2: First sentence + subject
    first = clean.split('。')[0].strip()[:80]
    if first and len(first) > 10:
        queries.append(f"{subject_prefix}{first}")

    # Query 3: Key topics combined
    topics = re.findall(r'(奇偶性|单调|值域|定义域|周期|对称|导数|极值|最值|判断|证明|求)', clean)
    if topics and func_match:
        topic_str = ' '.join(dict.fromkeys(topics))
        queries.append(f"{subject_prefix}{func_match.group(0)} {topic_str}")

    return queries[:3]
