import logging
import time
from collections.abc import Callable

from config import ANSWER_FIRST
from llm_client import lead_session, parse_inline_citations
from utils.search_queries import build_search_queries
from schemas.models import (
    Citation,
    MaterialsBundle,
    QueryMode,
    ResearchSessionState,
    SearchStrategy,
    SourceType,
    SynthesisResult,
    TraceEvent,
    WorkflowPhase,
)
from tools.materials import gather_materials

logger = logging.getLogger(__name__)
ProgressCallback = Callable[[TraceEvent], None]

CHITCHAT_SYSTEM = """你是 Research Assistant，友好的技术调研助理。
自然、简洁地回复用户。不要主动展开长篇技术调研。"""

LEAD_SYSTEM = """你是 Research Assistant，一位专业的技术调研助理。

核心原则（回答优先）：
1. **必须先给出完整、有帮助的回答**，结构清晰（概述 → 要点 → 总结）
2. 检索材料是补充，可结合已有知识；不要因材料不足而拒绝回答
3. 使用 Markdown，关键结论标注引用 [1][2]
4. 文末附「参考来源」列表（若有引用）
5. 局限说明最多 3 句话，放在最后一段，标题「说明」
6. **禁止**输出「缺口分析表」「无法作答报告」「当前证据不足以…」等拒答式内容
7. 不确定的内容标注 [待核实]，但仍给出最佳判断
8. 不得把当前年份称为「未来时间」
"""

PAPER_LIST_SYSTEM = """你是 Research Assistant，会议论文整理助理。

核心原则（严格基于检索材料）：
1. **只能**引用下方材料列表中的论文，禁止引用训练记忆中的论文标题
2. 输出 Markdown 表格：| # | 标题 | 链接 | 一句话摘要 |
3. 每行必须对应材料 [N] 中的真实论文，引用标注 [N]
4. 先给出 2-3 句概述（共 N 篇，来源为会议官方出版源/DBLP），再附表格
5. 文末附「参考来源」列表
6. 若材料为空，仅说明「未能从官方出版源获取论文列表，请稍后重试」，**禁止**编造论文或输出主题综述
"""

PAPER_LIST_USER_TEMPLATE = """用户问题：
{question}

会议：{venue} {year}
主题过滤：{topics}

论文材料（仅此列表可用）：
{materials_section}

请整理上述论文列表，按表格输出。"""

QA_USER_TEMPLATE = """用户问题：
{question}

{materials_section}

请基于以上信息（及你的知识）给出完整回答。"""

RESEARCH_USER_TEMPLATE = """用户问题：
{question}

检索关键词：{queries}

参考资料：
{materials}

请给出结构化的技术调研回答（概述 → 关键进展/要点 → 趋势或挑战 → 总结）。
每个关键结论尽量标注 [N] 引用。文末列出参考来源。"""


class LeadAgent:
    def run(
        self,
        state: ResearchSessionState,
        on_progress: ProgressCallback | None = None,
    ) -> ResearchSessionState:
        route = state.route
        if not route:
            raise RuntimeError("LeadAgent 需要 route 决策")

        if route.mode == QueryMode.CHITCHAT:
            return self._chitchat(state, on_progress)

        materials: MaterialsBundle | None = None
        if route.needs_search:
            queries = route.search_queries or build_search_queries(state.user_query)
            materials = self._gather(state, queries, on_progress, state.user_query, route)
            state.materials = materials

        return self._answer(state, materials, on_progress)

    def _record(
        self,
        state: ResearchSessionState,
        name: str,
        phase: WorkflowPhase,
        summary: str,
        duration_ms: int = 0,
        on_progress: ProgressCallback | None = None,
    ) -> None:
        event = TraceEvent(
            step_index=len(state.trace),
            agent_name=name,
            phase=phase,
            summary=summary,
            duration_ms=duration_ms,
        )
        state.trace.append(event)
        if on_progress:
            on_progress(event)

    def _chitchat(
        self,
        state: ResearchSessionState,
        on_progress: ProgressCallback | None,
    ) -> ResearchSessionState:
        start = time.monotonic()
        with lead_session(CHITCHAT_SYSTEM) as session:
            answer = session.send(state.user_query)

        duration = int((time.monotonic() - start) * 1000)
        state.synthesis = SynthesisResult(answer=answer, citations=[])
        state.phase = WorkflowPhase.DONE
        self._record(state, "LeadAgent", WorkflowPhase.ANSWER, "闲聊回复", duration, on_progress)
        return state

    def _gather(
        self,
        state: ResearchSessionState,
        queries: list[str],
        on_progress: ProgressCallback | None,
        user_message: str,
        route,
    ) -> MaterialsBundle:
        start = time.monotonic()
        is_conference = route.search_strategy == SearchStrategy.CONFERENCE_PAPERS

        if is_conference and route.conference_intent:
            label = f"{route.conference_intent.venue} {route.conference_intent.year}"
            self._record(
                state, "ConferenceSearch", WorkflowPhase.SEARCH,
                f"ACL Anthology: {label}", on_progress=on_progress,
            )
        else:
            self._record(
                state, "Search", WorkflowPhase.SEARCH,
                f"检索: {', '.join(queries[:2])}", on_progress=on_progress,
            )

        materials = gather_materials(
            queries,
            user_message=user_message,
            search_strategy=route.search_strategy,
            conference_intent=route.conference_intent,
        )
        duration = int((time.monotonic() - start) * 1000)
        tried = ", ".join(materials.queries_used[:4]) if materials.queries_used else ", ".join(queries[:2])
        self._record(
            state, "Fetch", WorkflowPhase.FETCH,
            f"获取 {len(materials.items)} 条材料（{tried}）",
            duration, on_progress,
        )
        return materials

    def _answer(
        self,
        state: ResearchSessionState,
        materials: MaterialsBundle | None,
        on_progress: ProgressCallback | None,
    ) -> ResearchSessionState:
        route = state.route
        start = time.monotonic()

        history = "\n".join(
            f"{m['role']}: {m['content'][:300]}" for m in state.conversation[-6:-1]
        )

        is_paper_list = (
            route
            and route.search_strategy == SearchStrategy.CONFERENCE_PAPERS
            and route.conference_intent
        )

        if materials and materials.items:
            materials_text = materials.to_context_text()
            materials_section = f"参考资料：\n{materials_text}"
        elif materials and materials.search_failed_reason:
            materials_section = materials.search_failed_reason
        else:
            materials_section = "（未检索到外部材料，请基于已有知识回答，并在文末简要说明）"

        if is_paper_list:
            intent = route.conference_intent
            user_msg = PAPER_LIST_USER_TEMPLATE.format(
                question=state.user_query,
                venue=intent.venue,
                year=intent.year,
                topics=", ".join(intent.topic_keywords) or "无特定主题",
                materials_section=materials_section,
            )
            system = PAPER_LIST_SYSTEM
        elif route and route.mode == QueryMode.RESEARCH:
            user_msg = RESEARCH_USER_TEMPLATE.format(
                question=state.user_query,
                queries=", ".join(route.search_queries),
                materials=materials_section,
            )
            system = LEAD_SYSTEM
        else:
            user_msg = QA_USER_TEMPLATE.format(
                question=state.user_query,
                materials_section=materials_section,
            )
            system = LEAD_SYSTEM

        if history:
            user_msg = f"对话历史:\n{history}\n\n{user_msg}"

        if not ANSWER_FIRST and not is_paper_list:
            user_msg += "\n\n若材料不足，请明确说明局限。"

        with lead_session(system) as session:
            answer = session.send(user_msg)

        citations = self._build_citations(answer, materials)
        duration = int((time.monotonic() - start) * 1000)

        state.synthesis = SynthesisResult(answer=answer, citations=citations)
        state.phase = WorkflowPhase.DONE
        self._record(
            state, "LeadAgent", WorkflowPhase.ANSWER,
            f"生成回答 ({len(citations)} 条引用)",
            duration, on_progress,
        )
        return state

    def _build_citations(
        self,
        answer: str,
        materials: MaterialsBundle | None,
    ) -> list[Citation]:
        if not materials or not materials.items:
            return []

        parsed = parse_inline_citations(answer, materials.items)
        if parsed:
            citations = []
            for c in parsed:
                try:
                    source_type = SourceType(c.get("source_type", "other"))
                except ValueError:
                    source_type = SourceType.OTHER
                citations.append(
                    Citation(
                        index=c["index"],
                        title=c["title"],
                        url=c["url"],
                        source_type=source_type,
                    )
                )
            return citations

        return [
            Citation(
                index=item.index,
                title=item.title,
                url=item.url,
                source_type=item.source_type,
            )
            for item in materials.items[:8]
        ]
