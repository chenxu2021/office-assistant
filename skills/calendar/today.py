"""日程技能 · 今日日程（T1）：读取本地 ICS 日历，返回今日起日程。"""
from __future__ import annotations

from pathlib import Path

from core.skill import Skill, SkillResult
from skills.calendar.ics import parse_ics, upcoming


class TodayEventsSkill(Skill):
    name = "calendar.today"
    description = "读取本地 ICS 日历文件，返回今天及未来的日程事件"
    trust_level = "T1"
    input_schema = {
        "type": "object",
        "properties": {"path": {"type": "string"}},
    }

    def run(self, params: dict) -> SkillResult:
        p = Path(params.get("path") or "data/calendar.ics")
        if not p.exists():
            return SkillResult.success("日历还没有日程（文件不存在）", {"events": []})
        events = parse_ics(p.read_text(encoding="utf-8", errors="replace"))
        result = upcoming(events)
        return SkillResult.success(
            f"今日起共有 {len(result)} 个日程", {"events": result})
