"use strict";

const STATE_TEXT = {
  idle: "喵~ 待命中",
  listening: "在听~ 主人请讲",
  thinking: "思考中…",
  working: "努力干活中…",
  waiting_approval: "等你确认！",
  success: "完成啦！",
  error: "出错啦…",
};

const cat = document.getElementById("cat");
const bubble = document.getElementById("bubble");
const pill = document.getElementById("statePill");
const messages = document.getElementById("messages");
const input = document.getElementById("input");
const sendBtn = document.getElementById("send");

function setState(state) {
  const label = STATE_TEXT[state] || state;
  cat.className = "cat " + state;
  bubble.textContent = label;
  pill.textContent = label;
  pill.dataset.state = state;
}

function addMessage(role, text) {
  const div = document.createElement("div");
  div.className = "msg " + role;
  div.textContent = text;
  messages.appendChild(div);
  messages.scrollTop = messages.scrollHeight;
  return div;
}

function approvalCard(resp) {
  const wrap = document.createElement("div");
  wrap.className = "approval";
  const info = document.createElement("div");
  info.textContent = "需要主人确认的操作（T4）";
  const btns = document.createElement("div");
  btns.className = "approval-btns";
  const ok = document.createElement("button");
  ok.textContent = "批准";
  ok.onclick = () => decide(resp.approval_id, true, wrap);
  const no = document.createElement("button");
  no.textContent = "驳回";
  no.className = "danger";
  no.onclick = () => decide(resp.approval_id, false, wrap);
  btns.append(ok, no);
  wrap.append(info, btns);
  return wrap;
}

async function decide(id, approve, cardEl) {
  setState("working");
  cardEl.querySelectorAll("button").forEach((b) => (b.disabled = true));
  const r = await fetch(`/api/approvals/${id}/decide`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ approve }),
  }).then((x) => x.json());
  addMessage("yuumi", r.message || "");
  afterResponse(r);
}

async function send() {
  const text = input.value.trim();
  if (!text) return;
  input.value = "";
  addMessage("user", text);
  setState("thinking");
  const r = await fetch("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ instruction: text }),
  }).then((x) => x.json());
  const msg = addMessage("yuumi", r.message || "");
  if (r.type === "approval" && r.approval_id) {
    msg.appendChild(approvalCard(r));
  }
  afterResponse(r);
}

async function loadSkills() {
  const skills = await fetch("/api/skills").then((x) => x.json());
  const ul = document.getElementById("skillList");
  ul.innerHTML = "";
  skills.forEach((s) => {
    const li = document.createElement("li");
    li.textContent = s.name + " · " + s.trust_level;
    li.title = s.description;
    ul.appendChild(li);
  });
}

async function loadMemory() {
  const facts = await fetch("/api/memory").then((x) => x.json());
  const ul = document.getElementById("memoryList");
  ul.innerHTML = "";
  if (!facts.length) {
    const li = document.createElement("li");
    li.textContent = "（空的）";
    ul.appendChild(li);
    return;
  }
  facts.forEach((f) => {
    const li = document.createElement("li");
    li.textContent = f.value;
    ul.appendChild(li);
  });
}

async function loadAudit() {
  const entries = await fetch("/api/audit").then((x) => x.json());
  const ul = document.getElementById("auditList");
  ul.innerHTML = "";
  if (!entries.length) {
    const li = document.createElement("li");
    li.textContent = "（暂无动态）";
    ul.appendChild(li);
    return;
  }
  entries.slice(-6).reverse().forEach((e) => {
    const li = document.createElement("li");
    const ts = (e.ts || "").slice(11, 19);
    li.textContent = ts + " · " + (e.skill || e.action || "") +
      " · " + (e.decision || e.result || "");
    ul.appendChild(li);
  });
}

function afterResponse(r) {
  setState(r.state || "idle");
  loadMemory();
  loadAudit();
  if (r.state === "success" || r.state === "error") {
    setTimeout(() => setState("idle"), 3500);
  }
}

sendBtn.addEventListener("click", send);
input.addEventListener("keydown", (e) => {
  if (e.key === "Enter") send();
});

setState("idle");
loadSkills();
loadMemory();
loadAudit();
