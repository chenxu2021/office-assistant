"""真实文件探针：对用户真实办公文件做只读验证（输出脱敏，不泄露内容）。

运行：uv run python tests/realdata_probe.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from skills.documents.read import ReadDocumentSkill      # noqa: E402
from skills.spreadsheet.analyze import AnalyzeSpreadsheetSkill  # noqa: E402


def mask(text: str, n: int = 80) -> str:
    """脱敏：换行转空格，数字替换为 #。"""
    t = text[:n].replace("\n", " ").replace("\r", " ")
    return "".join("#" if c.isdigit() else c for c in t)


def main() -> None:
    desktop = Path.home() / "Desktop"

    xlsx = desktop / "平安利顺物理服务器2026630版.xlsx"
    r = AnalyzeSpreadsheetSkill().run({"path": str(xlsx)})
    if r.ok:
        d = r.data
        print(f"[xlsx] {xlsx.name}: {d['rows']} 行 x {len(d['columns'])} 列; "
              f"数值列 {len(d['stats'])} 个")
    else:
        print("[xlsx]", r.message)

    pdf = next(desktop.glob("*销户单*.pdf"), None)
    if pdf:
        r2 = ReadDocumentSkill().run({"path": str(pdf), "max_chars": 500})
        if r2.ok:
            print(f"[pdf] {pdf.name}: 全文 {r2.data['size']} 字符, "
                  f"开头: {mask(r2.data['content'])}")
        else:
            print("[pdf]", r2.message)
    else:
        print("[pdf] 未找到销户单 PDF")


if __name__ == "__main__":
    main()
