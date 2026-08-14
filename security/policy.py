"""权限策略引擎 —— 按信任分级（T1–T5）判定工具调用如何放行。

判定语义（对应需求规格书 FR-8）：
- auto=True               → 直接执行；
- auto=False 且需审批     → 挂起等待审批门（T4）；
- auto=False 且不需审批   → 永不执行（T5，只出建议）。
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass(frozen=True)
class PolicyDecision:
    level: str
    auto: bool            # 是否自动执行
    needs_approval: bool  # 是否路由到审批门
    audit: bool           # 是否写审计日志


def _truthy(value: object) -> bool:
    """严格布尔：True 或字面量 true/yes/on/1；'never' 等一律 False。"""
    if value is True:
        return True
    if isinstance(value, str):
        return value.strip().lower() in {"true", "yes", "on", "1"}
    return False


class TrustPolicy:
    def __init__(self, path: str | Path) -> None:
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        self._levels: dict = raw["trust_levels"]

    def decide(self, trust_level: str) -> PolicyDecision:
        spec = self._levels.get(trust_level)
        if spec is None:
            raise ValueError(f"未知信任级别: {trust_level}")
        return PolicyDecision(
            level=trust_level,
            auto=_truthy(spec.get("auto", False)),
            needs_approval=_truthy(spec.get("approval", False)),
            audit=_truthy(spec.get("audit", False)),
        )
