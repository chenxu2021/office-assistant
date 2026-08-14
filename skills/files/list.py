"""文件技能 · 目录列表（T1 只读）。"""
from __future__ import annotations

from pathlib import Path

from core.skill import Skill, SkillResult


class ListFilesSkill(Skill):
    name = "files.list"
    description = "列出指定目录下的文件与子目录（名称/类型/大小），T1 只读"
    trust_level = "T1"
    input_schema = {
        "type": "object",
        "properties": {"path": {"type": "string"}},
        "required": ["path"],
    }

    def run(self, params: dict) -> SkillResult:
        p = Path(params.get("path", "."))
        if not p.exists():
            return SkillResult.failure(f"目录不存在：{p}")
        if not p.is_dir():
            return SkillResult.failure(f"不是目录：{p}")
        entries = []
        for f in sorted(p.iterdir()):
            if f.is_dir():
                entries.append({"name": f.name, "type": "dir"})
            else:
                entries.append(
                    {"name": f.name, "type": "file", "size": f.stat().st_size})
        return SkillResult.success(
            f"目录 {p} 共 {len(entries)} 项", {"entries": entries})
