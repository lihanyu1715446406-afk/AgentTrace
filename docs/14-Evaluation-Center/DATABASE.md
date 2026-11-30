# Evaluation Center 数据库设计

> 迁移：`backend/alembic/versions/536c996f9610_evaluation_center.py`
>
> 设计原则：评测任务/结果持久化；执行证据复用现有 `traces` / `spans` / `token_usages`，不新增第二套观测表。

---

## 1. ER 关系

```mermaid
erDiagram
    projects ||--o{ evaluation_tasks : "project_id"
    evaluation_datasets ||--o{ evaluation_cases : "dataset_id"
    evaluation_datasets ||--o{ evaluation_tasks : "dataset_id"
    evaluation_tasks ||--o{ evaluation_case_results : "task_id"
    traces ||--o{ spans : "trace_id"
    traces ||--o{ token_usages : "trace_id"
    evaluation_case_results }o--|| traces : "trace_id（评测证据，可为空）"
```

- `evaluation_case_results.trace_id` 指向评测执行写入的真实 Trace。
- `evaluation_tasks.project_id` 指向 SDK 项目，保证工具查询与 Trace 写入有项目上下文。

---

## 2. 表结构

### 2.1 `evaluation_datasets`

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | UUID | PK | 内部主键 |
| `dataset_id` | VARCHAR(64) | UNIQUE, INDEX | 对外 ID，如 `ds-standard` |
| `name` | VARCHAR(255) | NOT NULL | 数据集名 |
| `description` | TEXT | NULL | 说明 |
| `created_at` | TIMESTAMPTZ | NOT NULL, default now() | 创建时间 |
| `updated_at` | TIMESTAMPTZ | NOT NULL, default now(), onupdate | 更新时间 |

### 2.2 `evaluation_cases`

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | UUID | PK | 内部主键 |
| `case_id` | VARCHAR(64) | INDEX；`(dataset_id, case_id)` UNIQUE | 用例 ID |
| `dataset_id` | VARCHAR(64) | FK → `evaluation_datasets.dataset_id` ON DELETE CASCADE, INDEX | 所属数据集 |
| `query` | TEXT | NOT NULL | 输入 |
| `expected_output` | TEXT | NULL | 期望输出简述 |
| `golden_answer` | TEXT | NULL | 黄金答案（评审参考） |
| `expected_task_type` | VARCHAR(64) | NULL | 期望意图 |
| `expected_tool_names` | JSONB | default [] | 期望工具 |
| `expected_tool_args` | JSONB | default [] | `[{tool_name, required_args}]` |
| `expected_facts` | JSONB | default [] | 关键事实（子串匹配） |
| `expected_plan_steps` | JSONB | default [] | 期望计划步骤 |
| `expected_document_ids` | JSONB | default [] | RAG Recall@K 锚点 |
| `expected_sources` | JSONB | default [] | RAG Recall@K 锚点 |
| `expected_memory_keywords` | JSONB | default [] | Memory 召回锚点 |
| `dimension_tags` | JSONB | default [] | 重点评测维度 |
| `tags` | JSONB | default [] | 自由标签 |
| `scenario_type` | VARCHAR(32) | NOT NULL default `normal` | `normal` / `abnormal` / `boundary` |
| `metadata` | JSONB | NULL | 扩展信息 |
| `enabled` | BOOLEAN | NOT NULL default true | 是否参与评测 |
| `created_at` / `updated_at` | TIMESTAMPTZ | NOT NULL | 时间戳 |

### 2.3 `evaluation_tasks`

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | UUID | PK | 内部主键 |
| `task_id` | VARCHAR(64) | UNIQUE, INDEX | 对外 ID，如 `evt-...` |
| `project_id` | UUID | FK → `projects.id`, INDEX | 评测项目 |
| `name` | VARCHAR(255) | NOT NULL | 任务名 |
| `dataset_id` | VARCHAR(64) | FK → `evaluation_datasets.dataset_id`, INDEX | 数据集 |
| `agent_kind` | VARCHAR(32) | NOT NULL | `react` / `planning` / `multi_agent` |
| `agent_version` | VARCHAR(64) | NOT NULL default `v1` | 版本标签 |
| `agent_model` | VARCHAR(128) | NOT NULL | 被测模型 |
| `agent_config` | JSONB | default {} | `max_replan` 等 |
| `tool_names` | JSONB | default [] | 允许工具 |
| `dimension_weights` | JSONB | default {} | 七维权重，合计 100 |
| `metric_weights` | JSONB | default {} | 覆盖维度内指标权重（高级） |
| `metric_config` | JSONB | default {} | 性能/成本归一化目标覆盖 |
| `pass_threshold` | FLOAT | NOT NULL default 60 | 及格线 |
| `enable_llm_judge` | BOOLEAN | NOT NULL default true | 是否启用语义评审 |
| `judge_model` | VARCHAR(128) | NOT NULL | 评审模型 |
| `judge_min_confidence` | FLOAT | NOT NULL default 0.5 | 低置信度按 N/A |
| `case_timeout_seconds` | INT | NOT NULL default 120 | 单用例超时 |
| `max_retries` | INT | NOT NULL default 0 | 失败重试次数 |
| `status` | VARCHAR(32) | NOT NULL default `pending`, INDEX | 生命周期状态 |
| `progress` | FLOAT | NOT NULL default 0 | 0-100 |
| `total_cases` | INT | NOT NULL default 0 | 用例总数 |
| `completed_cases` | INT | NOT NULL default 0 | 已处理（含失败/超时） |
| `passed_cases` | INT | NOT NULL default 0 | 通过数 |
| `failed_cases` | INT | NOT NULL default 0 | 质量失败（执行成功但未通过） |
| `error_cases` | INT | NOT NULL default 0 | 执行错误 |
| `timeout_cases` | INT | NOT NULL default 0 | 超时 |
| `overall_score` | FLOAT | NULL | 综合分 |
| `pass_rate` | FLOAT | NULL | 实际通过率 |
| `report` | JSONB | NULL | 完整报告 |
| `error_message` | TEXT | NULL | 失败/证据不足说明 |
| `created_at` | TIMESTAMPTZ | NOT NULL | 创建时间 |
| `started_at` / `completed_at` | TIMESTAMPTZ | NULL | 起止时间 |
| `updated_at` | TIMESTAMPTZ | NOT NULL, onupdate | 更新时间 |

**状态取值**：`pending` / `queued` / `running` / `paused` / `completed` / `failed` / `cancelled`。

### 2.4 `evaluation_case_results`

| 字段 | 类型 | 约束 | 说明 |
|---|---|---|---|
| `id` | UUID | PK | 内部主键 |
| `result_id` | VARCHAR(64) | UNIQUE, INDEX | 对外 ID |
| `task_id` | VARCHAR(64) | FK → `evaluation_tasks.task_id` ON DELETE CASCADE, INDEX | 所属任务 |
| `case_id` | VARCHAR(64) | INDEX；`(task_id, case_id)` UNIQUE | 用例 |
| `trace_id` | VARCHAR(64) | INDEX, NULL | 真实评测 Trace |
| `status` | VARCHAR(32) | NOT NULL default `pending` | `pending` / `running` / `completed` / `failed` / `timeout` / `skipped` |
| `input_snapshot` | JSONB | default {} | 执行时的用例快照 |
| `actual_output` | TEXT | NOT NULL default '' | Agent 输出 |
| `actual_task_type` | VARCHAR(64) | NULL | 实际意图 |
| `tool_calls` | JSONB | default [] | 真实工具调用（名称/参数/输出/错误/耗时） |
| `plan` | JSONB | default [] | 计划步骤 |
| `executed_steps` | JSONB | default [] | 已执行步骤 |
| `replan_count` | INT | NOT NULL default 0 | 重规划次数 |
| `knowledge_hits` | JSONB | default [] | RAG 检索结果 |
| `memory_hits` | JSONB | default [] | 记忆检索结果 |
| `dimensions` | JSONB | default {} | 用例级五维 DimensionScore |
| `metrics` | JSONB | default {} | 全部 MetricScore（含 N/A 原因） |
| `overall_score` | FLOAT | NULL | 用例综合分 |
| `passed` | BOOLEAN | NULL | 规则 + 评审通过判定 |
| `failure_reasons` | JSONB | default [] | 失败原因 |
| `judge` | JSONB | NULL | `{verdict, error}` |
| `usage` | JSONB | default {} | Agent/评审 token/cost + 逐次尝试 |
| `duration_ms` | INT | NULL | 用例总耗时（含重试） |
| `retry_count` | INT | NOT NULL default 0 | 重试次数 |
| `error_message` | TEXT | NULL | 执行错误 |
| `started_at` / `completed_at` | TIMESTAMPTZ | NULL | 起止时间 |
| `created_at` | TIMESTAMPTZ | NOT NULL | 创建时间 |

**`usage` 形状示例**

```json
{
  "agent": {
    "model_name": "deepseek-chat",
    "prompt_tokens": 1500,
    "completion_tokens": 300,
    "total_tokens": 1800,
    "cost": 0.0007,
    "llm_calls": 4,
    "tool_calls": 2
  },
  "judge": {
    "model_name": "deepseek-chat",
    "prompt_tokens": 2200,
    "completion_tokens": 200,
    "total_tokens": 2400,
    "cost": 0.0008,
    "llm_calls": 1,
    "tool_calls": 0
  },
  "total_tokens": 4200,
  "total_cost": 0.0015,
  "attempts": [
    {"attempt": 1, "status": "success", "duration_ms": 8200, "usage": {...}}
  ]
}
```

---

## 3. JSONB 契约

### `dimensions`（用例级）

```json
{
  "task_completion": {
    "key": "task_completion",
    "label": "任务完成能力",
    "score": 95.0,
    "weight": 25,
    "applicable": true,
    "passed": true,
    "reason": null,
    "metrics": {
      "answer_correctness": {
        "key": "answer_correctness",
        "label": "答案正确性",
        "dimension": "task_completion",
        "score": 92.0,
        "applicable": true,
        "weight": 2.0,
        "reason": null,
        "evidence": {"reason": "...", "confidence": 0.9}
      }
    }
  }
}
```

### `judge`

```json
{
  "verdict": {
    "correctness": {"score": 92, "confidence": 0.9, "reason": "...", "evidence": ""},
    "completeness": {"score": 85, "confidence": 0.9, "reason": "...", "evidence": ""},
    "plan_reasonableness": null,
    "context_relevance": null,
    "answer_faithfulness": null,
    "overall_pass": true,
    "failure_reasons": [],
    "suggestions": ["..."],
    "not_applicable_reasons": {"context_relevance": "没有检索结果"}
  },
  "error": null
}
```

### `report`（任务级）

包含 `dimensions`（七维）、`performance`、`failure_reasons`、`recommendations`、`counts`、`weights_used`、`renormalized`、`insufficient_evidence` 等，详见 [README](README.md) 与 `schemas/evaluation_center.py`。

---

## 4. 索引与约束

- `evaluation_datasets.dataset_id` UNIQUE
- `evaluation_cases.case_id` INDEX；`(dataset_id, case_id)` UNIQUE
- `evaluation_cases.dataset_id` INDEX
- `evaluation_tasks.task_id` UNIQUE；`project_id` / `dataset_id` / `status` INDEX
- `evaluation_case_results.result_id` UNIQUE；`task_id` / `case_id` / `trace_id` INDEX；`(task_id, case_id)` UNIQUE
- 删除数据集：用例由 FK `ON DELETE CASCADE` 清理；已完成的评测结果保留（快照独立）
- 删除任务：逐用例结果由 FK `ON DELETE CASCADE` 清理；Trace 证据保留

---

## 5. 评测 Trace 复用既有表

评测执行写入：

- `traces`：`trace_id = eval-...`，`name = eval:<agent_kind>:<case_id>`，metadata 带 task/case/version/score
- `spans`：根 `agent_run` + 每次 LLM/工具调用
- `token_usages`：每条 LLM Span 的 token 与估算成本

因此不需要 `evaluation_spans` 之类的重复表；现有 Trace 页面、瀑布图、Token 聚合全部直接可用。
