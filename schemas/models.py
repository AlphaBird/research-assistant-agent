from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field


class QueryMode(str, Enum):
    CHITCHAT = "chitchat"
    QA = "qa"
    RESEARCH = "research"


class WorkflowPhase(str, Enum):
    ROUTE = "route"
    SEARCH = "search"
    FETCH = "fetch"
    ANSWER = "answer"
    DONE = "done"


class SourceType(str, Enum):
    PAPER = "paper"
    BLOG = "blog"
    DOC = "doc"
    NEWS = "news"
    OTHER = "other"


class SearchStrategy(str, Enum):
    GENERAL = "general"
    CONFERENCE_PAPERS = "conference_papers"


class ConferenceIntent(BaseModel):
    venue: str
    year: int
    topic_keywords: list[str] = Field(default_factory=list)
    query_terms: list[str] = Field(default_factory=list)
    publisher_domains: list[str] = Field(default_factory=list)


class RouteDecision(BaseModel):
    mode: QueryMode = QueryMode.QA
    search_queries: list[str] = Field(default_factory=list)
    needs_search: bool = True
    summary: str = ""
    search_strategy: SearchStrategy = SearchStrategy.GENERAL
    conference_intent: ConferenceIntent | None = None


class SearchResult(BaseModel):
    title: str
    url: str
    snippet: str = ""
    source_type: SourceType = SourceType.OTHER


class MaterialItem(BaseModel):
    index: int
    title: str
    url: str
    source_type: SourceType = SourceType.OTHER
    snippet: str = ""
    content: str = ""


class MaterialsBundle(BaseModel):
    items: list[MaterialItem] = Field(default_factory=list)
    queries_used: list[str] = Field(default_factory=list)
    search_failed_reason: str = ""

    def to_context_text(self, max_chars: int = 12000) -> str:
        parts = []
        for item in self.items:
            block = (
                f"[{item.index}] {item.title}\n"
                f"URL: {item.url}\n"
                f"类型: {item.source_type.value}\n"
            )
            if item.content:
                block += f"正文:\n{item.content[:3000]}\n"
            elif item.snippet:
                block += f"摘要: {item.snippet}\n"
            parts.append(block)
        text = "\n---\n".join(parts)
        return text[:max_chars]


class Citation(BaseModel):
    index: int
    title: str
    url: str
    source_type: SourceType = SourceType.OTHER


class SynthesisResult(BaseModel):
    answer: str
    citations: list[Citation] = Field(default_factory=list)


class TraceEvent(BaseModel):
    step_index: int
    agent_name: str
    phase: WorkflowPhase
    summary: str
    detail: dict[str, Any] = Field(default_factory=dict)
    duration_ms: int = 0
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class ResearchSessionState(BaseModel):
    session_id: str
    user_query: str = ""
    conversation: list[dict[str, str]] = Field(default_factory=list)
    phase: WorkflowPhase = WorkflowPhase.ROUTE
    route: RouteDecision | None = None
    materials: MaterialsBundle | None = None
    synthesis: SynthesisResult | None = None
    trace: list[TraceEvent] = Field(default_factory=list)
