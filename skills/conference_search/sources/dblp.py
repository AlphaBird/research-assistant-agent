"""DBLP 统一检索骨干：覆盖全部主流顶会。"""

import logging
import re

import httpx

from config import DBLP_MAX_HITS
from schemas.models import ConferenceIntent
from skills.conference_search.sources.base import PaperRecord, PaperSource
from skills.conference_search.venues import get_venue

logger = logging.getLogger(__name__)

_DBLP_API = "https://dblp.org/search/publ/api"
_USER_AGENT = "ResearchAssistant/1.0"


class DBLPSource(PaperSource):
    name = "dblp"

    def supports(self, venue_canonical: str) -> bool:
        venue = get_venue(venue_canonical)
        return venue is not None and bool(venue.dblp_keys)

    def search(self, intent: ConferenceIntent) -> list[PaperRecord]:
        venue = get_venue(intent.venue)
        if not venue:
            return []

        terms = intent.query_terms or [""]
        records: list[PaperRecord] = []
        seen: set[str] = set()

        for dblp_key in venue.dblp_keys:
            for term in terms:
                for record in self._query(dblp_key, intent.year, term):
                    key = record.dedupe_key
                    if key and key not in seen:
                        seen.add(key)
                        records.append(record)

        logger.info(
            "DBLP 检索 venue=%s year=%s terms=%s -> %d 篇",
            intent.venue, intent.year, terms, len(records),
        )
        return records

    def _query(self, dblp_key: str, year: int, term: str) -> list[PaperRecord]:
        q = f"{term} venue:{dblp_key}: year:{year}:".strip()
        params = {"q": q, "format": "json", "h": DBLP_MAX_HITS}
        try:
            resp = httpx.get(
                _DBLP_API,
                params=params,
                timeout=30,
                headers={"User-Agent": _USER_AGENT},
            )
            resp.raise_for_status()
            data = resp.json()
        except httpx.HTTPError as e:
            logger.warning("DBLP 查询失败 %s: %s", q, e)
            return []
        except ValueError as e:
            logger.warning("DBLP 响应解析失败 %s: %s", q, e)
            return []

        hits = data.get("result", {}).get("hits", {}).get("hit", [])
        records: list[PaperRecord] = []
        for hit in hits:
            info = hit.get("info", {})
            title = (info.get("title") or "").strip().rstrip(".")
            url = _canonical_url(info.get("ee") or info.get("url") or "")
            if not title or not url:
                continue
            records.append(PaperRecord(
                title=title,
                url=url,
                venue=info.get("venue", ""),
                year=int(info.get("year", year) or year),
                authors=_parse_authors(info),
            ))
        return records


# ACL Anthology DOI 前缀 -> 规范化为 aclanthology.org 页面，便于摘要增强与展示
_ACL_DOI_RE = re.compile(r"doi\.org/10\.18653/v1/(.+)$", re.I)


def _canonical_url(url: str) -> str:
    match = _ACL_DOI_RE.search(url)
    if match:
        anthology_id = match.group(1).rstrip("/")
        return f"https://aclanthology.org/{anthology_id}/"
    return url


def _parse_authors(info: dict) -> list[str]:
    authors_field = info.get("authors", {})
    if not authors_field:
        return []
    author = authors_field.get("author", [])
    if isinstance(author, dict):
        author = [author]
    names: list[str] = []
    for a in author:
        if isinstance(a, dict):
            name = a.get("text", "")
        else:
            name = str(a)
        if name:
            names.append(name)
    return names
