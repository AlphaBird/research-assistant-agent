"""会议论文列表意图识别（多 venue）。"""

import re

from schemas.models import ConferenceIntent
from skills.conference_search.filtering import extract_topic
from skills.conference_search.venues import find_venue

_PAPER_LIST_HINTS = ("录用", "accepted", "论文", "paper", "整理", "列表", "名单", "有哪些", "重要工作")


def _detect_year(message: str) -> int | None:
    match = re.search(r"(20\d{2})", message)
    return int(match.group(1)) if match else None


def _is_paper_list_query(message: str, has_venue: bool) -> bool:
    if not has_venue:
        return False
    lower = message.lower()
    if any(h in message for h in _PAPER_LIST_HINTS):
        return True
    if "accepted" in lower or "papers" in lower or "paper" in lower:
        return True
    return bool(re.search(r"20\d{2}", message))


def detect_conference_intent(message: str, default_year: int = 2026) -> ConferenceIntent | None:
    """识别「某顶会 + 年份 + 论文列表」类查询。"""
    venue = find_venue(message)
    if not venue:
        return None
    if not _is_paper_list_query(message, has_venue=True):
        return None

    year = _detect_year(message) or default_year
    query_terms, filter_keywords = extract_topic(message)

    return ConferenceIntent(
        venue=venue.canonical,
        year=year,
        topic_keywords=filter_keywords,
        query_terms=query_terms,
        publisher_domains=list(venue.publisher_domains),
    )
