"""技能注册表 —— 技能即插件（ADR-3），按名称注册/查找。"""
from __future__ import annotations

from core.skill import Skill


class SkillRegistry:
    def __init__(self) -> None:
        self._skills: dict[str, Skill] = {}

    def register(self, skill: Skill) -> None:
        if not skill.name:
            raise ValueError("技能必须声明唯一 name")
        if skill.name in self._skills:
            raise ValueError(f"技能重复注册: {skill.name}")
        self._skills[skill.name] = skill

    def get(self, name: str) -> Skill:
        try:
            return self._skills[name]
        except KeyError:
            raise KeyError(f"未注册的技能: {name}") from None

    def names(self) -> list[str]:
        return sorted(self._skills)

    def describe(self) -> list[dict]:
        """供模型做技能路由的声明清单（name/description/trust_level/schema）。"""
        return [
            {
                "name": s.name,
                "description": s.description,
                "trust_level": s.trust_level,
                "input_schema": s.input_schema,
            }
            for s in self._skills.values()
        ]


# 全局单例：技能在应用启动时统一注册
registry = SkillRegistry()
