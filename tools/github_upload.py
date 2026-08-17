"""GitHub 上传器：经 api.github.com 以 Git Data API 完整上传本地仓库。

背景：沙箱直连 github.com 的 git 传输端口不可达，但 api.github.com 可达；
本脚本用 REST API 依次创建仓库 → 上传 blobs → 建 tree → 建 commit → 建 main 分支，
等效于一次 git push（仓库端为单次完整快照提交，本地提交历史保留在本机）。

用法：
  $env:GITHUB_TOKEN = "ghp_xxx"   # classic PAT，勾选 repo 权限
  uv run python tools/github_upload.py --owner <GitHub用户名> --repo <仓库名> \
      [--private] [--file-list data/github-files.txt] [--dry-run]
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.github.com"
ROOT = Path(__file__).resolve().parents[1]


def api(token: str, method: str, path: str,
        payload: dict | None = None) -> dict:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "yuumi-office-assistant",
    }
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(API + path, data=data, method=method,
                                 headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            body = r.read()
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"{method} {path} -> {e.code}: {detail[:300]}") from e
    return json.loads(body) if body else {}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--owner", required=True)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--private", action="store_true")
    ap.add_argument("--message",
                    default="Upload office-assistant project via Yuumi")
    ap.add_argument("--file-list",
                    default="data/github-files.txt")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    token = os.environ.get("GITHUB_TOKEN", "")
    if not token and not args.dry_run:
        print("缺少环境变量 GITHUB_TOKEN")
        return 1

    files = [line.strip().lstrip("\ufeff") for line in
             Path(args.file_list).read_text(encoding="utf-8").splitlines()
             if line.strip()]
    print(f"待上传文件: {len(files)} 个")
    if args.dry_run:
        total = sum((ROOT / f).stat().st_size for f in files)
        for f in files:
            print(f"  {f}  ({(ROOT / f).stat().st_size} bytes)")
        print(f"合计 {total} bytes；dry-run 未调用任何 API")
        return 0

    api(token, "GET", "/user")  # 校验令牌
    owner, repo = args.owner, args.repo
    try:
        meta = api(token, "GET", f"/repos/{owner}/{repo}")
        print(f"仓库已存在: {meta['html_url']}")
    except RuntimeError as e:
        if "404" not in str(e):
            raise
        meta = api(token, "POST", "/user/repos", {
            "name": repo,
            "private": args.private,
            "description": "悠米办公助理（Yuumi Office Assistant）—— 蜜糖小猫数字员工",
        })
        print(f"仓库已创建: {meta['html_url']}")

    blobs: list[dict] = []
    for f in files:
        content = (ROOT / f).read_bytes()
        b64 = base64.b64encode(content).decode()
        blob = api(token, "POST", f"/repos/{owner}/{repo}/git/blobs",
                   {"content": b64, "encoding": "base64"})
        blobs.append({"path": f, "mode": "100644", "type": "blob",
                      "sha": blob["sha"]})
        print(f"  blob {f}")
    tree = api(token, "POST", f"/repos/{owner}/{repo}/git/trees",
               {"tree": blobs})
    commit = api(token, "POST", f"/repos/{owner}/{repo}/git/commits",
                 {"message": args.message, "tree": tree["sha"]})
    try:
        api(token, "POST", f"/repos/{owner}/{repo}/git/refs",
            {"ref": "refs/heads/main", "sha": commit["sha"]})
    except RuntimeError as e:
        if "422" not in str(e) and "already exists" not in str(e):
            raise
        api(token, "PATCH", f"/repos/{owner}/{repo}/git/refs/heads/main",
            {"sha": commit["sha"]})
    print(f"上传完成！main @ {commit['sha'][:7]}")
    print(f"仓库地址: https://github.com/{owner}/{repo}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
