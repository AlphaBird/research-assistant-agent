"""顶会检索 Skill 测试（多 venue）。"""

import pytest

from schemas.models import SearchStrategy
from orchestrator.router import classify_by_rules
from skills import ConferenceSearchSkill, get_skill_for
from skills.conference_search import detect_conference_intent
from skills.conference_search.venues import find_venue
from utils.search_queries import build_search_queries

ACL_QUERY = "2026年ACL录用的论文，请将LLM Agent领域的重要论文做个整理。"
NEURIPS_QUERY = "2023 NeurIPS 有哪些扩散模型(diffusion)的重要论文？"
ICLR_QUERY = "ICLR 2024 accepted papers about reasoning"
CVPR_QUERY = "CVPR 2023 目标检测(detection)论文整理"


# ---------------- 单元测试（无网络） ----------------

def test_find_venue_aliases():
    assert find_venue("nips 2022 论文").canonical == "NeurIPS"
    assert find_venue("neurips paper").canonical == "NeurIPS"
    assert find_venue("2026年ACL录用").canonical == "ACL"
    assert find_venue("use oracle db") is None  # 子串不误匹配


@pytest.mark.parametrize("query,venue,year", [
    (ACL_QUERY, "ACL", 2026),
    (NEURIPS_QUERY, "NeurIPS", 2023),
    (ICLR_QUERY, "ICLR", 2024),
    (CVPR_QUERY, "CVPR", 2023),
])
def test_detect_multi_venue_intent(query, venue, year):
    intent = detect_conference_intent(query)
    assert intent is not None
    assert intent.venue == venue
    assert intent.year == year
    assert intent.publisher_domains


def test_router_uses_conference_strategy():
    for query in (ACL_QUERY, NEURIPS_QUERY, CVPR_QUERY):
        route = classify_by_rules(query)
        assert route is not None, query
        assert route.search_strategy == SearchStrategy.CONFERENCE_PAPERS
        assert route.conference_intent is not None


def test_skill_registry_dispatch():
    skill = get_skill_for(NEURIPS_QUERY)
    assert isinstance(skill, ConferenceSearchSkill)
    assert get_skill_for("你好在吗") is None


def test_build_search_queries_not_chinese_sentence():
    for query in (ACL_QUERY, CVPR_QUERY):
        for q in build_search_queries(query):
            chinese = sum(1 for c in q if "\u4e00" <= c <= "\u9fff")
            assert chinese < len(q) * 0.4 or len(q) <= 20


# ---------------- 集成测试（网络） ----------------

@pytest.mark.integration
def test_dblp_acl_agent():
    intent = detect_conference_intent("ACL 2024 papers about agent")
    bundle = ConferenceSearchSkill().run(intent)
    assert len(bundle.items) >= 10
    assert all("aclanthology.org" in i.url for i in bundle.items)


@pytest.mark.integration
def test_dblp_neurips_diffusion():
    intent = detect_conference_intent("NeurIPS 2023 diffusion papers")
    bundle = ConferenceSearchSkill().run(intent)
    assert bundle.items
    assert any("nips.cc" in i.url or "neurips.cc" in i.url for i in bundle.items)


@pytest.mark.integration
def test_dblp_cvpr():
    intent = detect_conference_intent("CVPR 2023 detection papers")
    bundle = ConferenceSearchSkill().run(intent)
    assert bundle.items
    assert all(
        any(d in i.url for d in ("thecvf.com", "doi.org", "ieee", "computer.org"))
        for i in bundle.items
    )


@pytest.mark.integration
def test_no_arxiv_in_conference_mode():
    for query in ("ACL 2024 agent papers", "NeurIPS 2023 diffusion papers"):
        intent = detect_conference_intent(query)
        bundle = ConferenceSearchSkill().run(intent)
        assert bundle.items
        for item in bundle.items:
            assert "arxiv.org" not in item.url


@pytest.mark.integration
def test_all_urls_from_known_publishers():
    from skills.conference_search.venues import all_publisher_domains

    domains = all_publisher_domains()
    intent = detect_conference_intent("ICLR 2024 reasoning papers")
    bundle = ConferenceSearchSkill().run(intent)
    assert bundle.items
    for item in bundle.items:
        assert any(d in item.url for d in domains), item.url
