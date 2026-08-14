# 技能层 · 插件规范

每个技能是一个独立包（目录），遵守统一的 Skill 协议（见 docs/02-架构设计.md §5.1）。

## Skill 协议摘要

```python
@dataclass
class SkillResult:
    ok: bool
    data: dict | None          # 结构化结果
    message: str               # 给模型/主人的可读说明
    rollback: Callable | None  # 可回滚技能必须提供

class Skill(Protocol):
    name: str                  # 唯一标识，如 "files.organize"
    description: str           # 供模型做技能路由
    trust_level: str           # T1–T5（config/trust_levels.yaml）
    input_schema: dict         # JSON Schema
    def run(self, params: dict) -> SkillResult: ...
```

## P1 技能清单

| 包 | 职责 | 信任级别 |
|----|------|:---:|
| skills/documents | 读写 docx/md/txt/pdf、起草、润色 | T2 |
| skills/spreadsheet | xlsx/csv 读取、清洗、统计、生成 | T2 |
| skills/search | 联网检索、汇总整理 | T1 |
| skills/calendar | 日历读取、日程创建、提醒 | T2/T4 |
| skills/files | 整理、重命名、归档、查找 | T3 |

## 接入流程（P1 实现）

1. 新建包并实现 `run()`；
2. 在 `skills/registry.py` 注册（P1 实现注册机制）；
3. 声明 `trust_level` 与 `input_schema`；
4. 编写单元测试（tests/ 下同名文件）。
