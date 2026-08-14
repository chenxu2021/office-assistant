"""Skill 协议 —— 层间接口契约（docs/02-架构设计.md §5.1）。

所有技能插件实现本协议；核心只依赖此契约，不感知具体技能。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable


@dataclass
class SkillResult:
    """技能执行结果。可回滚技能必须提供 rollback。"""

    ok: bool
    data: dict | None = None
    message: str = ""
    rollback: Callable[[], None] | None = None

    @classmethod
    def success(
        cls,
        message: str = "",
        data: dict | None = None,
        rollback: Callable[[], None] | None = None,
    ) -> "SkillResult":
        return cls(ok=True, data=data, message=message, rollback=rollback)

    @classmethod
    def failure(cls, message: str) -> "SkillResult":
        return cls(ok=False, message=message)


class Skill:
    """技能插件基类：声明元信息并实现 run()。"""

    name: str = ""            # 唯一标识，如 "files.organize"
    description: str = ""     # 供模型做技能路由
    trust_level: str = "T2"   # T1–T5，见 config/trust_levels.yaml
    input_schema: dict = {}   # JSON Schema

    def run(self, params: dict) -> SkillResult:  # pragma: no cover
        raise NotImplementedError
