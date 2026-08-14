"""小猫状态机 —— 表达层状态（docs/02-架构设计.md §2.1）。

7 状态：待命/倾听/思考/执行/等待审批/完成/出错。
状态转移有合法集校验，非法转移直接拒绝（前端动画据此驱动）。
"""
from __future__ import annotations

from enum import Enum


class CatState(str, Enum):
    IDLE = "idle"
    LISTENING = "listening"
    THINKING = "thinking"
    WORKING = "working"
    WAITING_APPROVAL = "waiting_approval"
    SUCCESS = "success"
    ERROR = "error"

    @property
    def asset(self) -> str:
        """对应 persona/assets/ 下的 SVG 变体文件名（P1 制作动画变体）。"""
        return f"nick-cat-{self.value}.svg"


# 合法转移集：等待审批 → 执行（批准后）/ 待命（驳回后）
_ALLOWED: dict[CatState, frozenset[CatState]] = {
    CatState.IDLE: frozenset({CatState.LISTENING}),
    CatState.LISTENING: frozenset({CatState.THINKING, CatState.IDLE}),
    CatState.THINKING: frozenset({CatState.WORKING, CatState.WAITING_APPROVAL,
                                  CatState.SUCCESS, CatState.ERROR}),
    CatState.WORKING: frozenset({CatState.THINKING, CatState.WAITING_APPROVAL,
                                 CatState.SUCCESS, CatState.ERROR}),
    CatState.WAITING_APPROVAL: frozenset({CatState.WORKING, CatState.IDLE}),
    CatState.SUCCESS: frozenset({CatState.IDLE}),
    CatState.ERROR: frozenset({CatState.IDLE}),
}


class StateMachine:
    def __init__(self) -> None:
        self._state = CatState.IDLE

    @property
    def state(self) -> CatState:
        return self._state

    def transition(self, target: CatState) -> None:
        if target not in _ALLOWED.get(self._state, frozenset()):
            raise ValueError(f"非法状态转移: {self._state.value} -> {target.value}")
        self._state = target
