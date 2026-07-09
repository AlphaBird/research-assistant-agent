"""论文数据源适配器基类。"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from schemas.models import ConferenceIntent


@dataclass
class PaperRecord:
    title: str
    url: str
    venue: str = ""
    year: int = 0
    abstract: str = ""
    authors: list[str] = field(default_factory=list)

    @property
    def dedupe_key(self) -> str:
        import re

        normalized = re.sub(r"[^a-z0-9]", "", self.title.lower())
        return normalized[:80]


class PaperSource(ABC):
    """论文检索数据源。"""

    name: str = "source"

    @abstractmethod
    def supports(self, venue_canonical: str) -> bool:
        """该数据源是否覆盖此会议。"""

    @abstractmethod
    def search(self, intent: ConferenceIntent) -> list[PaperRecord]:
        """按意图检索论文记录。"""
