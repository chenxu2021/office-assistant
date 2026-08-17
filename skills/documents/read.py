"""文档技能 · 读取（T1 只读）：txt/md/csv 文本、docx 段落。"""
from __future__ import annotations

from pathlib import Path

from core.skill import Skill, SkillResult


class ReadDocumentSkill(Skill):
    name = "documents.read"
    description = "读取文本类文件内容（txt/md/csv/docx/pdf），返回原文或截取片段"
    trust_level = "T1"
    input_schema = {
        "type": "object",
        "properties": {
            "path": {"type": "string"},
            "max_chars": {"type": "integer"},
        },
        "required": ["path"],
    }

    def run(self, params: dict) -> SkillResult:
        p = Path(params.get("path", ""))
        if not p.exists():
            return SkillResult.failure(f"文件不存在：{p}")
        if p.suffix.lower() == ".docx":
            try:
                from docx import Document
            except ImportError:
                return SkillResult.failure("python-docx 未安装")
            doc = Document(str(p))
            text = "\n".join(par.text for par in doc.paragraphs if par.text.strip())
        elif p.suffix.lower() == ".pdf":
            try:
                from pypdf import PdfReader
            except ImportError:
                return SkillResult.failure("pypdf 未安装")
            try:
                reader = PdfReader(str(p))
                text = "\n".join(
                    (page.extract_text() or "") for page in reader.pages)
            except Exception as e:  # noqa: BLE001 —— 加密/损坏 PDF 如实上报
                return SkillResult.failure(f"PDF 读取失败：{e}")
        else:
            try:
                text = p.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                text = p.read_text(encoding="gbk", errors="replace")
        limit = int(params.get("max_chars") or 4000)
        return SkillResult.success(
            f"已读取 {p.name}（全文 {len(text)} 字符，返回前 {min(len(text), limit)} 字符）",
            {"content": text[:limit], "path": str(p), "size": len(text)},
        )
