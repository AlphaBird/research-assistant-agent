"""Skill 注册表：Agent 可插拔能力的统一入口。"""

from skills.base import Skill
from skills.conference_search import ConferenceSearchSkill

SKILL_REGISTRY: list[Skill] = [
    ConferenceSearchSkill(),
]


def get_skill_for(message: str) -> Skill | None:
    """返回第一个能处理该消息的 Skill。"""
    for skill in SKILL_REGISTRY:
        if skill.can_handle(message):
            return skill
    return None


def get_skill(name: str) -> Skill | None:
    for skill in SKILL_REGISTRY:
        if skill.name == name:
            return skill
    return None


__all__ = ["SKILL_REGISTRY", "Skill", "ConferenceSearchSkill", "get_skill", "get_skill_for"]
