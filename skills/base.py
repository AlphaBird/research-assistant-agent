"""Skill 抽象：可插拔的 Agent 能力单元。"""

from abc import ABC, abstractmethod

from schemas.models import MaterialsBundle


class Skill(ABC):
    """一个自包含的 Agent 能力。"""

    name: str = "skill"
    description: str = ""

    @abstractmethod
    def can_handle(self, message: str) -> bool:
        """该 Skill 是否能处理此用户消息。"""

    @abstractmethod
    def detect_intent(self, message: str):
        """解析结构化意图；无法处理时返回 None。"""

    @abstractmethod
    def run(self, intent) -> MaterialsBundle:
        """按意图执行并返回材料。"""
