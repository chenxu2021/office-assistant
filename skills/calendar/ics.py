"""日程技能 · 本地 ICS 解析（共享工具，P1 本地优先；Exchange 适配器 P2）。"""
from __future__ import annotations

import re
from datetime import date


def parse_ics(text: str) -> list[dict]:
    """解析 ICS 文本中的 VEVENT 块，返回 [{date, time, summary}, ...]。"""
    events: list[dict] = []
    for block in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", text, re.S):
        dt = re.search(r"DTSTART(?:;[^:]*)?:(\d{8})(?:T(\d{4}))?", block)
        summary = re.search(r"SUMMARY:([^\r\n]+)", block)
        if dt:
            events.append({
                "date": f"{dt.group(1)[:4]}-{dt.group(1)[4:6]}-{dt.group(1)[6:]}",
                "time": dt.group(2) or "",
                "summary": (summary.group(1) if summary else "（无标题）").strip(),
            })
    return events


def upcoming(events: list[dict]) -> list[dict]:
    """过滤并排序今日起的日程。"""
    today = date.today().isoformat()
    result = [e for e in events if e["date"] >= today]
    result.sort(key=lambda e: (e["date"], e.get("time", "")))
    return result
