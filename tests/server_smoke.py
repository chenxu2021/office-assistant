"""服务冒烟测试：静态页面 + API 路由（TestClient 进程内，不绑端口不触网）。

运行：uv run python tests/server_smoke.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

import server  # noqa: E402


def main() -> None:
    client = TestClient(server.app)

    # 首页与静态资产
    r = client.get("/")
    assert r.status_code == 200 and "悠米" in r.text
    assert client.get("/static/style.css").status_code == 200
    assert client.get("/assets/nick-cat.svg").status_code == 200

    # 状态 / 技能 / 审批路由
    state = client.get("/api/state").json()
    assert state["name"] == "悠米" and "state" in state
    skills = client.get("/api/skills").json()
    assert any(s["name"] == "files.list" for s in skills)
    assert isinstance(client.get("/api/approvals").json(), list)
    assert isinstance(client.get("/api/memory").json(), list)
    assert isinstance(client.get("/api/audit").json(), list)

    # 空指令拦截
    r = client.post("/api/chat", json={"instruction": "  "}).json()
    assert r["type"] == "error"

    client.close()
    print("服务冒烟测试全部通过 [OK]")
    print(f"  · 首页/静态资产/状态/技能/审批路由正常，已装载技能: "
          f"{[s['name'] for s in skills]}")


if __name__ == "__main__":
    main()
