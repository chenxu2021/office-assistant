"""表格技能 · 分组汇总（T2，产物可回滚）：按列分组聚合数值列，输出结果 csv。"""
from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path

from core.skill import Skill, SkillResult
from skills.spreadsheet.analyze import AnalyzeSpreadsheetSkill


class GroupBySkill(Skill):
    name = "spreadsheet.groupby"
    description = "按指定列分组，对数值列做求和/均值/计数，输出结果 csv 文件"
    trust_level = "T2"
    input_schema = {
        "type": "object",
        "properties": {
            "path": {"type": "string"},
            "group_by": {"type": "string"},
            "value_col": {"type": "string"},
            "agg": {"type": "string", "enum": ["sum", "mean", "count"]},
            "output": {"type": "string"},
        },
        "required": ["path", "group_by", "value_col", "output"],
    }

    def run(self, params: dict) -> SkillResult:
        p = Path(params.get("path", ""))
        headers, data = AnalyzeSpreadsheetSkill._load(p)
        if headers is None:
            return SkillResult.failure(f"无法读取表格：{p}")
        gk = str(params["group_by"])
        vk = str(params["value_col"])
        if gk not in headers:
            return SkillResult.failure(f"分组列不存在：{gk}（可选：{headers}）")
        if vk not in headers:
            return SkillResult.failure(f"数值列不存在：{vk}（可选：{headers}）")
        gi, vi = headers.index(gk), headers.index(vk)
        agg = str(params.get("agg", "sum"))
        groups: dict[str, list[float]] = defaultdict(list)
        for row in data:
            if gi < len(row) and vi < len(row):
                try:
                    groups[str(row[gi])].append(float(row[vi]))
                except (ValueError, TypeError):
                    continue
        if agg == "count":
            out = {k: len(v) for k, v in groups.items()}
        elif agg == "mean":
            out = {k: round(sum(v) / len(v), 4) for k, v in groups.items()}
        else:
            out = {k: round(sum(v), 4) for k, v in groups.items()}
        out_path = Path(params["output"])
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with out_path.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow([gk, f"{vk}_{agg}"])
            for k, v in sorted(out.items()):
                w.writerow([k, v])

        def rollback() -> None:
            out_path.unlink(missing_ok=True)

        return SkillResult.success(
            f"已按「{gk}」分组完成 {agg}，共 {len(out)} 组，结果：{out_path}",
            {"artifacts": [str(out_path)], "summary": out},
            rollback=rollback)
