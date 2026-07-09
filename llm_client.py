import json
import logging
import re
import threading
from contextlib import contextmanager
from typing import Any

from cursor_sdk import Agent, AgentOptions, CursorAgentError, CursorClient, LocalAgentOptions

from config import BASE_DIR, CURSOR_API_KEY, CURSOR_MODEL
from utils.time_context import get_time_context

logger = logging.getLogger(__name__)

_NO_TOOL_PREFIX = (
    "【重要】这是一次纯文本推理任务：禁止调用任何工具，禁止读写文件，"
    "禁止执行命令。只根据下方指令直接输出文本结果。\n\n"
)

_thread_local = threading.local()


def with_time_context(system_prompt: str) -> str:
    return f"{get_time_context()}\n\n{system_prompt}"


def _build_prompt(system_prompt: str, user_content: str) -> str:
    return (
        f"{_NO_TOOL_PREFIX}"
        f"【System】\n{with_time_context(system_prompt)}\n\n"
        f"【User】\n{user_content}"
    )


def _agent_options() -> AgentOptions:
    if not CURSOR_API_KEY:
        raise RuntimeError(
            "未配置 CURSOR_API_KEY。请在 Cursor Dashboard → Integrations 创建 API Key，"
            "并写入 .env 文件。"
        )
    return AgentOptions(
        api_key=CURSOR_API_KEY,
        model=CURSOR_MODEL,
        local=LocalAgentOptions(
            cwd=str(BASE_DIR),
            setting_sources=[],
        ),
    )


def _get_client() -> CursorClient | None:
    return getattr(_thread_local, "client", None)


@contextmanager
def llm_session():
    with CursorClient.launch_bridge(workspace=str(BASE_DIR)) as client:
        _thread_local.client = client
        try:
            yield
        finally:
            _thread_local.client = None


def _extract_json(text: str) -> dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        start = 1
        end = len(lines) - 1
        for i, line in enumerate(lines):
            if i > 0 and line.strip() == "```":
                end = i
                break
        text = "\n".join(lines[start:end])
    return json.loads(text)


def chat_completion(
    system_prompt: str,
    user_content: str,
    *,
    temperature: float = 0.3,
    max_tokens: int = 4096,
) -> str:
    del temperature, max_tokens
    prompt = _build_prompt(system_prompt, user_content)
    client = _get_client()
    logger.info("调用 Cursor Agent，模型=%s，prompt 长度=%d", CURSOR_MODEL, len(prompt))

    try:
        result = Agent.prompt(prompt, _agent_options(), client=client)
    except CursorAgentError as e:
        logger.error("Cursor Agent 启动失败: %s (retryable=%s)", e.message, e.is_retryable)
        raise RuntimeError(f"Cursor 模型调用失败: {e.message}") from e

    if result.status == "error":
        logger.error("Cursor Agent 运行失败: run_id=%s", result.id)
        raise RuntimeError(f"Cursor Agent 运行失败 (run_id={result.id})")

    content = (result.result or "").strip()
    logger.info("Cursor Agent 完成，响应长度=%d，耗时=%dms", len(content), result.duration_ms)
    return content


def chat_completion_json(
    system_prompt: str,
    user_content: str,
    *,
    temperature: float = 0.2,
    max_tokens: int = 4096,
) -> dict[str, Any]:
    prompt = system_prompt + "\n\n你必须以严格 JSON 格式输出，不要包含任何其他文字。"
    content = chat_completion(prompt, user_content, temperature=temperature, max_tokens=max_tokens)
    try:
        return _extract_json(content)
    except json.JSONDecodeError as e:
        logger.error("Cursor JSON 解析失败: %s\n原始: %s", e, content[:500])
        raise ValueError(f"模型输出格式异常: {e}") from e


class LeadAgentSession:
    """单 Cursor Agent 会话，多轮 send 保持上下文。"""

    def __init__(self, system_prompt: str):
        self._system_prompt = with_time_context(system_prompt)
        self._agent = Agent.create(_agent_options())
        self._started = False
        self._send_count = 0

    def send(self, user_content: str) -> str:
        if not self._started:
            message = f"{_NO_TOOL_PREFIX}{self._system_prompt}\n\n【User】\n{user_content}"
            self._started = True
        else:
            message = user_content

        self._send_count += 1
        logger.info("Lead Agent send #%d，消息长度=%d", self._send_count, len(message))

        try:
            run = self._agent.send(message)
            result = run.wait()
        except CursorAgentError as e:
            logger.error("Lead Agent 失败: %s", e.message)
            raise RuntimeError(f"Lead Agent 调用失败: {e.message}") from e

        if result.status == "error":
            raise RuntimeError(f"Lead Agent 运行失败 (run_id={result.id})")

        content = (result.result or "").strip()
        logger.info("Lead Agent 响应长度=%d，耗时=%dms", len(content), result.duration_ms)
        return content

    def close(self) -> None:
        if self._agent:
            self._agent.close()
            self._agent = None


@contextmanager
def lead_session(system_prompt: str):
    session = LeadAgentSession(system_prompt)
    try:
        yield session
    finally:
        session.close()


def extract_citations_from_materials(materials_text: str, urls: list[tuple[str, str, str]]) -> list[dict]:
    """从材料列表构建引用（title, url, source_type）。"""
    return [
        {"index": i + 1, "title": title, "url": url, "source_type": st}
        for i, (title, url, st) in enumerate(urls)
    ]


def parse_inline_citations(answer: str, materials: list) -> list[dict]:
    """从回答中提取 [N] 引用并匹配材料。"""
    cited_indices = set(int(m) for m in re.findall(r"\[(\d+)\]", answer))
    citations = []
    for idx in sorted(cited_indices):
        for item in materials:
            if item.index == idx:
                citations.append({
                    "index": idx,
                    "title": item.title,
                    "url": item.url,
                    "source_type": item.source_type.value,
                })
                break
    return citations
