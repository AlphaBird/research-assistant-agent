"""顶会检索 Skill：DBLP 骨干 + ACL Anthology 摘要增强。"""

import logging

from config import CONFERENCE_ENRICH_ABSTRACTS, MAX_CONFERENCE_PAPERS
from schemas.models import ConferenceIntent, MaterialItem, MaterialsBundle, SourceType
from skills.base import Skill
from skills.conference_search.filtering import score_record
from skills.conference_search.intent import detect_conference_intent
from skills.conference_search.sources import ACLAnthologySource, DBLPSource, PaperRecord
from skills.conference_search.venues import all_publisher_domains, get_venue

logger = logging.getLogger(__name__)

_ENRICH_LIMIT = 15


class ConferenceSearchSkill(Skill):
    name = "conference_search"
    description = "检索顶级学术会议（ACL/NeurIPS/ICLR/CVPR 等）的录用论文列表"

    def __init__(self) -> None:
        self._dblp = DBLPSource()
        self._acl = ACLAnthologySource()

    def detect_intent(self, message: str) -> ConferenceIntent | None:
        return detect_conference_intent(message)

    def can_handle(self, message: str) -> bool:
        return self.detect_intent(message) is not None

    def run(self, intent: ConferenceIntent) -> MaterialsBundle:
        venue = get_venue(intent.venue)
        label = f"{intent.venue} {intent.year}"
        if not venue:
            return MaterialsBundle(
                queries_used=[label],
                search_failed_reason=f"暂不支持的会议：{intent.venue}",
            )

        records = self._dblp.search(intent)

        # NLP 会议且 DBLP 无结果时，回退 ACL Anthology 全量卷
        if not records and venue.is_nlp:
            logger.info("DBLP 无结果，回退 ACL Anthology 全量卷: %s", label)
            records = self._acl.search(intent)

        if not records:
            return MaterialsBundle(
                queries_used=[label],
                search_failed_reason=(
                    f"未能从 DBLP / 官方出版源获取 {label} 论文列表，请稍后重试或调整主题。"
                ),
            )

        records = self._enrich_abstracts(records, venue)
        records = self._rank_and_dedupe(records, intent)
        items = self._to_items(records, intent)

        if not items:
            return MaterialsBundle(
                queries_used=[label],
                search_failed_reason=f"检索到候选但均未通过出版源校验：{label}。",
            )

        logger.info("会议检索完成 %s -> %d 篇", label, len(items))
        return MaterialsBundle(items=items, queries_used=[label])

    def _enrich_abstracts(self, records: list[PaperRecord], venue) -> list[PaperRecord]:
        if not CONFERENCE_ENRICH_ABSTRACTS or not venue.is_nlp:
            return records
        need = [
            r.url for r in records[:_ENRICH_LIMIT]
            if not r.abstract and "aclanthology.org" in r.url
        ]
        if not need:
            return records
        abstracts = self._acl.fetch_abstracts(need)
        for r in records:
            if r.url in abstracts:
                r.abstract = abstracts[r.url]
        return records

    def _rank_and_dedupe(self, records: list[PaperRecord], intent: ConferenceIntent) -> list[PaperRecord]:
        seen: set[str] = set()
        unique: list[PaperRecord] = []
        for r in records:
            if r.dedupe_key and r.dedupe_key not in seen:
                seen.add(r.dedupe_key)
                unique.append(r)

        if intent.topic_keywords:
            unique.sort(
                key=lambda r: score_record(r.title, r.abstract, intent.topic_keywords),
                reverse=True,
            )
        return unique

    def _to_items(self, records: list[PaperRecord], intent: ConferenceIntent) -> list[MaterialItem]:
        domains = tuple(intent.publisher_domains) or all_publisher_domains()
        items: list[MaterialItem] = []
        for record in records[:MAX_CONFERENCE_PAPERS]:
            if not self._valid_url(record.url, domains):
                continue
            items.append(MaterialItem(
                index=len(items) + 1,
                title=record.title,
                url=record.url,
                source_type=SourceType.PAPER,
                snippet=record.abstract[:500],
                content=record.abstract[:4000],
            ))
        return items

    @staticmethod
    def _valid_url(url: str, domains: tuple[str, ...]) -> bool:
        lower = url.lower()
        if not lower.startswith(("http://", "https://")):
            return False
        if "arxiv.org" in lower:
            return False
        return any(d in lower for d in domains)
