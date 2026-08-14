"""API 连通性探针：验证 DEEPSEEK_API_KEY 与网络连通（按需运行，非常规冒烟项）。

运行：uv run python tests/api_probe.py
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request


def main() -> int:
    key = os.environ.get("DEEPSEEK_API_KEY", "")
    if not key:
        print("未设置环境变量 DEEPSEEK_API_KEY")
        return 1
    body = json.dumps({
        "model": "deepseek-chat",
        "messages": [{"role": "user", "content": "Say meow"}],
        "max_tokens": 16,
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.deepseek.com/chat/completions",
        data=body,
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {key}"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.loads(r.read())
        content = data["choices"][0]["message"]["content"]
        # GBK 控制台兼容：不可编码字符替换为 ?（避免 emoji 导致打印崩溃）
        print("模型回复:", content.encode("gbk", errors="replace").decode("gbk"))
        print("tokens:", data["usage"]["total_tokens"])
        return 0
    except Exception as e:  # noqa: BLE001 —— 探针只报告，不掩盖
        print("失败:", type(e).__name__, str(e)[:300])
        return 1


if __name__ == "__main__":
    sys.exit(main())
