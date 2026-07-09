import logging

import httpx

from config import TAVILY_API_KEY
from schemas.models import SearchResult
from tools.registry import infer_source_type, register_search_tool

logger = logging.getLogger(__name__)


def _search_tavily(query: str, max_results: int) -> list[SearchResult]:
    resp = httpx.post(
        "https://api.tavily.com/search",
        json={
            "api_key": TAVILY_API_KEY,
            "query": query,
            "max_results": max_results,
            "search_depth": "basic",
        },
        timeout=20,
    )
    resp.raise_for_status()
    data = resp.json()
    results = []
    for item in data.get("results", []):
        url = item.get("url", "")
        results.append(SearchResult(
            title=item.get("title", ""),
            url=url,
            snippet=item.get("content", "")[:500],
            source_type=infer_source_type(url),
        ))
    return results


def _search_duckduckgo(query: str, max_results: int) -> list[SearchResult]:
    from duckduckgo_search import DDGS

    results = []
    with DDGS() as ddgs:
        for item in ddgs.text(query, max_results=max_results):
            url = item.get("href", "")
            results.append(SearchResult(
                title=item.get("title", ""),
                url=url,
                snippet=item.get("body", "")[:500],
                source_type=infer_source_type(url),
            ))
    return results


@register_search_tool("web_search")
def web_search(query: str, max_results: int = 5) -> list[SearchResult]:
    try:
        if TAVILY_API_KEY:
            return _search_tavily(query, max_results)
        return _search_duckduckgo(query, max_results)
    except httpx.HTTPError as e:
        logger.error("Web 搜索 HTTP 错误: %s", e)
        raise
    except Exception as e:
        logger.error("Web 搜索失败: %s", e)
        raise RuntimeError(f"Web 搜索失败: {e}") from e
