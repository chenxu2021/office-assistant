"""记忆系统 · 事实记忆（需求 FR-7.3 首版）。

SQLite 单表单事实库，存储主人指令性事实（如"周报都用 A 模板"）。
P1 后续扩展：会话短期记忆 + 向量长期记忆（docs/02-架构设计.md §2.2）。
"""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path


class FactMemory:
    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self._path, check_same_thread=False)
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS facts ("
            " id INTEGER PRIMARY KEY AUTOINCREMENT,"
            " key TEXT UNIQUE NOT NULL,"
            " value TEXT NOT NULL,"
            " updated_at TEXT NOT NULL)"
        )

    def set(self, key: str, value: object) -> None:
        payload = json.dumps(value, ensure_ascii=False)
        now = datetime.now(timezone.utc).isoformat()
        with self._lock:
            self._conn.execute(
                "INSERT INTO facts(key, value, updated_at) VALUES(?,?,?)"
                " ON CONFLICT(key) DO UPDATE SET"
                " value=excluded.value, updated_at=excluded.updated_at",
                (key, payload, now),
            )
            self._conn.commit()

    def get(self, key: str) -> object | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT value FROM facts WHERE key=?", (key,)
            ).fetchone()
        return json.loads(row[0]) if row else None

    def delete(self, key: str) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM facts WHERE key=?", (key,))
            self._conn.commit()
            return cur.rowcount > 0

    def keys(self) -> list[str]:
        with self._lock:
            rows = self._conn.execute("SELECT key FROM facts ORDER BY key").fetchall()
        return [r[0] for r in rows]

    def close(self) -> None:
        self._conn.close()
