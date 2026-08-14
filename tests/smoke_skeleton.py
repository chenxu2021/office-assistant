"""骨架冒烟测试：协议→注册→策略→审计→状态机→审批门→记忆 全链路。

运行：uv run python tests/smoke_skeleton.py
"""
from __future__ import annotations

import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.llm import LLMResponse                       # noqa: E402
from core.memory import FactMemory                      # noqa: E402
from core.planner import Planner                        # noqa: E402
from core.skill import Skill, SkillResult               # noqa: E402
from core.state import CatState, StateMachine         # noqa: E402
from security.approval import ApprovalGate            # noqa: E402
from security.audit import AuditLog                    # noqa: E402
from security.policy import TrustPolicy                # noqa: E402
from skills.registry import SkillRegistry              # noqa: E402


class EchoSkill(Skill):
    name = "demo.echo"
    description = "回显输入，用于冒烟测试"
    trust_level = "T3"
    input_schema = {"type": "object", "properties": {"text": {"type": "string"}}}

    def run(self, params: dict) -> SkillResult:
        return SkillResult.success(data=params, message=f"echo: {params.get('text')}")


class FakeLLM:
    """假 LLM 客户端：返回预设内容，不触网。"""

    def __init__(self, content: str) -> None:
        self._content = content

    def chat(self, messages: list[dict], json_mode: bool = False) -> LLMResponse:
        return LLMResponse(content=self._content)


def main() -> None:
    tmp = ROOT / "data" / "smoke_tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True, exist_ok=True)

    # 1) 策略引擎：T1 自动 / T4 需审批 / T5 永不执行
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

    # 4) 状态机：合法流转 + 非法拦截
    sm = StateMachine()
    assert sm.state is CatState.IDLE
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
    assert sm.state is CatState.IDLE
    assert CatState.WORKING.asset == "nick-cat-working.svg"

    # 5) 审批门：批准 / 超时失效
    gate = ApprovalGate()
    req = gate.submit("send_email", "发送周报给部门群", timeout_s=5.0)
    assert req.status.value == "pending"
    assert gate.decide(req.request_id, approve=True).status.value == "approved"
    req2 = gate.submit("send_email", "超时用例", timeout_s=0.1)
    time.sleep(0.2)
    assert req2.status.value == "expired"
    assert not req2.approve()          # 过期后不可再批准
    assert not gate.pending()          # 无待决请求

    # 6) 事实记忆：写入 / 覆盖 / 删除
    mem = FactMemory(tmp / "memory.sqlite")
    mem.set("周报模板", "docs/templates/weekly.docx")
    mem.set("周报模板", "docs/templates/weekly_v2.docx")
    assert mem.get("周报模板") == "docs/templates/weekly_v2.docx"
    assert "周报模板" in mem.keys()
    mem.delete("周报模板")
    assert mem.get("周报模板") is None
    mem.close()

    # 7) 规划器：合法解析 + 非法输出拦截（假客户端，不触网）
    good = '{"steps":[{"skill":"files.organize","params":{"src":"桌面"},"note":"整理"}]}'
    plan = Planner(FakeLLM(good)).plan("整理桌面文件")
    assert len(plan.steps) == 1 and plan.steps[0].skill == "files.organize"
    # 空步骤是合法输出（执行器不动作），非空但缺字段才是非法
    assert Planner(FakeLLM('{"steps":[]}')).plan("打个招呼").empty
    for bad in ("not json", '{"steps":[{"params":{}}]}'):
        try:
            Planner(FakeLLM(bad)).plan("x")
            raise AssertionError(f"非法规划输出未被拦截: {bad!r}")
        except ValueError:
            pass
    # 未配置密钥的客户端：configured=False 且调用时报错
    from core.llm import OpenAICompatClient
    client = OpenAICompatClient()
    assert client.configured is False
    try:
        client.chat([{"role": "user", "content": "hi"}])
        raise AssertionError("未配置密钥的客户端未被拦截")
    except RuntimeError:
        pass

    shutil.rmtree(tmp, ignore_errors=True)

    print("冒烟测试全部通过 [OK]")
    print("  · 策略引擎: T1 自动 / T4 需审批 / T5 永不执行 [OK]")
    print(f"  · 技能注册表: {reg.names()} [OK]")
    print("  · 审计日志: JSONL 写入/读取 [OK]")
    print("  · 状态机: 合法流转 + 非法拦截 [OK]")
    print("  · 审批门: 批准 / 超时失效 [OK]")
    print("  · 事实记忆: 写入/覆盖/删除 [OK]")
    print("  · 规划器: 合法解析 + 非法输出拦截 [OK]")
    print("  · LLM 客户端: 密钥缺失时明确报错 [OK]")


if __name__ == "__main__":
    main()
