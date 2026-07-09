import logging

import arxiv

from schemas.models import SearchResult, SourceType
from tools.registry import register_search_tool

logger = logging.getLogger(__name__)


@register_search_tool("arxiv_search")
def arxiv_search(query: str, max_results: int = 5) -> list[SearchResult]:
    try:
        client = arxiv.Client()
        search = arxiv.Search(
            query=query,
            max_results=max_results,
            sort_by=arxiv.SortCriterion.SubmittedDate,
        )
        results = []
        for paper in client.results(search):
            url = paper.entry_id
            snippet = paper.summary[:500] if paper.summary else ""
            results.append(SearchResult(
                title=paper.title,
                url=url,
                snippet=snippet,
                source_type=SourceType.PAPER,
            ))
        return results
    except arxiv.ArxivError as e:
        logger.error("arXiv 搜索错误: %s", e)
        raise RuntimeError(f"arXiv 搜索失败: {e}") from e
    except Exception as e:
        logger.error("arXiv 搜索异常: %s", e)
        raise RuntimeError(f"arXiv 搜索失败: {e}") from e
