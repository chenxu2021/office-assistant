"""日程技能 · 添加日程（T2，可回滚）：向本地 ICS 日历添加事件。"""
from __future__ import annotations

from pathlib import Path

from core.skill import Skill, SkillResult


class AddEventSkill(Skill):
    name = "calendar.add"
    description = "向本地 ICS 日历添加日程（日期 YYYY-MM-DD，可选时间 HH:MM）"
    trust_level = "T2"
    input_schema = {
        "type": "object",
        "properties": {
            "summary": {"type": "string"},
            "date": {"type": "string"},
            "time": {"type": "string"},
            "path": {"type": "string"},
        },
        "required": ["summary", "date"],
    }

    def run(self, params: dict) -> SkillResult:
        p = Path(params.get("path") or "data/calendar.ics")
        p.parent.mkdir(parents=True, exist_ok=True)
        summary = str(params["summary"]).strip()
        d = str(params["date"]).replace("-", "")
        t = str(params.get("time") or "").replace(":", "")
        if len(d) != 8 or not d.isdigit():
            return SkillResult.failure(f"日期格式应为 YYYY-MM-DD：{params['date']}")
        if t and (len(t) != 4 or not t.isdigit()):
            return SkillResult.failure(f"时间格式应为 HH:MM：{params.get('time')}")
        existed = p.exists()
        original = p.read_text(encoding="utf-8", errors="replace") if existed else ""
        block = (f"BEGIN:VEVENT\nDTSTART:{d}{'T' + t + '00' if t else ''}\n"
                 f"SUMMARY:{summary}\nEND:VEVENT\n")
        if not existed:
            content = "BEGIN:VCALENDAR\nVERSION:2.0\n" + block + "END:VCALENDAR\n"
        else:
            content = original.replace("END:VCALENDAR", block + "END:VCALENDAR", 1)
        p.write_text(content, encoding="utf-8")

        def rollback() -> None:
            if existed:
                p.write_text(original, encoding="utf-8")
            else:
                p.unlink(missing_ok=True)

        return SkillResult.success(
            f"已添加日程：{summary}（{params['date']}"
            f"{(' ' + str(params['time'])) if t else ''}）",
            rollback=rollback)
