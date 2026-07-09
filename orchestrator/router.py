import logging
import re

from config import ROUTER_USE_LLM
from llm_client import chat_completion_json
from skills.conference_search import detect_conference_intent
from skills.conference_search.venues import all_aliases
from utils.search_queries import build_search_queries
from schemas.models import QueryMode, RouteDecision, SearchStrategy

logger = logging.getLogger(__name__)

CHITCHAT_PATTERNS = re.compile(
    r"^(你好|您好|hi|hello|hey|谢谢|感谢|再见|拜拜|早上好|晚上好)[!！。.\s]*$",
    re.IGNORECASE,
)

QA_KEYWORDS = ("解读", "解释", "是什么", "什么意思", "论文", "arxiv", "paper", "这篇", "介绍")
RESEARCH_KEYWORDS = (
    "进展", "综述", "对比", "比较", "趋势", "全景", "调研", "最新", "有哪些", "重要工作",
    "录用", "整理", "accepted",
)
CONFERENCE_HINTS = all_aliases()


def _requires_external_search(message: str) -> bool:
    """判断该问题是否必须依赖外部检索。"""
    lower = message.lower()
    if any(k in message for k in ("论文", "录用", "accepted", "arxiv")):
        return True
    if any(c in lower for c in CONFERENCE_HINTS):
        return True
    if any(k in message for k in RESEARCH_KEYWORDS):
        return True
    if re.search(r"20\d{2}", message):
        return True
    return False


def _build_route(
    mode: QueryMode,
    message: str,
    *,
    summary: str,
    needs_search: bool = True,
) -> RouteDecision:
    conference = detect_conference_intent(message)
    queries = build_search_queries(message)
    if conference:
        return RouteDecision(
            mode=QueryMode.RESEARCH,
            search_queries=queries,
            needs_search=True,
            summary=summary or "会议论文列表",
            search_strategy=SearchStrategy.CONFERENCE_PAPERS,
            conference_intent=conference,
        )
    return RouteDecision(
        mode=mode,
        search_queries=queries,
        needs_search=needs_search,
        summary=summary,
        search_strategy=SearchStrategy.GENERAL,
    )


def classify_by_rules(message: str) -> RouteDecision | None:
    msg = message.strip()
    if len(msg) < 20 and CHITCHAT_PATTERNS.match(msg):
        return RouteDecision(mode=QueryMode.CHITCHAT, needs_search=False, summary="闲聊")

    lower = msg.lower()

    if detect_conference_intent(msg):
        return _build_route(QueryMode.RESEARCH, msg, summary="会议论文列表")
    if any(c in lower for c in CONFERENCE_HINTS) or "录用" in msg:
        return _build_route(QueryMode.RESEARCH, msg, summary="会议论文调研")
    if any(k in msg for k in RESEARCH_KEYWORDS):
        return _build_route(QueryMode.RESEARCH, msg, summary="领域调研")
    if any(k in msg for k in QA_KEYWORDS):
        return _build_route(QueryMode.QA, msg, summary="问答/解读")
    if "arxiv" in lower or "论文" in msg:
        return _build_route(QueryMode.QA, msg, summary="论文相关")
    return None


def classify(message: str, conversation: list[dict] | None = None) -> RouteDecision:
    rule_result = classify_by_rules(message)
    if rule_result is not None:
        logger.info(
            "Router 规则命中: %s strategy=%s",
            rule_result.mode.value,
            rule_result.search_strategy.value,
        )
        return rule_result

    queries = build_search_queries(message)
    must_search = _requires_external_search(message)
    conference = detect_conference_intent(message)

    if not ROUTER_USE_LLM:
        if conference:
            return _build_route(QueryMode.RESEARCH, message, summary="会议论文列表")
        return RouteDecision(
            mode=QueryMode.RESEARCH if must_search else QueryMode.QA,
            search_queries=queries,
            needs_search=must_search or True,
            summary="默认问答",
        )

    history = ""
    if conversation:
        history = "\n".join(
            f"{m['role']}: {m['content'][:200]}" for m in conversation[-4:]
        )

    user_content = f"对话历史:\n{history}\n\n用户消息:\n{message}"
    try:
        data = chat_completion_json(ROUTER_LLM_PROMPT, user_content, max_tokens=512)
        mode_str = data.get("mode", "qa")
        try:
            mode = QueryMode(mode_str)
        except ValueError:
            mode = QueryMode.QA

        llm_queries = data.get("search_queries") or queries
        # LLM 可能返回中文长句，统一走 build_search_queries 规范化
        normalized = build_search_queries(message)
        if not normalized or _looks_like_bad_query(llm_queries):
            final_queries = normalized
        else:
            final_queries = llm_queries[:2]

        needs_search = mode != QueryMode.CHITCHAT
        if must_search:
            needs_search = True
        elif data.get("needs_search") is False and mode != QueryMode.CHITCHAT:
            needs_search = _requires_external_search(message)

        if conference:
            return _build_route(mode, message, summary=data.get("summary", "会议论文列表"))

        return RouteDecision(
            mode=mode,
            search_queries=final_queries if needs_search else [],
            needs_search=needs_search,
            summary=data.get("summary", ""),
            search_strategy=SearchStrategy.GENERAL,
        )
    except (RuntimeError, ValueError) as e:
        logger.warning("Router LLM 失败，使用默认: %s", e)
        if conference:
            return _build_route(QueryMode.RESEARCH, message, summary="会议论文列表")
        return RouteDecision(
            mode=QueryMode.RESEARCH if must_search else QueryMode.QA,
            search_queries=queries,
            needs_search=True,
            summary="默认问答",
        )


def _looks_like_bad_query(queries: list[str]) -> bool:
    """检测不适合直接搜索的 query（如整句中文）。"""
    if not queries:
        return True
    for q in queries:
        chinese = sum(1 for c in q if "\u4e00" <= c <= "\u9fff")
        if chinese > len(q) * 0.4 and len(q) > 20:
            return True
    return False


ROUTER_LLM_PROMPT = """你是查询路由器。分析用户消息，输出 JSON：

{
  "mode": "chitchat | qa | research",
  "search_queries": ["1-2个英文检索关键词"],
  "needs_search": true/false,
  "summary": "一句话概括"
}

规则：
- chitchat: 仅打招呼、感谢、闲聊
- qa: 概念解释、单篇论文/技术解读
- research: 领域综述、会议录用论文、技术进展、多方案对比
- 涉及论文列表、会议录用、最新进展时 needs_search 必须为 true
- search_queries 必须是英文或短关键词，禁止整句中文
"""
