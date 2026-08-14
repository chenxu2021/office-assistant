"""审计日志 —— T2+ 操作全量留痕（JSONL 追加写，线程安全）。

字段约定见 docs/02-架构设计.md §6：
ts, trace_id, skill, params_hash, trust_level, action,
before_snapshot, after_snapshot, user_decision, result
"""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path


class AuditLog:
    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def record(self, **fields: object) -> None:
        entry = {"ts": datetime.now(timezone.utc).isoformat(), **fields}
        with self._lock:
            with self._path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def recent(self, n: int = 20) -> list[dict]:
        """返回最近 n 条审计记录（供 GUI 动态面板展示，FR-8 可回溯）。"""
        if not self._path.exists():
            return []
        with self._lock:
            lines = self._path.read_text(encoding="utf-8").splitlines()
        entries: list[dict] = []
        for line in lines[-n:]:
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return entries
