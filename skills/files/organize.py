"""文件技能 · 整理归档（T3，审计+可回滚）：按扩展名把文件归入子文件夹。"""
from __future__ import annotations

import shutil
from pathlib import Path

from core.skill import Skill, SkillResult


class OrganizeFilesSkill(Skill):
    name = "files.organize"
    description = "把目录中的文件按扩展名归入对应子文件夹（可自定义映射规则），可回滚"
    trust_level = "T3"
    input_schema = {
        "type": "object",
        "properties": {
            "path": {"type": "string"},
            "rules": {"type": "object"},  # 可选：{"docx": "文档", ...}
        },
        "required": ["path"],
    }

    def run(self, params: dict) -> SkillResult:
        root = Path(params.get("path", ""))
        if not root.is_dir():
            return SkillResult.failure(f"目录不存在：{root}")
        rules = params.get("rules") or {}
        moved: list[tuple[Path, Path]] = []
        for f in sorted(root.iterdir()):
            if not f.is_file():
                continue
            ext = f.suffix.lstrip(".").lower() or "无扩展名"
            target_dir = root / str(rules.get(ext, ext))
            target_dir.mkdir(exist_ok=True)
            dest = target_dir / f.name
            if dest.exists():
                continue
            shutil.move(str(f), str(dest))
            moved.append((dest, f))

        def rollback() -> None:
            for dest, src in moved:
                if dest.exists():
                    shutil.move(str(dest), str(src))
            for sub in sorted(root.iterdir()):
                if sub.is_dir() and not any(sub.iterdir()):
                    sub.rmdir()

        return SkillResult.success(
            f"已把 {len(moved)} 个文件整理到分类子文件夹",
            {"moved": [str(d) for d, _ in moved]},
            rollback=rollback)
