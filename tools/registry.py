"""Tool registry and shared types."""

from collections.abc import Callable

from schemas.models import SearchResult, SourceType

SearchToolFunc = Callable[..., list[SearchResult]]
FetchToolFunc = Callable[..., str]

_SEARCH_REGISTRY: dict[str, SearchToolFunc] = {}
_FETCH_REGISTRY: dict[str, FetchToolFunc] = {}


def register_search_tool(name: str):
    def decorator(func: SearchToolFunc):
        _SEARCH_REGISTRY[name] = func
        return func
    return decorator


def register_fetch_tool(name: str):
    def decorator(func: FetchToolFunc):
        _FETCH_REGISTRY[name] = func
        return func
    return decorator


def get_search_tool(name: str) -> SearchToolFunc | None:
    return _SEARCH_REGISTRY.get(name)


def get_fetch_tool(name: str) -> FetchToolFunc | None:
    return _FETCH_REGISTRY.get(name)


def list_tools() -> list[str]:
    return list(_SEARCH_REGISTRY.keys()) + list(_FETCH_REGISTRY.keys())


def infer_source_type(url: str) -> SourceType:
    lower = url.lower()
    if "arxiv.org" in lower:
        return SourceType.PAPER
    if any(d in lower for d in ("github.com", "docs.", "readthedocs")):
        return SourceType.DOC
    if any(d in lower for d in ("news", "techcrunch", "36kr")):
        return SourceType.NEWS
    if any(d in lower for d in ("medium.com", "blog", "dev.to")):
        return SourceType.BLOG
    return SourceType.OTHER
