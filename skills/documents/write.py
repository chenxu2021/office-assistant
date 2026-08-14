"""文档技能 · 写入（T2，审计+可回滚）：写 txt/md 或生成 docx。"""
from __future__ import annotations

from pathlib import Path

from core.skill import Skill, SkillResult


class WriteDocumentSkill(Skill):
    name = "documents.write"
    description = "把文本写入 txt/md 文件，或生成 docx 文档（先备份原文件，可回滚）"
    trust_level = "T2"
    input_schema = {
        "type": "object",
        "properties": {
            "path": {"type": "string"},
            "content": {"type": "string"},
            "title": {"type": "string"},
        },
        "required": ["path", "content"],
    }

    def run(self, params: dict) -> SkillResult:
        p = Path(params.get("path", ""))
        if not p.parent.exists():
            return SkillResult.failure(f"目录不存在：{p.parent}")
        content = str(params.get("content", ""))
        backup = None
        if p.exists():
            backup = p.with_suffix(p.suffix + ".bak")
            if backup.exists():
                return SkillResult.failure(f"上次备份未清理：{backup}")
            p.rename(backup)
        try:
            if p.suffix.lower() == ".docx":
                from docx import Document
                doc = Document()
                if params.get("title"):
                    doc.add_heading(str(params["title"]), level=1)
                for line in content.splitlines() or [""]:
                    doc.add_paragraph(line)
                doc.save(str(p))
            else:
                p.write_text(content, encoding="utf-8")
        except Exception as e:  # noqa: BLE001 —— 失败还原备份
            p.unlink(missing_ok=True)
            if backup:
                backup.rename(p)
            return SkillResult.failure(str(e))

        def rollback() -> None:
            p.unlink(missing_ok=True)
            if backup:
                backup.rename(p)

        return SkillResult.success(
            f"已写入 {p}（{len(content)} 字符）",
            {"path": str(p)}, rollback=rollback)
