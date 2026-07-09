"""主题识别、DBLP 查询词与结果打分。"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Topic:
    triggers: tuple[str, ...]      # 触发词（含中文），用于从用户问题识别主题
    query_term: str                # DBLP 检索主词（单词/短语，服务端过滤）
    filter_keywords: tuple[str, ...]  # 结果打分用的扩展关键词


_TOPIC_TAXONOMY: list[Topic] = [
    Topic(
        triggers=("llm agent", "agent", "智能体", "代理", "agentic"),
        query_term="agent",
        filter_keywords=(
            "agent", "multi-agent", "multi agent", "agentic", "tool use",
            "tool-augmented", "tool augmented", "web agent", "memory agent",
            "mcp", "chain-of-agents", "computer use", "llm agent",
        ),
    ),
    Topic(
        triggers=("diffusion", "扩散", "扩散模型"),
        query_term="diffusion",
        filter_keywords=("diffusion", "score-based", "denoising", "ddpm", "flow matching"),
    ),
    Topic(
        triggers=("多模态", "multimodal", "vision-language", "vlm", "omni"),
        query_term="multimodal",
        filter_keywords=("multimodal", "vision-language", "vlm", "omni", "cross-modal"),
    ),
    Topic(
        triggers=("rag", "检索增强", "retrieval-augmented", "retrieval augmented"),
        query_term="retrieval",
        filter_keywords=("retrieval-augmented", "retrieval augmented", "rag", "retrieval"),
    ),
    Topic(
        triggers=("reasoning", "推理", "chain-of-thought", "思维链", "cot"),
        query_term="reasoning",
        filter_keywords=("reasoning", "chain-of-thought", "chain of thought", "cot", "reason"),
    ),
    Topic(
        triggers=("对齐", "alignment", "rlhf", "preference"),
        query_term="alignment",
        filter_keywords=("alignment", "rlhf", "preference", "dpo", "reward model"),
    ),
    Topic(
        triggers=("量化", "quantization", "efficient", "高效", "压缩", "pruning"),
        query_term="efficient",
        filter_keywords=("efficient", "quantization", "pruning", "compression", "distillation"),
    ),
    Topic(
        triggers=("检测", "detection", "目标检测", "object detection"),
        query_term="detection",
        filter_keywords=("detection", "object detection", "detector"),
    ),
    Topic(
        triggers=("分割", "segmentation"),
        query_term="segmentation",
        filter_keywords=("segmentation", "segment"),
    ),
    Topic(
        triggers=("生成", "generation", "generative"),
        query_term="generation",
        filter_keywords=("generation", "generative", "synthesis"),
    ),
    Topic(
        triggers=("图神经网络", "graph neural", "gnn", "图学习"),
        query_term="graph",
        filter_keywords=("graph neural", "gnn", "graph learning", "graph"),
    ),
    Topic(
        triggers=("强化学习", "reinforcement", "rl"),
        query_term="reinforcement learning",
        filter_keywords=("reinforcement learning", "rl", "policy", "reward"),
    ),
]

# 过于宽泛、导致几乎全量命中的词，仅在无更具体主题时使用
_BROAD_TOPICS: list[Topic] = [
    Topic(
        triggers=("大模型", "大语言模型", "llm", "language model"),
        query_term="language model",
        filter_keywords=("language model", "llm"),
    ),
    Topic(
        triggers=("nlp", "自然语言"),
        query_term="",
        filter_keywords=("natural language",),
    ),
]


def extract_topic(message: str) -> tuple[list[str], list[str]]:
    """从用户问题提取 (DBLP 查询词, 打分关键词)。"""
    lower = message.lower()
    query_terms: list[str] = []
    filter_keywords: list[str] = []

    for topic in _TOPIC_TAXONOMY:
        if any(t in lower or t in message for t in topic.triggers):
            if topic.query_term:
                query_terms.append(topic.query_term)
            filter_keywords.extend(topic.filter_keywords)

    if not query_terms:
        for topic in _BROAD_TOPICS:
            if any(t in lower or t in message for t in topic.triggers):
                if topic.query_term:
                    query_terms.append(topic.query_term)
                filter_keywords.extend(topic.filter_keywords)

    query_terms = list(dict.fromkeys(query_terms))[:2]
    filter_keywords = list(dict.fromkeys(filter_keywords))
    return query_terms, filter_keywords


def score_record(title: str, abstract: str, keywords: list[str]) -> int:
    """标题命中权重高于摘要。"""
    if not keywords:
        return 0
    title_lower = title.lower()
    text_lower = f"{title} {abstract}".lower()
    score = 0
    for kw in keywords:
        kw_lower = kw.lower()
        if kw_lower in title_lower:
            score += 10
        elif kw_lower in text_lower:
            score += 1
    return score
