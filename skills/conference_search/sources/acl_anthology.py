"""ACL Anthology 数据源：为 NLP 会议提供摘要增强与全量卷检索。"""

import logging
import re

import httpx
from bs4 import BeautifulSoup

from schemas.models import ConferenceIntent
from skills.conference_search.sources.base import PaperRecord, PaperSource
from skills.conference_search.venues import get_venue

logger = logging.getLogger(__name__)

_USER_AGENT = "ResearchAssistant/1.0"
_ACL_PAPER_RE = re.compile(r"/(\d{4}\.[a-z0-9-]+\.\d+)/?$")


def _normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


class ACLAnthologySource(PaperSource):
    name = "acl_anthology"

    def supports(self, venue_canonical: str) -> bool:
        venue = get_venue(venue_canonical)
        return venue is not None and venue.is_nlp

    def search(self, intent: ConferenceIntent) -> list[PaperRecord]:
        """从卷页抓取全量论文（含摘要），用于无 topic 或增强场景。"""
        venue = get_venue(intent.venue)
        if not venue or not venue.is_nlp:
            return []

        records: list[PaperRecord] = []
        seen: set[str] = set()
        for suffix in venue.acl_volumes:
            volume_id = f"{intent.year}.{suffix}"
            for record in self._fetch_volume(volume_id):
                if record.dedupe_key not in seen:
                    seen.add(record.dedupe_key)
                    records.append(record)
        return records

    def fetch_abstracts(self, urls: list[str]) -> dict[str, str]:
        """按 aclanthology 论文页抓取摘要，返回 {url: abstract}。"""
        result: dict[str, str] = {}
        for url in urls:
            if "aclanthology.org" not in url:
                continue
            abstract = self._fetch_paper_abstract(url)
            if abstract:
                result[url] = abstract
        return result

    def _fetch_paper_abstract(self, url: str) -> str:
        try:
            resp = httpx.get(
                url,
                timeout=20,
                follow_redirects=True,
                headers={"User-Agent": _USER_AGENT},
            )
            resp.raise_for_status()
        except httpx.HTTPError as e:
            logger.info("ACL 摘要抓取失败 %s: %s", url, e)
            return ""

        soup = BeautifulSoup(resp.text, "lxml")
        abs_div = soup.select_one("div.acl-abstract")
        if not abs_div:
            return ""
        text = _normalize_whitespace(abs_div.get_text(" ", strip=True))
        return re.sub(r"^Abstract\s*", "", text, flags=re.I)

    def _fetch_volume(self, volume_id: str) -> list[PaperRecord]:
        url = f"https://aclanthology.org/volumes/{volume_id}/"
        logger.info("抓取 ACL Anthology 卷页: %s", url)
        try:
            resp = httpx.get(
                url,
                timeout=30,
                follow_redirects=True,
                headers={"User-Agent": _USER_AGENT},
            )
            resp.raise_for_status()
        except httpx.HTTPError as e:
            logger.info("卷页抓取失败 %s: %s", volume_id, e)
            return []
        if resp.status_code != 200:
            return []
        return self._parse_volume_page(resp.text, volume_id)

    def _parse_volume_page(self, html: str, volume_id: str) -> list[PaperRecord]:
        soup = BeautifulSoup(html, "lxml")
        paper_href = re.compile(rf"^/{re.escape(volume_id)}\.(\d+)/$")
        records: list[PaperRecord] = []
        seen: set[str] = set()

        for block in soup.select("div.d-sm-flex.align-items-stretch"):
            candidates: list[tuple[str, str]] = []
            for anchor in block.select("a[href]"):
                match = paper_href.match(anchor.get("href", ""))
                if not match:
                    continue
                num = int(match.group(1))
                if num == 0:
                    continue
                title = _normalize_whitespace(anchor.get_text(" ", strip=True))
                if len(title) < 12:
                    continue
                candidates.append((f"{volume_id}.{num}", title))

            if not candidates:
                continue

            paper_id, title = max(candidates, key=lambda item: len(item[1]))
            if paper_id in seen:
                continue
            seen.add(paper_id)

            abstract = ""
            abs_div = block.find_next_sibling(
                "div", class_=lambda c: c and "abstract-collapse" in c
            )
            if abs_div:
                abstract = _normalize_whitespace(abs_div.get_text(" ", strip=True))

            records.append(PaperRecord(
                title=title,
                url=f"https://aclanthology.org/{paper_id}/",
                venue=volume_id,
                abstract=abstract,
            ))

        return records
