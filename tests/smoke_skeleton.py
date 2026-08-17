"""骨架冒烟测试：协议→注册→策略→审计→状态机→审批门→记忆→规划器→Agent 全链路。

运行：uv run python tests/smoke_skeleton.py
"""
from __future__ import annotations

import shutil
import sys
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.agent import Agent                            # noqa: E402
from core.llm import LLMResponse                       # noqa: E402
from core.memory import FactMemory                     # noqa: E402
from core.planner import Planner                       # noqa: E402
from core.skill import Skill, SkillResult              # noqa: E402
from core.state import CatState, StateMachine          # noqa: E402
from security.approval import ApprovalGate             # noqa: E402
from security.audit import AuditLog                    # noqa: E402
from security.policy import TrustPolicy                # noqa: E402
from skills.calendar.add import AddEventSkill          # noqa: E402
from skills.calendar.today import TodayEventsSkill     # noqa: E402
from skills.documents.read import ReadDocumentSkill    # noqa: E402
from skills.documents.write import WriteDocumentSkill  # noqa: E402
from skills.files.copy import CopyFileSkill           # noqa: E402
from skills.files.list import ListFilesSkill           # noqa: E402
from skills.files.organize import OrganizeFilesSkill   # noqa: E402
from skills.registry import SkillRegistry              # noqa: E402
from skills.spreadsheet.analyze import AnalyzeSpreadsheetSkill  # noqa: E402
from skills.spreadsheet.groupby import GroupBySkill    # noqa: E402


class EchoSkill(Skill):
    name = "demo.echo"
    description = "回显输入，用于冒烟测试"
    trust_level = "T3"
    input_schema = {"type": "object", "properties": {"text": {"type": "string"}}}

    def run(self, params: dict) -> SkillResult:
        return SkillResult.success(data=params, message=f"echo: {params.get('text')}")


class ApproveMeSkill(Skill):
    name = "demo.approve"
    description = "T4 演示技能：需主人确认"
    trust_level = "T4"
    input_schema = {}

    def run(self, params: dict) -> SkillResult:
        return SkillResult.success("对外动作已执行")


class ContentSkill(Skill):
    name = "demo.content"
    description = "返回带内容的材料，用于总结提炼测试"
    trust_level = "T1"
    input_schema = {}

    def run(self, params: dict) -> SkillResult:
        return SkillResult.success("已读取材料", {"content": "合同金额100万元，签约方：星火科技"})


class FakeLLM:
    """假 LLM 客户端：json_mode=True 返回规划 JSON，否则返回闲聊内容。"""

    def __init__(self, content: str, chat_content: str = "喵~") -> None:
        self._content = content
        self._chat = chat_content

    def chat(self, messages: list[dict], json_mode: bool = False) -> LLMResponse:
        return LLMResponse(content=self._content if json_mode else self._chat)


OPEN_MEMORIES: list = []


def make_agent(tmp: Path, plan_json: str, chat: str = "喵~") -> Agent:
    reg = SkillRegistry()
    reg.register(EchoSkill())
    reg.register(ApproveMeSkill())
    reg.register(ContentSkill())
    reg.register(ListFilesSkill())
    mem = FactMemory(tmp / "agent-memory.sqlite")
    OPEN_MEMORIES.append(mem)
    return Agent(
        llm=FakeLLM(plan_json, chat_content=chat),
        registry=reg,
        policy=TrustPolicy(ROOT / "config" / "trust_levels.yaml"),
        gate=ApprovalGate(),
        audit=AuditLog(tmp / "agent-audit.jsonl"),
        memory=mem,
        sm=StateMachine(),
    )


def main() -> None:
    tmp = ROOT / "data" / "smoke_tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True, exist_ok=True)

    # 1) 策略引擎
    policy = TrustPolicy(ROOT / "config" / "trust_levels.yaml")
    assert policy.decide("T1").auto and not policy.decide("T1").needs_approval
    assert policy.decide("T4").needs_approval and not policy.decide("T4").auto
    t5 = policy.decide("T5")
    assert not t5.auto and not t5.needs_approval

    # 2) 注册表 + 协议
    reg = SkillRegistry()
    reg.register(EchoSkill())
    assert reg.get("demo.echo").trust_level == "T3"
    assert EchoSkill().run({"text": "喵"}).ok

    # 3) 审计日志
    log = AuditLog(tmp / "audit.jsonl")
    log.record(skill="demo.echo", trust_level="T3", action="echo", result="ok")
    assert "demo.echo" in (tmp / "audit.jsonl").read_text(encoding="utf-8")
    assert len(log.recent(10)) == 1

    # 4) 状态机
    sm = StateMachine()
    try:
        sm.transition(CatState.SUCCESS)  # idle 不能直达 success
        raise AssertionError("非法状态转移未被拦截")
    except ValueError:
        pass
    sm.transition(CatState.LISTENING)
    sm.transition(CatState.THINKING)
    sm.transition(CatState.WAITING_APPROVAL)
    sm.transition(CatState.WORKING)
    sm.transition(CatState.SUCCESS)
    sm.transition(CatState.IDLE)
    assert CatState.WORKING.asset == "nick-cat-working.svg"

    # 5) 审批门
    gate = ApprovalGate()
    req = gate.submit("send_email", "发送周报给部门群", timeout_s=5.0)
    assert gate.decide(req.request_id, approve=True).status.value == "approved"
    req2 = gate.submit("send_email", "超时用例", timeout_s=0.1)
    time.sleep(0.2)
    assert req2.status.value == "expired"
    assert not req2.approve()

    # 6) 事实记忆
    mem = FactMemory(tmp / "memory.sqlite")
    mem.set("周报模板", "docs/templates/weekly.docx")
    mem.set("周报模板", "docs/templates/weekly_v2.docx")
    assert mem.get("周报模板") == "docs/templates/weekly_v2.docx"
    mem.delete("周报模板")
    assert mem.get("周报模板") is None
    mem.close()

    # 7) 规划器
    good = '{"steps":[{"skill":"files.organize","params":{"src":"桌面"},"note":"整理"}]}'
    plan = Planner(FakeLLM(good)).plan("整理桌面文件")
    assert len(plan.steps) == 1 and plan.steps[0].skill == "files.organize"
    assert Planner(FakeLLM('{"steps":[]}')).plan("打个招呼").empty
    for bad in ("not json", '{"steps":[{"params":{}}]}'):
        try:
            Planner(FakeLLM(bad)).plan("x")
            raise AssertionError(f"非法规划输出未被拦截: {bad!r}")
        except ValueError:
            pass

    # 8) files.list 真实技能
    demo = tmp / "files_demo"
    (demo / "sub").mkdir(parents=True, exist_ok=True)
    (demo / "a.txt").write_text("hello", encoding="utf-8")
    result = ListFilesSkill().run({"path": str(demo)})
    assert result.ok and len(result.data["entries"]) == 2
    assert ListFilesSkill().run({"path": str(demo / "nope")}).ok is False

    # 9) Agent 主循环（T3 自动 + 审计）
    plan_t3 = '{"steps":[{"skill":"demo.echo","params":{"text":"hi"},"note":"回显"}]}'
    agent = make_agent(tmp, plan_t3)
    resp = agent.handle("请回显 hi")
    assert resp["type"] == "text" and resp["state"] == "success"
    assert "完成啦" in resp["message"] and "echo: hi" in resp["message"]
    assert "demo.echo" in (tmp / "agent-audit.jsonl").read_text(encoding="utf-8")

    # 10) Agent 审批闭环：驳回
    plan_t4 = '{"steps":[{"skill":"demo.approve","params":{},"note":"对外动作"}]}'
    agent2 = make_agent(tmp, plan_t4)
    resp = agent2.handle("执行对外动作")
    assert resp["type"] == "approval" and resp["approval_id"]
    assert agent2.state is CatState.WAITING_APPROVAL
    r2 = agent2.resume(resp["approval_id"], approve=False)
    assert r2["type"] == "text" and "已取消" in r2["message"]

    # 11) Agent 审批闭环：批准
    agent3 = make_agent(tmp, plan_t4)
    resp = agent3.handle("执行对外动作")
    r3 = agent3.resume(resp["approval_id"], approve=True)
    assert r3["type"] == "text" and r3["state"] == "success"
    assert "对外动作已执行" in r3["message"]
    assert "approval_decision" in (tmp / "agent-audit.jsonl").read_text(encoding="utf-8")

    # 12) Agent 多步骤顺序执行（覆盖 working 状态驻留与多步循环）
    plan_multi = ('{"steps":[{"skill":"demo.echo","params":{"text":"a"},"note":"第一步"},'
                  '{"skill":"demo.echo","params":{"text":"b"},"note":"第二步"}]}')
    resp = make_agent(tmp, plan_multi).handle("两步任务")
    assert resp["type"] == "text" and resp["state"] == "success"
    assert "echo: a" in resp["message"] and "echo: b" in resp["message"]

    # 13) Agent 异常路径：未知技能 / 规划失败 / 空计划
    resp = make_agent(tmp, '{"steps":[{"skill":"nope.skill","params":{},"note":""}]}').handle("x")
    assert resp["type"] == "text" and resp["state"] == "error"
    assert "未注册技能" in resp["message"]
    resp = make_agent(tmp, "not json").handle("x")
    assert resp["type"] == "text" and resp["state"] == "error"
    resp = make_agent(tmp, '{"steps":[]}', chat="喵~ 你好呀").handle("打个招呼")
    assert resp["type"] == "text" and resp["message"] == "喵~ 你好呀"

    # 14) documents 读写 + 覆盖备份 + 回滚
    (tmp / "docs").mkdir()
    doc_path = tmp / "docs" / "note.md"
    r = WriteDocumentSkill().run({"path": str(doc_path),
                                  "content": "悠米周报\n完成 S2"})
    assert r.ok and doc_path.exists()
    assert ReadDocumentSkill().run(
        {"path": str(doc_path)}).data["content"].startswith("悠米周报")
    original = doc_path.read_text(encoding="utf-8")
    r2 = WriteDocumentSkill().run({"path": str(doc_path), "content": "覆盖内容"})
    assert doc_path.read_text(encoding="utf-8") == "覆盖内容"
    assert doc_path.with_suffix(".md.bak").exists()
    r2.rollback()
    assert doc_path.read_text(encoding="utf-8") == original
    # pdf 错误路径：伪装 pdf 应优雅失败而非崩溃
    fake_pdf = tmp / "fake.pdf"
    fake_pdf.write_text("not a pdf", encoding="utf-8")
    assert ReadDocumentSkill().run({"path": str(fake_pdf)}).ok is False

    # 15) spreadsheet 分析 + 分组 + 产物回滚
    csv_path = tmp / "sales.csv"
    csv_path.write_text(
        "region,product,amount\n华东,A,100\n华东,B,200\n华南,A,300\n",
        encoding="utf-8-sig")
    a = AnalyzeSpreadsheetSkill().run({"path": str(csv_path)})
    assert a.ok and a.data["rows"] == 3 and "amount" in a.data["stats"]
    out = tmp / "sales_by_region.csv"
    g = GroupBySkill().run({"path": str(csv_path), "group_by": "region",
                            "value_col": "amount", "agg": "sum",
                            "output": str(out)})
    assert g.ok and out.exists()
    g.rollback()
    assert not out.exists()

    # 16) files.organize 归档 + 回滚
    inbox = tmp / "inbox"
    inbox.mkdir()
    for name in ("a.txt", "b.txt", "c.pdf"):
        (inbox / name).write_text("x", encoding="utf-8")
    o = OrganizeFilesSkill().run({"path": str(inbox)})
    assert o.ok and (inbox / "txt" / "a.txt").exists()
    assert (inbox / "pdf" / "c.pdf").exists()
    o.rollback()
    assert (inbox / "a.txt").exists() and not (inbox / "txt").exists()

    # 16b) files.copy 备份 + 回滚 + 重名时间戳
    src_file = tmp / "src" / "报告.xlsx"
    src_file.parent.mkdir()
    src_file.write_text("data", encoding="utf-8")
    c = CopyFileSkill().run({"src": str(src_file),
                             "dst_dir": str(tmp / "backup")})
    assert c.ok and (tmp / "backup" / "报告.xlsx").exists()
    c.rollback()
    assert not (tmp / "backup" / "报告.xlsx").exists()
    c2 = CopyFileSkill().run({"src": str(src_file),
                              "dst_dir": str(tmp / "backup")})
    c3 = CopyFileSkill().run({"src": str(src_file),
                              "dst_dir": str(tmp / "backup")})
    names = [p.name for p in (tmp / "backup").iterdir()]
    assert len(names) == 2 and names[0] != names[1]  # 重名自动加时间戳
    assert CopyFileSkill().run({"src": str(tmp / "nope.xlsx")}).ok is False

    # 17) calendar 添加日程 + 今日查询 + 回滚
    cal = tmp / "calendar.ics"
    ev = AddEventSkill().run({"path": str(cal), "summary": "周会",
                              "date": date.today().isoformat(), "time": "10:00"})
    assert ev.ok
    t = TodayEventsSkill().run({"path": str(cal)})
    assert t.ok and any(e["summary"] == "周会" for e in t.data["events"])
    ev.rollback()
    assert not cal.exists()

    # 18) 事实记忆接入 Agent（记住/回忆快路径，无需 LLM）
    agent_mem = make_agent(tmp, "not json", chat="")
    r = agent_mem.handle("记住：周报都用A模板")
    assert r["type"] == "text" and r["state"] == "success"
    assert agent_mem.handle("记住：客户王总偏好电话沟通")["state"] == "success"
    r = agent_mem.handle("回忆：周报")
    assert "周报都用A模板" in r["message"]
    r = agent_mem.handle("我记过什么")
    assert "王总" in r["message"] and "周报" in r["message"]
    assert "没有找到" in agent_mem.handle("回忆：不存在的xyz")["message"]
    assert agent_mem.handle("记住")["message"] == "要记住什么呢？喵？"

    # 19) 汇报层总结提炼：材料类结果走 LLM 总结；纯消息类保持原格式
    agent_sum = make_agent(
        tmp, '{"steps":[{"skill":"demo.content","params":{},"note":"读材料"}]}',
        chat="结论：合同金额100万元，签约方星火科技")
    resp = agent_sum.handle("读合同并提取关键信息")
    assert resp["type"] == "text" and resp["state"] == "success"
    assert resp["message"] == "结论：合同金额100万元，签约方星火科技"
    resp2 = make_agent(tmp, '{"steps":[{"skill":"demo.echo","params":{"text":"hi"},"note":""}]}',
                       chat="不该出现").handle("回显")
    assert resp2["message"].startswith("完成啦")  # 无材料 → 不触发总结

    for m in OPEN_MEMORIES:
        m.close()
    shutil.rmtree(tmp, ignore_errors=True)

    print("冒烟测试全部通过 [OK]")
    print("  · 策略引擎 / 注册表 / 审计 / 状态机 / 审批门 / 记忆 / 规划器 [OK]")
    print("  · files.list 技能: 正常 + 异常路径 [OK]")
    print("  · Agent: T3 自动执行+审计 / T4 批准与驳回 / 错误路径 [OK]")
    print("  · documents 读写/备份/回滚 · spreadsheet 分析/分组/回滚 [OK]")
    print("  · files.organize 归档/回滚 · calendar 添加/查询/回滚 [OK]")
    print("  · search.web 为网络技能，冒烟测试不触网（e2e 验证） [SKIP]")


if __name__ == "__main__":
    main()
