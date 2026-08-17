"""悠米 Web 服务 —— FastAPI + 无构建前端（P1 MVP，ADR-8）。

运行：uv run uvicorn server:app --host 127.0.0.1 --port 8000
"""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from core.agent import Agent
from core.llm import OpenAICompatClient
from core.memory import FactMemory
from core.state import StateMachine
from security.approval import ApprovalGate
from security.audit import AuditLog
from security.policy import TrustPolicy
from skills.calendar.add import AddEventSkill
from skills.calendar.today import TodayEventsSkill
from skills.documents.read import ReadDocumentSkill
from skills.documents.write import WriteDocumentSkill
from skills.files.copy import CopyFileSkill
from skills.files.list import ListFilesSkill
from skills.files.organize import OrganizeFilesSkill
from skills.registry import SkillRegistry
from skills.search.web import WebSearchSkill
from skills.spreadsheet.analyze import AnalyzeSpreadsheetSkill
from skills.spreadsheet.groupby import GroupBySkill

ROOT = Path(__file__).resolve().parent

registry = SkillRegistry()
for skill in (
    ListFilesSkill(),
    OrganizeFilesSkill(),
    CopyFileSkill(),
    ReadDocumentSkill(),
    WriteDocumentSkill(),
    AnalyzeSpreadsheetSkill(),
    GroupBySkill(),
    WebSearchSkill(),
    TodayEventsSkill(),
    AddEventSkill(),
):
    registry.register(skill)

agent = Agent(
    llm=OpenAICompatClient(),
    registry=registry,
    policy=TrustPolicy(ROOT / "config" / "trust_levels.yaml"),
    gate=ApprovalGate(),
    audit=AuditLog(ROOT / "logs" / "audit.jsonl"),
    memory=FactMemory(ROOT / "data" / "memory.sqlite"),
    sm=StateMachine(),
)

app = FastAPI(title="悠米办公助理")
app.mount("/assets", StaticFiles(directory=ROOT / "persona" / "assets"), name="assets")
app.mount("/static", StaticFiles(directory=ROOT / "ui" / "static"), name="static")


@app.get("/")
def index():
    return FileResponse(ROOT / "ui" / "static" / "index.html")


@app.get("/api/state")
def get_state():
    return {"state": agent.state.value, "name": "悠米"}


@app.get("/api/skills")
def get_skills():
    return registry.describe()


@app.get("/api/memory")
def get_memory():
    return [{"key": k, "value": agent.fact(k)} for k in agent.memory_keys()]


@app.get("/api/audit")
def get_audit():
    return agent.audit_recent(20)


@app.post("/api/chat")
def chat(body: dict):
    instruction = str((body or {}).get("instruction", "")).strip()
    if not instruction:
        return {"type": "error", "message": "指令不能为空",
                "artifacts": [], "state": agent.state.value}
    resp = agent.handle(instruction)
    return {"type": resp["type"], "message": resp["message"],
            "artifacts": resp["artifacts"],
            "approval_id": resp["approval_id"], "state": resp["state"]}


@app.get("/api/approvals")
def approvals():
    return [{"id": r.request_id, "action": r.action, "summary": r.summary}
            for r in agent.pending_approvals()]


@app.post("/api/approvals/{request_id}/decide")
def decide(request_id: str, body: dict):
    approve = bool((body or {}).get("approve", False))
    resp = agent.resume(request_id, approve)
    return {"type": resp["type"], "message": resp["message"],
            "artifacts": resp["artifacts"], "state": resp["state"]}
