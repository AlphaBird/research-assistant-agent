"""顶会 venue 注册表：别名、DBLP 检索 key、出版商域名。"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Venue:
    canonical: str
    aliases: tuple[str, ...]
    dblp_keys: tuple[str, ...]
    publisher_domains: tuple[str, ...]
    display: str
    is_nlp: bool = False
    acl_volumes: tuple[str, ...] = ()


VENUE_REGISTRY: list[Venue] = [
    # ---- NLP (ACL Anthology) ----
    Venue(
        canonical="ACL",
        aliases=("acl",),
        dblp_keys=("ACL",),
        publisher_domains=("aclanthology.org", "aclweb.org"),
        display="ACL",
        is_nlp=True,
        acl_volumes=("acl-long", "acl-short", "findings-acl"),
    ),
    Venue(
        canonical="EMNLP",
        aliases=("emnlp",),
        dblp_keys=("EMNLP",),
        publisher_domains=("aclanthology.org", "aclweb.org"),
        display="EMNLP",
        is_nlp=True,
        acl_volumes=("emnlp-main", "emnlp-short", "findings-emnlp"),
    ),
    Venue(
        canonical="NAACL",
        aliases=("naacl",),
        dblp_keys=("NAACL", "NAACL-HLT"),
        publisher_domains=("aclanthology.org", "aclweb.org"),
        display="NAACL",
        is_nlp=True,
        acl_volumes=("naacl-long", "naacl-short", "findings-naacl"),
    ),
    Venue(
        canonical="COLING",
        aliases=("coling",),
        dblp_keys=("COLING",),
        publisher_domains=("aclanthology.org", "aclweb.org"),
        display="COLING",
        is_nlp=True,
        acl_volumes=("coling-main",),
    ),
    Venue(
        canonical="EACL",
        aliases=("eacl",),
        dblp_keys=("EACL",),
        publisher_domains=("aclanthology.org", "aclweb.org"),
        display="EACL",
        is_nlp=True,
        acl_volumes=("eacl-long", "eacl-short", "findings-eacl"),
    ),
    Venue(
        canonical="CoNLL",
        aliases=("conll",),
        dblp_keys=("CoNLL",),
        publisher_domains=("aclanthology.org", "aclweb.org"),
        display="CoNLL",
        is_nlp=True,
        acl_volumes=("conll-1",),
    ),
    # ---- ML / AI ----
    Venue(
        canonical="NeurIPS",
        aliases=("neurips", "nips"),
        dblp_keys=("NeurIPS", "NIPS"),
        publisher_domains=("papers.nips.cc", "proceedings.neurips.cc", "openreview.net"),
        display="NeurIPS",
    ),
    Venue(
        canonical="ICML",
        aliases=("icml",),
        dblp_keys=("ICML",),
        publisher_domains=("proceedings.mlr.press", "openreview.net"),
        display="ICML",
    ),
    Venue(
        canonical="ICLR",
        aliases=("iclr",),
        dblp_keys=("ICLR",),
        publisher_domains=("openreview.net",),
        display="ICLR",
    ),
    Venue(
        canonical="AAAI",
        aliases=("aaai",),
        dblp_keys=("AAAI",),
        publisher_domains=("ojs.aaai.org", "aaai.org", "doi.org"),
        display="AAAI",
    ),
    Venue(
        canonical="IJCAI",
        aliases=("ijcai",),
        dblp_keys=("IJCAI",),
        publisher_domains=("ijcai.org", "doi.org"),
        display="IJCAI",
    ),
    # ---- Computer Vision ----
    Venue(
        canonical="CVPR",
        aliases=("cvpr",),
        dblp_keys=("CVPR",),
        publisher_domains=("openaccess.thecvf.com", "doi.org", "ieeexplore.ieee.org", "computer.org"),
        display="CVPR",
    ),
    Venue(
        canonical="ICCV",
        aliases=("iccv",),
        dblp_keys=("ICCV",),
        publisher_domains=("openaccess.thecvf.com", "doi.org", "ieeexplore.ieee.org", "computer.org"),
        display="ICCV",
    ),
    Venue(
        canonical="ECCV",
        aliases=("eccv",),
        dblp_keys=("ECCV",),
        publisher_domains=("doi.org", "link.springer.com", "ecva.net"),
        display="ECCV",
    ),
    Venue(
        canonical="WACV",
        aliases=("wacv",),
        dblp_keys=("WACV",),
        publisher_domains=("openaccess.thecvf.com", "doi.org", "ieeexplore.ieee.org"),
        display="WACV",
    ),
    # ---- Data Mining / IR / Web ----
    Venue(
        canonical="KDD",
        aliases=("kdd", "sigkdd"),
        dblp_keys=("KDD",),
        publisher_domains=("dl.acm.org", "doi.org"),
        display="KDD",
    ),
    Venue(
        canonical="WWW",
        aliases=("www", "the web conference", "webconf"),
        dblp_keys=("WWW",),
        publisher_domains=("dl.acm.org", "doi.org"),
        display="WWW (The Web Conference)",
    ),
    Venue(
        canonical="SIGIR",
        aliases=("sigir",),
        dblp_keys=("SIGIR",),
        publisher_domains=("dl.acm.org", "doi.org"),
        display="SIGIR",
    ),
]


_ALIAS_INDEX: dict[str, Venue] = {}
for _v in VENUE_REGISTRY:
    for _alias in _v.aliases:
        _ALIAS_INDEX[_alias.lower()] = _v
    _ALIAS_INDEX[_v.canonical.lower()] = _v


def find_venue(text: str) -> Venue | None:
    """在文本中识别会议（ASCII 边界匹配，兼容中英文相邻，优先长别名）。"""
    import re

    lower = text.lower()
    matches: list[tuple[int, Venue]] = []
    for alias, venue in _ALIAS_INDEX.items():
        if " " in alias:
            if alias in lower:
                matches.append((len(alias), venue))
        # 用 ASCII 边界（前后非 a-z0-9），避免中文相邻导致 \b 失效，
        # 也避免 "oracle" 命中 "acl" 这类子串误匹配。
        elif re.search(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])", lower):
            matches.append((len(alias), venue))
    if not matches:
        return None
    matches.sort(key=lambda m: m[0], reverse=True)
    return matches[0][1]


def get_venue(canonical: str) -> Venue | None:
    return _ALIAS_INDEX.get(canonical.lower())


def all_aliases() -> tuple[str, ...]:
    return tuple(_ALIAS_INDEX.keys())


def all_publisher_domains() -> tuple[str, ...]:
    domains: set[str] = set()
    for venue in VENUE_REGISTRY:
        domains.update(venue.publisher_domains)
    domains.add("dblp.org")
    return tuple(sorted(domains))
