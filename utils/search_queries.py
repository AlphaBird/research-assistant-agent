"""通用 Web/arXiv 检索关键词构建（会议意图识别见 skills.conference_search）。"""

import re

from config import MAX_SEARCH_QUERIES
from skills.conference_search.venues import find_venue

_TOPIC_KEYWORDS: list[tuple[tuple[str, ...], str]] = [
    (("llm agent", "agent", "智能体", "代理"), "LLM agent"),
    (("多模态", "multimodal", "omni"), "multimodal LLM"),
    (("diffusion", "扩散"), "diffusion model"),
    (("rag", "检索增强"), "RAG"),
    (("大模型", "llm", "大语言模型"), "LLM"),
    (("nlp", "自然语言"), "NLP"),
]

_FILLER = re.compile(
    r"(请|帮我|帮忙|详细|仔细|解读|分析|调研|介绍一下|是什么|做个|整理|简要|总结|一下|并|将|的|了|吗|呢|？|\?|。|，|,|、)",
)


def _detect_year(message: str) -> str | None:
    match = re.search(r"(20\d{2})", message)
    return match.group(1) if match else None


def _detect_topics(message: str) -> list[str]:
    lower = message.lower()
    topics: list[str] = []
    for keys, label in _TOPIC_KEYWORDS:
        if any(k in lower or k in message for k in keys):
            topics.append(label)
    return topics


def _is_mostly_chinese(text: str) -> bool:
    chars = [c for c in text if "\u4e00" <= c <= "\u9fff"]
    return len(chars) > len(text) * 0.3


def build_search_queries(message: str) -> list[str]:
    """生成 1–2 条英文优先的检索词，避免整句中文直接搜索。"""
    msg = message.strip()
    if not msg:
        return []

    queries: list[str] = []
    year = _detect_year(msg)
    venue = find_venue(msg)
    topics = _detect_topics(msg)
    topic = topics[0] if topics else None

    arxiv_match = re.search(r"arxiv[:\s]*([\d.]+v?\d*)", msg, re.I)
    if arxiv_match:
        queries.append(f"arxiv {arxiv_match.group(1)}")

    if venue:
        y = year or "2026"
        topic_suffix = f" {topic}" if topic else ""
        domain = venue.publisher_domains[0] if venue.publisher_domains else ""
        if domain:
            queries.append(f"site:{domain} {venue.canonical} {y}{topic_suffix}")
        queries.append(f"{venue.canonical} {y} accepted papers{topic_suffix}")

    quoted = re.findall(r"[「『\"']([^」』\"']+)[」』\"']", msg)
    for q in quoted[:2]:
        if q.strip() and not _is_mostly_chinese(q):
            queries.append(q.strip())

    if not queries and year and topic:
        queries.append(f"{year} {topic} survey papers")
        queries.append(f"{year} {topic} latest research")

    if not queries:
        english_parts = re.findall(r"[A-Za-z][A-Za-z0-9_\-\s]{2,}", msg)
        for part in english_parts:
            cleaned = part.strip()
            if len(cleaned) >= 4:
                queries.append(cleaned[:80])

    if not queries:
        if topic and year:
            queries.append(f"{year} {topic} papers")
        elif topic:
            queries.append(f"{topic} papers 2026")
        elif "论文" in msg or "paper" in msg.lower():
            cleaned = _FILLER.sub(" ", msg)
            cleaned = re.sub(r"\s+", " ", cleaned).strip()
            if _is_mostly_chinese(cleaned):
                queries.append(f"{year or '2026'} research papers")
            elif cleaned:
                queries.append(cleaned[:120])

    seen: set[str] = set()
    unique: list[str] = []
    for q in queries:
        key = q.lower()
        if key not in seen:
            seen.add(key)
            unique.append(q)

    return unique[:MAX_SEARCH_QUERIES] if unique else [msg[:100]]


def build_fallback_queries(message: str, tried: list[str]) -> list[str]:
    """首轮无结果时的备用英文检索词。"""
    fallbacks: list[str] = []
    year = _detect_year(message) or "2026"
    venue = find_venue(message)
    topics = _detect_topics(message)
    topic = topics[0] if topics else "LLM agent"

    if venue:
        domain = venue.publisher_domains[0] if venue.publisher_domains else ""
        fallbacks.append(f"{venue.canonical} {year} {topic} paper list")
        if domain:
            fallbacks.append(f"site:{domain} {venue.canonical} {year}")
    else:
        fallbacks.extend([
            f"{year} {topic} accepted papers conference",
            f"{topic} papers {year}",
        ])

    tried_keys = {t.lower() for t in tried}
    return [q for q in fallbacks if q.lower() not in tried_keys][:MAX_SEARCH_QUERIES]
