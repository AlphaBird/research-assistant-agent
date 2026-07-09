# Research Assistant — Lead Agent 技术调研助理

基于 **Lead Agent + 工具层 + 轻量路由** 架构的技术调研系统。单 Cursor Agent 会话内完成推理与回答，检索/抓取作为 Python 工具注入上下文。

## 架构

```
User → Router（规则 + 可选 LLM 分类）
     → chitchat: 单次 LLM 回复
     → qa/research: Search + Fetch → Lead Agent 综合回答
```

| 类型 | 说明 | LLM 调用 |
|------|------|---------|
| `chitchat` | 打招呼、感谢 | ~1 次 |
| `qa` | 概念解释、单篇论文解读 | 2–3 次 |
| `research` | 领域综述、多源对比 | 3–4 次 |

**核心原则**：回答优先（先给最佳回答，文末简要说明局限）；Tools not Agents。

## Skill：顶会检索

可插拔的 Skill 能力（`skills/`），当问题命中「某顶会 + 年份 + 论文列表」意图时自动接管，直接从权威出版源检索真实论文，杜绝幻觉。

```
skills/
  base.py                     # Skill 抽象 + 注册表（skills/__init__.py）
  conference_search/
    intent.py                 # 多 venue 意图识别
    venues.py                 # venue 注册表（别名/DBLP key/出版域名）
    filtering.py              # 主题识别、DBLP 查询词、结果打分
    sources/
      dblp.py                 # DBLP 统一 API（骨干，覆盖全部会议）
      acl_anthology.py        # ACL Anthology 摘要增强（NLP 会议）
```

- **数据源**：DBLP 统一 API 作骨干（服务端按 venue+year+主题过滤），ACL Anthology 为 NLP 会议补充摘要。
- **覆盖会议**：ACL/EMNLP/NAACL/COLING/EACL/CoNLL、NeurIPS/ICML/ICLR/AAAI/IJCAI、CVPR/ICCV/ECCV/WACV、KDD/WWW/SIGIR。
- **扩展新会议**：仅需在 `venues.py` 的 `VENUE_REGISTRY` 增加一条。
- **可靠性**：引用强制来自出版源白名单域名，禁用 arXiv 泛搜，无结果时明确说明而非编造。

示例：「2023 年 NeurIPS 有哪些扩散模型论文」「CVPR 2023 目标检测论文整理」「ACL 2026 LLM Agent 论文」。

## 快速开始

```bash
cp .env.example .env
# 编辑 .env，设置 CURSOR_API_KEY（Cursor Dashboard → Integrations）

chmod +x start.sh
./start.sh
```

浏览器访问 http://localhost:8099

## 配置

| 环境变量 | 说明 | 默认值 |
|---------|------|--------|
| `CURSOR_API_KEY` | Cursor API Key | **必填** |
| `CURSOR_MODEL` | Cursor 模型 | `composer-2.5` |
| `TAVILY_API_KEY` | Tavily 搜索（可选） | 未配置时降级 DuckDuckGo |
| `MAX_FETCH_URLS` | 单次最多抓取 URL 数 | 5 |
| `MAX_SEARCH_QUERIES` | 单次最多检索词数 | 2 |
| `ROUTER_USE_LLM` | 规则不确定时用 LLM 分类 | `true` |
| `ANSWER_FIRST` | 回答优先模式 | `true` |
| `MAX_CONFERENCE_PAPERS` | 顶会检索单次最多论文数 | 30 |
| `DBLP_MAX_HITS` | DBLP 单次查询上限 | 100 |
| `CONFERENCE_ENRICH_ABSTRACTS` | NLP 会议摘要增强 | `true` |

## 说明

- Lead Agent 通过 `cursor-sdk` 的 `Agent.create()` + `agent.send()` 保持单会话上下文。
- 一次完整调研约 2–4 次 LLM 调用，目标响应时间 30–90 秒。
- API Key 获取：[Cursor Dashboard → Integrations](https://cursor.com/dashboard/integrations)

## API

- `POST /api/chat` — 发送消息，返回回答、引用、trace
- `POST /api/chat/stream` — SSE 流式进度 + 最终结果
- `GET /api/sessions/{id}/trace` — 获取执行轨迹
- `GET /api/sessions/{id}/sources` — 获取引用来源
