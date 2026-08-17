"""文件技能 · 备份复制（T3，审计+可回滚）：复制文件到目标目录。"""
from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path

from core.skill import Skill, SkillResult


class CopyFileSkill(Skill):
    name = "files.copy"
    description = "备份/复制文件到目标目录（默认 data/backup），同名自动加时间戳后缀，可回滚"
    trust_level = "T3"
    input_schema = {
        "type": "object",
        "properties": {
            "src": {"type": "string"},
            "dst_dir": {"type": "string"},
        },
        "required": ["src"],
    }

    def run(self, params: dict) -> SkillResult:
        src = Path(params.get("src", ""))
        if not src.is_file():
            return SkillResult.failure(f"源文件不存在：{src}")
        dst_dir = Path(params.get("dst_dir") or "data/backup")
        dst_dir.mkdir(parents=True, exist_ok=True)
        dst = dst_dir / src.name
        if dst.exists():
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            dst = dst_dir / f"{src.stem}_{stamp}{src.suffix}"
        shutil.copy2(src, dst)

        def rollback() -> None:
            dst.unlink(missing_ok=True)

        return SkillResult.success(
            f"已备份 {src.name} → {dst}",
            {"artifacts": [str(dst)]},
            rollback=rollback)
