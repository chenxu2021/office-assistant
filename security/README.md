# 权限与信任层 · 占位说明

P1 将在此实现（设计见 docs/02-架构设计.md §2.4 / §6）：

- `policy.py`  —— 读取 config/trust_levels.yaml，对工具调用查表判定；
- `approval.py` —— T4 审批门：挂起 → 前端审批卡片 → 确认/驳回/超时取消；
- `audit.py`   —— 审计日志（JSONL 追加写，不可篡改意图）：
  字段 `ts, trace_id, skill, params_hash, trust_level, action,
        before_snapshot, after_snapshot, user_decision, result`。
