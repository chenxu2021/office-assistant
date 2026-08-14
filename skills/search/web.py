"""检索技能 · 网络搜索（T1）：Bing 结果解析为主，DuckDuckGo 兜底，无需密钥。"""
from __future__ import annotations

import html as html_mod
import json
import re
import urllib.parse
import urllib.request

from core.skill import Skill, SkillResult

_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")


def _strip_tags(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", html_mod.unescape(text)).strip()


def _search_bing(query: str, max_n: int) -> list[dict]:
    url = ("https://www.bing.com/search?"
           + urllib.parse.urlencode({"q": query, "setlang": "zh-CN"}))
    req = urllib.request.Request(url, headers={"User-Agent": _UA})
    with urllib.request.urlopen(req, timeout=25) as r:
        page = r.read().decode("utf-8", errors="replace")
    items: list[dict] = []
    for block in re.findall(r'<li class="b_algo".*?</li>', page, re.S):
        m = re.search(r'<h2[^>]*><a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', block, re.S)
        s = re.search(r'<p[^>]*>(.*?)</p>', block, re.S)
        if not m:
            continue
        items.append({
            "title": _strip_tags(m.group(2)),
            "url": m.group(1),
            "text": _strip_tags(s.group(1)) if s else "",
        })
        if len(items) >= max_n:
            break
    return items


def _search_ddg(query: str, max_n: int) -> list[dict]:
    url = ("https://api.duckduckgo.com/?"
           + urllib.parse.urlencode(
               {"q": query, "format": "json", "no_html": 1, "skip_disambig": 1}))
    with urllib.request.urlopen(url, timeout=25) as r:
        data = json.loads(r.read().decode("utf-8"))
    items: list[dict] = []
    if data.get("AbstractText"):
        items.append({"title": data.get("AbstractSource") or "摘要",
                      "url": data.get("AbstractURL", ""),
                      "text": data["AbstractText"]})
    for t in data.get("RelatedTopics") or []:
        if isinstance(t, dict) and t.get("Text"):
            items.append({"title": t["Text"][:60], "url": t.get("FirstURL", ""),
                          "text": t["Text"]})
        if len(items) >= max_n:
            break
    return items


class WebSearchSkill(Skill):
    name = "search.web"
    description = "联网搜索关键词，返回标题/链接/摘要（Bing 为主，DuckDuckGo 兜底，无需密钥）"
    trust_level = "T1"
    input_schema = {
        "type": "object",
        "properties": {
            "query": {"type": "string"},
            "max_results": {"type": "integer"},
        },
        "required": ["query"],
    }

    def run(self, params: dict) -> SkillResult:
        q = str(params.get("query", "")).strip()
        if not q:
            return SkillResult.failure("搜索词不能为空")
        max_n = int(params.get("max_results") or 5)
        items: list[dict] = []
        errors: list[str] = []
        for fn in (_search_bing, _search_ddg):
            try:
                items = fn(q, max_n)
                if items:
                    break
            except Exception as e:  # noqa: BLE001 —— 逐个后端尝试，记录原因
                errors.append(f"{fn.__name__}: {e}")
        if not items:
            return SkillResult.failure(
                f"「{q}」搜索失败：{'；'.join(errors) or '无结果'}")
        return SkillResult.success(f"「{q}」搜到 {len(items)} 条结果",
                                   {"items": items})
