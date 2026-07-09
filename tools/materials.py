import logging

from config import MAX_FETCH_URLS, MAX_SEARCH_QUERIES
from utils.search_queries import build_fallback_queries, build_search_queries
from schemas.models import (
    ConferenceIntent,
    MaterialItem,
    MaterialsBundle,
    SearchResult,
    SearchStrategy,
    SourceType,
)
from skills.conference_search import ConferenceSearchSkill
from tools import arxiv_search, fetch_url, web_search  # noqa: F401
from tools.registry import get_fetch_tool, get_search_tool

logger = logging.getLogger(__name__)

_conference_skill = ConferenceSearchSkill()

_BLOCKED_DOMAINS = (
    "fifa.com", "calendar-365.com", "ocb.com", "omni.vn",
    "omnicorp.ocb", "wikipedia.org/wiki/2026", "world-cup",
    "reddit.com", "foodnetwork.com", "porn", "tiktok",
)

_PREFERRED_DOMAINS = (
    "aclanthology.org", "arxiv.org", "openreview.net", "aclweb.org",
    "paperswithcode.com", "github.com", "huggingface.co", "semanticscholar.org",
    "research.google", "microsoft.com", "openai.com", "anthropic.com",
)


def _is_relevant_url(url: str) -> bool:
    lower = url.lower()
    if not lower.startswith(("http://", "https://")):
        return False
    return not any(d in lower for d in _BLOCKED_DOMAINS)


def _score_result(result: SearchResult) -> int:
    lower = (result.url + result.title + result.snippet).lower()
    score = 0
    for d in _PREFERRED_DOMAINS:
        if d in lower:
            score += 10
    if any(b in lower for b in _BLOCKED_DOMAINS):
        score -= 100
    return score


def _search_all(
    query: str,
    max_web: int = 4,
    max_arxiv: int = 3,
    *,
    web_only: bool = False,
) -> list[SearchResult]:
    results: list[SearchResult] = []
    arxiv_tool = get_search_tool("arxiv_search")
    web_tool = get_search_tool("web_search")

    if web_tool:
        try:
            results.extend(web_tool(query, max_results=max_web))
        except RuntimeError as e:
            logger.warning("Web 搜索失败 %s: %s", query, e)

    if not web_only and arxiv_tool:
        try:
            results.extend(arxiv_tool(query, max_results=max_arxiv))
        except RuntimeError as e:
            logger.warning("arXiv 搜索失败 %s: %s", query, e)

    return results


def _gather_conference_papers(intent: ConferenceIntent) -> MaterialsBundle:
    return _conference_skill.run(intent)


def _gather_once(queries: list[str], max_urls: int) -> MaterialsBundle:
    queries = [q.strip() for q in queries if q.strip()][:MAX_SEARCH_QUERIES]
    if not queries:
        return MaterialsBundle()

    seen_urls: set[str] = set()
    all_results: list[SearchResult] = []

    for query in queries:
        logger.info("检索: %s", query)
        web_only = query.startswith("site:")
        prefer_academic = web_only or "paper" in query.lower() or "acl" in query.lower()
        batch: list[SearchResult] = []
        for r in _search_all(query, web_only=web_only):
            if r.url and r.url not in seen_urls and _is_relevant_url(r.url):
                seen_urls.add(r.url)
                batch.append(r)
        batch.sort(key=_score_result, reverse=True)
        if prefer_academic:
            academic = [r for r in batch if _score_result(r) > 0]
            batch = academic if academic else batch
        all_results.extend(batch)

    fetch_tool = get_fetch_tool("fetch_url")
    items: list[MaterialItem] = []

    for i, result in enumerate(all_results[:max_urls]):
        content = ""
        if fetch_tool and result.url:
            try:
                content = fetch_tool(result.url)
            except (RuntimeError, ValueError) as e:
                logger.info("抓取降级 %s: %s", result.url, e)
                content = result.snippet

        if not content.strip():
            content = result.snippet

        items.append(MaterialItem(
            index=i + 1,
            title=result.title,
            url=result.url,
            source_type=result.source_type,
            snippet=result.snippet,
            content=content[:4000] if content else "",
        ))

    return MaterialsBundle(items=items, queries_used=queries)


def gather_materials(
    queries: list[str],
    max_urls: int = MAX_FETCH_URLS,
    *,
    user_message: str = "",
    search_strategy: SearchStrategy = SearchStrategy.GENERAL,
    conference_intent: ConferenceIntent | None = None,
) -> MaterialsBundle:
    """聚合检索结果；会议模式走 ACL Anthology 专用通道。"""
    if search_strategy == SearchStrategy.CONFERENCE_PAPERS and conference_intent:
        return _gather_conference_papers(conference_intent)

    bundle = _gather_once(queries, max_urls)
    if bundle.items:
        return bundle

    if not user_message:
        logger.warning("首轮检索无结果，queries=%s", queries)
        return bundle

    fallback = build_fallback_queries(user_message, bundle.queries_used)
    if not fallback:
        return bundle

    logger.info("首轮无结果，备用检索: %s", fallback)
    retry = _gather_once(fallback, max_urls)
    if retry.items:
        retry.queries_used = bundle.queries_used + retry.queries_used
        return retry

    rebuilt = build_search_queries(user_message)
    if rebuilt and {q.lower() for q in rebuilt} != {q.lower() for q in bundle.queries_used + fallback}:
        logger.info("二次无结果，重建检索: %s", rebuilt)
        final = _gather_once(rebuilt, max_urls)
        if final.items:
            final.queries_used = bundle.queries_used + fallback + final.queries_used
            return final

    return bundle
