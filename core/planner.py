"""任务规划器 —— 主人指令 → 技能调用步骤序列（docs/02-架构设计.md §2.2）。

- 规划输出 JSON：{"steps":[{"skill":"...","params":{...},"note":"..."}]}
- schema 校验失败则整体报错：宁可不执行，绝不瞎执行（NFR-4）。
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Callable

from core.llm import LLMClient

_SYSTEM_PROMPT = (
    "你是任务规划器。把用户指令拆解为技能调用步骤，只输出 JSON，"
    '格式：{"steps":[{"skill":"<技能名>","params":{...},"note":"<说明>"}]}。'
    "只能从可用技能清单中选择 skill，指令无法用技能完成时输出空 steps。"
)


@dataclass
class PlanStep:
    skill: str
    params: dict = field(default_factory=dict)
    note: str = ""


@dataclass
class Plan:
    steps: list[PlanStep]

    @property
    def empty(self) -> bool:
        return not self.steps


class Planner:
    def __init__(self, llm: LLMClient,
                 skill_catalog: Callable[[], list[dict]] | None = None,
                 context: str = "") -> None:
        self._llm = llm
        self._catalog = skill_catalog
        self._context = context

    def plan(self, instruction: str) -> Plan:
        system = _SYSTEM_PROMPT
        if self._context:
            system += "\n主人环境信息：\n" + self._context
        if self._catalog:
            catalog = self._catalog()
            system += ("\n可用技能清单：\n"
                       + json.dumps(catalog, ensure_ascii=False))
        resp = self._llm.chat(
            [
                {"role": "system", "content": system},
                {"role": "user", "content": instruction},
            ],
            json_mode=True,
        )
        return self._parse(resp.content)

    @staticmethod
    def _parse(content: str) -> Plan:
        try:
            data = json.loads(content)
        except json.JSONDecodeError as e:
            raise ValueError(f"规划器输出不是合法 JSON: {e}") from e
        raw_steps = data.get("steps")
        if not isinstance(raw_steps, list):
            raise ValueError("规划输出缺少 steps 数组")
        steps: list[PlanStep] = []
        for s in raw_steps:
            if not isinstance(s, dict) or not s.get("skill"):
                raise ValueError(f"步骤缺少 skill 字段: {s!r}")
            steps.append(
                PlanStep(
                    skill=str(s["skill"]),
                    params=s.get("params") if isinstance(s.get("params"), dict) else {},
                    note=str(s.get("note", "")),
                )
            )
        return Plan(steps=steps)
