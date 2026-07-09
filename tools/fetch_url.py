import logging
import re

import httpx
from bs4 import BeautifulSoup

from config import FETCH_TIMEOUT_SEC, MAX_FETCH_BYTES
from tools.registry import register_fetch_tool

logger = logging.getLogger(__name__)

_BLOCKED_SCHEMES = ("javascript:", "data:", "file:")


def _is_safe_url(url: str) -> bool:
    lower = url.lower().strip()
    if not lower.startswith(("http://", "https://")):
        return False
    return not any(lower.startswith(s) for s in _BLOCKED_SCHEMES)


def _extract_text(html: str) -> str:
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "nav", "footer", "header"]):
        tag.decompose()
    text = soup.get_text(separator="\n", strip=True)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text[:8000]


@register_fetch_tool("fetch_url")
def fetch_url(url: str) -> str:
    if not _is_safe_url(url):
        raise ValueError(f"不允许的 URL: {url}")

    try:
        resp = httpx.get(
            url,
            timeout=FETCH_TIMEOUT_SEC,
            follow_redirects=True,
            headers={"User-Agent": "ResearchAssistant/1.0"},
        )
        resp.raise_for_status()
        content = resp.content[:MAX_FETCH_BYTES]
        content_type = resp.headers.get("content-type", "")
        if "html" in content_type or "<html" in content[:200].lower():
            return _extract_text(content.decode("utf-8", errors="replace"))
        return content.decode("utf-8", errors="replace")[:8000]
    except httpx.HTTPError as e:
        logger.error("URL 抓取 HTTP 错误 %s: %s", url, e)
        raise RuntimeError(f"无法抓取 {url}: {e}") from e
    except UnicodeDecodeError as e:
        logger.error("URL 内容解码失败 %s: %s", url, e)
        raise RuntimeError(f"无法解码 {url} 内容") from e
