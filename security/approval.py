"""审批门 —— T4 动作挂起等待主人确认（docs/02-架构设计.md §2.4 / §6）。

生命周期：提交(pending) → 主人确认(approved) / 驳回(rejected) → 超时(expired)。
超时或已决的请求不可再批准/驳回。
"""
from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum


class ApprovalStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"


@dataclass
class ApprovalRequest:
    action: str                    # 如 "send_email"
    summary: str                   # 给主人看的一行摘要
    timeout_s: float = 300.0
    request_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    _status: ApprovalStatus = field(default=ApprovalStatus.PENDING, init=False)
    _created: float = field(default_factory=time.time, init=False)

    @property
    def status(self) -> ApprovalStatus:
        if (self._status is ApprovalStatus.PENDING
                and time.time() - self._created > self.timeout_s):
            self._status = ApprovalStatus.EXPIRED
        return self._status

    def approve(self) -> bool:
        if self.status is ApprovalStatus.PENDING:
            self._status = ApprovalStatus.APPROVED
            return True
        return False

    def reject(self) -> bool:
        if self.status is ApprovalStatus.PENDING:
            self._status = ApprovalStatus.REJECTED
            return True
        return False


class ApprovalGate:
    def __init__(self) -> None:
        self._pending: dict[str, ApprovalRequest] = {}
        self._lock = threading.Lock()

    def submit(self, action: str, summary: str, timeout_s: float = 300.0) -> ApprovalRequest:
        req = ApprovalRequest(action=action, summary=summary, timeout_s=timeout_s)
        with self._lock:
            self._pending[req.request_id] = req
        return req

    def decide(self, request_id: str, approve: bool) -> ApprovalRequest:
        with self._lock:
            req = self._pending[request_id]
        (req.approve if approve else req.reject)()
        return req

    def pending(self) -> list[ApprovalRequest]:
        return [r for r in self._pending.values() if r.status is ApprovalStatus.PENDING]
