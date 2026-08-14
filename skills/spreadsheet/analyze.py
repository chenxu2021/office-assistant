"""表格技能 · 结构分析（T1）：csv/xlsx 行列数与数值列统计。"""
from __future__ import annotations

import csv
from pathlib import Path

from core.skill import Skill, SkillResult


class AnalyzeSpreadsheetSkill(Skill):
    name = "spreadsheet.analyze"
    description = "读取 csv/xlsx 表格，返回行列数、列名与数值列统计（计数/求和/均值/最大/最小）"
    trust_level = "T1"
    input_schema = {
        "type": "object",
        "properties": {"path": {"type": "string"}},
        "required": ["path"],
    }

    @staticmethod
    def _load(p: Path) -> tuple[list, list] | tuple[None, None]:
        if p.suffix.lower() == ".csv":
            with p.open(encoding="utf-8-sig", newline="") as f:
                rows = list(csv.reader(f))
            if not rows:
                return [], []
            return rows[0], rows[1:]
        if p.suffix.lower() == ".xlsx":
            from openpyxl import load_workbook
            wb = load_workbook(p, data_only=True)
            ws = wb.active
            rows = [[str(c.value) if c.value is not None else ""
                     for c in r] for r in ws.iter_rows()]
            if not rows:
                return [], []
            return rows[0], rows[1:]
        return None, None

    def run(self, params: dict) -> SkillResult:
        p = Path(params.get("path", ""))
        if not p.exists():
            return SkillResult.failure(f"文件不存在：{p}")
        headers, data = self._load(p)
        if headers is None:
            return SkillResult.failure(f"不支持的格式：{p.suffix}（支持 csv/xlsx）")
        stats: dict = {}
        for idx, name in enumerate(headers):
            vals = []
            for row in data:
                if idx < len(row):
                    try:
                        vals.append(float(row[idx]))
                    except (ValueError, TypeError):
                        pass
            if vals:
                stats[name] = {
                    "count": len(vals),
                    "sum": round(sum(vals), 4),
                    "mean": round(sum(vals) / len(vals), 4),
                    "max": max(vals),
                    "min": min(vals),
                }
        return SkillResult.success(
            f"表格 {p.name}：{len(data)} 行 × {len(headers)} 列；"
            f"数值列：{list(stats) or '无'}",
            {"rows": len(data), "columns": headers, "stats": stats},
        )
