"""Agent 主循环 —— 规划 → 执行 → 审批 → 审计 → 汇报。

数据流见 docs/02-架构设计.md §4。所有终端状态执行完回到待命，
对外暴露最终的 success/error 状态值供表达层展示。
"""
from __future__ import annotations

import json

from core.llm import LLMClient
from core.memory import FactMemory
from core.planner import Planner
from core.skill import SkillResult
from core.state import CatState, StateMachine
from security.approval import ApprovalGate
from security.audit import AuditLog
from security.policy import TrustPolicy
from skills.registry import SkillRegistry


_PERSONA = (
    "你是悠米（Yuumi），主人专属的办公助理，一只银灰色毛发、琥珀色眼睛、"
    "戴着薄荷色项圈和金色铃铛的蜜糖小猫。回答简洁可爱，结论先行。"
)

_MEMORY_REMEMBER = ("记住", "记一下")
_MEMORY_RECALL = ("回忆", "我记过", "记忆里", "查记忆")

_SUMMARIZE_PROMPT = (
    "你是悠米，主人的办公助理。根据下方技能执行结果，用简洁的中文回答主人指令。"
    "要求：结论先行、要点分条；只依据给定材料，绝不编造；"
    "材料不足以回答时如实说明缺什么。"
)

# 触发"基于材料总结"的数据字段
_MATERIAL_KEYS = ("content", "items", "events", "entries")


class AgentResponse(dict):
    """轻量响应载体：type/message/artifacts/approval_id/state。"""

    def __init__(self, type: str, message: str = "", artifacts: list | None = None,
                 approval_id: str | None = None, state: str = "idle"):
        super().__init__(type=type, message=message,
                         artifacts=artifacts or [], approval_id=approval_id,
                         state=state)


class Agent:
    def __init__(
        self,
        llm: LLMClient,
        registry: SkillRegistry,
        policy: TrustPolicy,
        gate: ApprovalGate,
        audit: AuditLog,
        memory: FactMemory,
        sm: StateMachine | None = None,
    ) -> None:
        self._llm = llm
        self._registry = registry
        self._policy = policy
        self._gate = gate
        self._audit = audit
        self._memory = memory
        self._planner = Planner(llm, skill_catalog=self._registry.describe,
                                context=self._env_hint())
        self._sm = sm or StateMachine()
        # approval_id -> (steps, done_results, step_index)
        self._pending: dict[str, tuple[list, list[dict], int]] = {}

    @property
    def state(self) -> CatState:
        return self._sm.state

    def pending_approvals(self):
        return self._gate.pending()

    def memory_keys(self) -> list[str]:
        return self._memory.keys()

    def fact(self, key: str):
        return self._memory.get(key)

    def audit_recent(self, n: int = 20) -> list[dict]:
        return self._audit.recent(n)

    def handle(self, instruction: str) -> AgentResponse:
        if self._sm.state is CatState.WAITING_APPROVAL:
            return AgentResponse(
                "text", "喵，还有一项操作等主人确认呢，先处理它好吗？",
                state="waiting_approval")
        stripped = instruction.strip()
        if stripped.startswith(_MEMORY_REMEMBER):
            return self._remember(stripped)
        if stripped.startswith(_MEMORY_RECALL):
            return self._recall(stripped)
        self._sm.transition(CatState.LISTENING)
        self._sm.transition(CatState.THINKING)
        try:
            plan = self._planner.plan(instruction)
        except Exception as e:  # noqa: BLE001 —— 规划失败要如实上报
            self._sm.transition(CatState.ERROR)
            self._sm.transition(CatState.IDLE)
            return AgentResponse("text", f"规划失败：{e}", state="error")

        if plan.empty:
            self._sm.transition(CatState.WORKING)
            try:
                reply = self._ask(instruction)
                self._sm.transition(CatState.SUCCESS)
                final = "success"
            except Exception as e:  # noqa: BLE001
                reply = f"抱歉主人，我走神了：{e}"
                self._sm.transition(CatState.ERROR)
                final = "error"
            self._sm.transition(CatState.IDLE)
            return AgentResponse("text", reply, state=final)

        return self._run_steps(plan.steps, done=[], start=0,
                               instruction=instruction)

    def resume(self, request_id: str, approve: bool) -> AgentResponse:
        try:
            req = self._gate.decide(request_id, approve)
        except KeyError:
            return AgentResponse("text", f"审批请求不存在：{request_id}",
                                 state="idle")
        self._audit.record(action="approval_decision", approval_id=request_id,
                           skill=req.action, decision=req.status.value)
        if req.status.value != "approved":
            self._pending.pop(request_id, None)
            self._sm.transition(CatState.IDLE)  # WAITING_APPROVAL -> IDLE 合法
            return AgentResponse("text", f"已取消「{req.action}」。", state="idle")
        try:
            steps, done, index = self._pending.pop(request_id)
        except KeyError:
            return AgentResponse("text", "该审批的待办上下文已丢失", state="idle")
        self._sm.transition(CatState.WORKING)
        return self._run_steps(steps, done, index, pre_approved=index,
                               instruction="")

    # ---- 内部 ----

    @staticmethod
    def _env_hint() -> str:
        """给规划器的环境上下文：用户目录/桌面路径/工作目录 + 桌面文件清单。"""
        from pathlib import Path
        home = Path.home()
        desktop = home / "Desktop"
        hint = (f"用户主目录：{home}；桌面通常位于 {desktop} 或 "
                f"{home}/OneDrive/Desktop；悠米工作目录：{Path.cwd()}")
        try:
            names = [p.name for p in sorted(desktop.iterdir())][:30]
            if names:
                hint += "\n桌面当前文件（前30项）：" + "、".join(names)
        except OSError:
            pass
        return hint

    @staticmethod
    def _has_material(results: list[dict]) -> bool:
        return any(r.get("data") and any(
            k in (r["data"] or {}) for k in _MATERIAL_KEYS) for r in results)

    def _summarize(self, instruction: str, results: list[dict]) -> str:
        """汇报层：把技能产出材料交给模型，按主人指令作答。"""
        material = []
        for r in results:
            material.append(f"[{r['skill']}] {r['message']}")
            data = r.get("data") or {}
            if isinstance(data.get("content"), str):
                material.append(f"内容：\n{data['content'][:3500]}")
            for key in ("items", "events", "entries"):
                if isinstance(data.get(key), list):
                    material.append(
                        f"{key}：\n" + json.dumps(data[key], ensure_ascii=False)[:3500])
        user = f"主人指令：{instruction}\n\n技能执行结果：\n" + "\n\n".join(material)
        resp = self._llm.chat([
            {"role": "system", "content": _SUMMARIZE_PROMPT},
            {"role": "user", "content": user},
        ])
        return resp.content.strip() or self._format(results)

    def _remember(self, text: str) -> AgentResponse:
        content = text
        for prefix in _MEMORY_REMEMBER:
            if text.startswith(prefix):
                content = text[len(prefix):].lstrip("：:，, ").strip()
                break
        if not content:
            return AgentResponse("text", "要记住什么呢？喵？", state="idle")
        key = content[:16]
        self._memory.set(key, content)
        self._audit.record(action="memory_set", skill="memory", result=True)
        return AgentResponse("text", f"记住啦！「{content}」已放进我的小本本。",
                             state="success")

    def _recall(self, text: str) -> AgentResponse:
        keyword = ""
        for prefix in _MEMORY_RECALL:
            if text.startswith(prefix):
                keyword = text[len(prefix):].lstrip("：:，, ").strip()
                break
        keys = self._memory.keys()
        if not keys:
            return AgentResponse("text", "我的小本本还是空的呢。", state="success")
        if keyword and keyword not in ("什么", "全部", "所有", "一下"):
            keys = [k for k in keys if keyword in k]
        if not keys:
            return AgentResponse("text", f"没有找到和「{keyword}」相关的记忆。",
                                 state="success")
        lines = [f"{i + 1}. {self._memory.get(k)}" for i, k in enumerate(keys)]
        return AgentResponse("text", "我记过这些：\n" + "\n".join(lines),
                             state="success")

    def _run_steps(self, steps, done: list[dict], start: int,
                   pre_approved: int | None = None,
                   instruction: str = "") -> AgentResponse:
        results: list[dict] = list(done)
        if self._sm.state is not CatState.WORKING:
            self._sm.transition(CatState.WORKING)
        for i in range(start, len(steps)):
            step = steps[i]
            try:
                skill = self._registry.get(step.skill)
            except KeyError:
                return self._finish("error", f"未注册技能：{step.skill}")
            decision = self._policy.decide(skill.trust_level)
            if decision.needs_approval and i != pre_approved:
                self._sm.transition(CatState.WAITING_APPROVAL)
                req = self._gate.submit(
                    step.skill, f"技能 {step.skill}：{step.note or step.params}")
                self._pending[req.request_id] = (steps, results, i)
                return AgentResponse(
                    "approval",
                    f"喵，这一步要动真格啦：{step.skill}（{step.note or step.params}），"
                    f"主人确认后我才执行。",
                    approval_id=req.request_id, state="waiting_approval")
            try:
                result = skill.run(step.params)
            except Exception as e:  # noqa: BLE001
                result = SkillResult.failure(str(e))
            if decision.audit:
                self._audit.record(skill=step.skill, trust_level=skill.trust_level,
                                   action=step.note or "run", result=result.ok)
            results.append({"skill": step.skill, "ok": result.ok,
                            "message": result.message, "data": result.data})
            if not result.ok:
                return self._finish("error",
                                    f"技能 {step.skill} 失败：{result.message}")
        artifacts = [a for r in results if r.get("data")
                     for a in (r["data"].get("artifacts") or [])]
        if self._has_material(results):
            try:
                message = self._summarize(instruction, results)
            except Exception:  # noqa: BLE001 —— 总结失败降级为原始汇报
                message = self._format(results)
        else:
            message = self._format(results)
        return self._finish("success", message, artifacts)

    def _finish(self, state: str, message: str,
                artifacts: list | None = None) -> AgentResponse:
        self._sm.transition(CatState.SUCCESS if state == "success" else CatState.ERROR)
        self._sm.transition(CatState.IDLE)
        return AgentResponse("text", message, artifacts or [], state=state)

    def _ask(self, instruction: str) -> str:
        resp = self._llm.chat([
            {"role": "system", "content": _PERSONA},
            {"role": "user", "content": instruction},
        ])
        return resp.content.strip() or "喵？"

    @staticmethod
    def _format(results: list[dict]) -> str:
        lines = [f"{i + 1}. {r['message']}" for i, r in enumerate(results)]
        return "完成啦！\n" + "\n".join(lines)
