# Evaluation Center API

> 直连后端基址：`http://localhost:8000/evaluation`
> Dashboard 同源访问：`/api/evaluation`（Vite/nginx 去掉 `/api` 前缀后转发）
>
> OpenAPI：`http://localhost:8000/docs`

所有 Evaluation Center 管理接口都要求 `X-API-Key` 和匹配的 `project_id` 查询参数。数据集、任务、趋势、Dashboard 和导出结果都会按项目隔离。兼容 M6 的静态 `GET /evaluation/dataset` 不返回项目数据，因此保留匿名访问。

创建和导入的数据集归当前项目所有；`seed-standard` 会为当前项目创建独立的标准集副本。迁移时，若旧数据集只被一个项目的任务使用，会自动归属该项目；被多个项目共享或未关联任务的旧数据集保持未归属，需要由管理员迁移或复制后再通过 API 管理。CI 脚本创建的临时数据集会在任务绑定时归属该项目。

```bash
curl -H "X-API-Key: $AGENTTRACE_API_KEY" \
  "http://localhost:8000/evaluation/datasets?project_id=$AGENTTRACE_PROJECT_ID"
```

---

## 1. 端点总览

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/evaluation/dashboard` | 总览计数 + 最近任务 |
| GET | `/evaluation/datasets` | 数据集列表 |
| POST | `/evaluation/datasets` | 创建数据集 |
| POST | `/evaluation/datasets/seed-standard` | 幂等导入标准评测集 |
| GET | `/evaluation/datasets/{dataset_id}` | 数据集 + 用例详情 |
| PATCH | `/evaluation/datasets/{dataset_id}` | 更新数据集 |
| DELETE | `/evaluation/datasets/{dataset_id}` | 删除数据集 |
| GET | `/evaluation/datasets/{dataset_id}/cases` | 用例列表 |
| POST | `/evaluation/datasets/{dataset_id}/cases` | 新增用例 |
| PATCH | `/evaluation/datasets/{dataset_id}/cases/{case_id}` | 更新用例 |
| DELETE | `/evaluation/datasets/{dataset_id}/cases/{case_id}` | 删除用例 |
| POST | `/evaluation/datasets/{dataset_id}/import` | JSON/CSV 导入 |
| GET | `/evaluation/datasets/{dataset_id}/export?format=json\|csv` | 导出 |
| GET | `/evaluation/agents` | 可评测 Agent 目录及可配置参数 |
| POST | `/evaluation/tasks` | 创建评测任务 |
| GET | `/evaluation/tasks` | 任务列表（筛选/分页） |
| GET | `/evaluation/tasks/{task_id}` | 任务详情（含报告） |
| POST | `/evaluation/tasks/{task_id}/start` | 启动 |
| POST | `/evaluation/tasks/{task_id}/pause` | 暂停 |
| POST | `/evaluation/tasks/{task_id}/resume` | 恢复 |
| POST | `/evaluation/tasks/{task_id}/cancel` | 取消 |
| DELETE | `/evaluation/tasks/{task_id}` | 删除任务 |
| GET | `/evaluation/tasks/{task_id}/results` | 逐用例结果 |
| GET | `/evaluation/tasks/{task_id}/results/{result_id}` | 单条结果 |
| GET | `/evaluation/tasks/{task_id}/report` | 评测报告 |
| GET | `/evaluation/tasks/{task_id}/export` | 下载 Markdown 报告 |
| GET | `/evaluation/comparison?task_ids=a&task_ids=b` | 版本对比 |
| GET | `/evaluation/trend` | 历史评分趋势 |
| GET | `/evaluation/dataset` | **兼容 M6** 的旧标准集接口 |

---

## 2. 被测 Agent 配置

`GET /evaluation/agents` 返回每种 Agent 支持的配置字段，前端据此生成任务表单；服务端会根据 `agent_kind` 校验 `agent_config`，未知字段、错误类型和越界数值会在创建任务时被拒绝。

```json
{
  "agent_kind": "planning",
  "agent_config": {"max_replan": 2}
}
```

当前参数范围：ReAct 可覆盖系统提示词（最多 8000 字符）；Planning 可设置 `max_replan`（0–5）；Multi-Agent 可启用完整诊断管线，并设置 Reflection、知识/记忆检索和最大重分析次数（0–3）。检索只使用任务中已选择且可用的工具，重分析次数还受服务端上限约束。配置会保存在任务快照中，Task Detail 可查看实际运行配置。

---

## 3. 数据集

### 3.1 列表

```bash
curl http://localhost:8000/evaluation/datasets
```

```json
[
  {
    "dataset_id": "ds-standard",
    "name": "标准评测集",
    "description": "基于演示数据 tr-demo-001 / tr-demo-002 ...",
    "case_count": 5,
    "created_at": "2026-11-30T12:09:43Z",
    "updated_at": "2026-11-30T12:09:43Z"
  }
]
```

### 3.2 创建

```bash
curl -X POST http://localhost:8000/evaluation/datasets \
  -H "Content-Type: application/json" \
  -d '{"name":"登录链路回归集","description":"覆盖登录成功/失败/边界"}'
```

### 3.3 一键导入标准集

幂等：已存在 `ds-standard` 时更新用例，不生成任何评测结果。

```bash
curl -X POST http://localhost:8000/evaluation/datasets/seed-standard
```

### 3.4 用例 CRUD

```bash
curl -X POST http://localhost:8000/evaluation/datasets/ds-standard/cases \
  -H "Content-Type: application/json" \
  -d '{
    "case_id": "case-trace-001",
    "query": "查询 trace tr-demo-001 的详情",
    "expected_task_type": "trace_analysis",
    "expected_tool_names": ["trace_query"],
    "expected_tool_args": [
      {"tool_name": "trace_query", "required_args": {"trace_id": "tr-demo-001"}}
    ],
    "expected_facts": ["tr-demo-001"],
    "expected_plan_steps": ["trace_query"],
    "dimension_tags": ["task_completion", "tool_calling", "planning"],
    "scenario_type": "normal",
    "enabled": true
  }'
```

可选证据锚点：

- `expected_document_ids` / `expected_sources` → RAG Recall@K / Precision@K
- `expected_memory_keywords` → Memory 召回率/准确率
- `expected_tool_args` → 工具参数正确率
- `expected_facts` → 关键事实覆盖率
- `dimension_tags` → 用例重点维度
- `scenario_type`：`normal` / `abnormal` / `boundary`

### 3.5 导入 / 导出

```bash
# JSON 导入（upsert）
curl -X POST http://localhost:8000/evaluation/datasets/ds-standard/import \
  -H "Content-Type: application/json" \
  -d '{"format":"json","mode":"upsert","content":"[{\"case_id\":\"c1\",\"query\":\"...\"}]"}'

# CSV 导入
curl -X POST http://localhost:8000/evaluation/datasets/ds-standard/import \
  -H "Content-Type: application/json" \
  -d '{"format":"csv","mode":"append","content":"case_id,query,expected_facts\nc1,查询 tr-demo-001,tr-demo-001\n"}'

# 导出
curl "http://localhost:8000/evaluation/datasets/ds-standard/export?format=csv" -o ds-standard.csv
```

导入回执：

```json
{"created":1,"updated":0,"skipped":0,"errors":[],"dataset":{...}}
```

CSV 列表字段用 `|` 分隔，也接受 JSON 数组；`expected_tool_args` 必须是 JSON。

---

## 4. 评测任务

### 3.1 创建

```bash
curl -X POST http://localhost:8000/evaluation/tasks \
  -H "Content-Type: application/json" \
  -d '{
    "name": "planning-real-v2",
    "project_id": "a2ef91de-3934-48c7-bb32-db230a266b80",
    "dataset_id": "ds-standard",
    "agent_kind": "planning",
    "agent_version": "v2",
    "agent_model": "deepseek-chat",
    "tool_names": ["trace_query", "span_query", "cost_analysis"],
    "dimension_weights": {
      "task_completion": 25,
      "tool_calling": 20,
      "planning": 15,
      "rag": 10,
      "memory": 10,
      "performance_cost": 10,
      "reliability": 10
    },
    "pass_threshold": 60,
    "enable_llm_judge": true,
    "judge_model": "deepseek-chat",
    "judge_min_confidence": 0.5,
    "case_timeout_seconds": 180,
    "max_retries": 0
  }'
```

约束：

- `dimension_weights` 合计必须为 100（±0.01）。
- `agent_kind`：`react` / `planning` / `multi_agent`。
- 数据集必须至少有一条 `enabled=true` 的用例。
- `project_id` 必须存在。

可选高级字段：

- `agent_config`：如 `{"max_replan": 2}`
- `metric_weights`：覆盖维度内指标权重
- `metric_config`：覆盖性能/成本归一化阈值，如
  `{"latency_target_ms":5000,"latency_max_ms":30000,"tokens_target":3000,"tokens_max":20000,"cost_target":0.001,"cost_max":0.02}`

### 3.2 启动 / 暂停 / 恢复 / 取消

```bash
curl -X POST http://localhost:8000/evaluation/tasks/<task_id>/start
curl -X POST http://localhost:8000/evaluation/tasks/<task_id>/pause
curl -X POST http://localhost:8000/evaluation/tasks/<task_id>/resume
curl -X POST http://localhost:8000/evaluation/tasks/<task_id>/cancel
```

- `start` 仅允许 `pending` / `failed` / `cancelled`；重启会清空旧结果。
- `pause` 在用例之间生效；`resume` 要求后台 runner 仍存活。
- `cancel` 会取消当前 asyncio 任务，并把 pending/running 结果标记为 skipped。

### 3.3 列表 / 详情

```bash
curl "http://localhost:8000/evaluation/tasks?status=completed&agent_kind=planning&limit=50"
curl http://localhost:8000/evaluation/tasks/<task_id>
```

任务详情包含完整 `report`；列表只返回摘要字段。

### 3.4 结果 / 报告

```bash
curl http://localhost:8000/evaluation/tasks/<task_id>/results
curl http://localhost:8000/evaluation/tasks/<task_id>/report
# 下载 Markdown 报告（含总览、七维得分、逐用例结果与维度指标明细）
curl -OJ http://localhost:8000/evaluation/tasks/<task_id>/export
```

导出接口仅在任务已生成报告时可用；未完成的任务返回 `400 评测尚未完成，报告不可用`。

报告核心字段：

```json
{
  "overall_score": 89.84,
  "pass_threshold": 60,
  "passed": true,
  "pass_rate": 1.0,
  "counts": {"total":5,"completed":5,"passed":5,"failed":0,"timeout":0,"skipped":0},
  "dimensions": {
    "task_completion": {"score":96.0,"weight":25,"applicable":true,"metrics":{...}},
    "rag": {"score":null,"weight":10,"applicable":false,"reason":"用例未定义期望文档/来源"}
  },
  "weakest_dimension": "tool_calling",
  "performance": {"avg_duration_ms":7878.2,"p95_duration_ms":13396,"total_tokens":34778,"total_cost":0.0159},
  "failure_reasons": [],
  "recommendations": {"source":"llm","items":["..."]},
  "renormalized": true,
  "insufficient_evidence": false
}
```

### 3.5 版本对比

```bash
curl "http://localhost:8000/evaluation/comparison?task_ids=<id1>&task_ids=<id2>"
```

返回：

```json
{
  "comparable": true,
  "reasons": [],
  "warnings": [],
  "dataset_id": "ds-standard",
  "dataset_name": "标准评测集",
  "dimensions": ["task_completion", "..."],
  "runs": [
    {
      "task_id": "evt-...",
      "name": "planning-real-v2",
      "agent_kind": "planning",
      "agent_version": "v2",
      "agent_model": "deepseek-chat",
      "overall_score": 89.84,
      "pass_rate": 1.0,
      "dimension_scores": {"task_completion": 96.0, "rag": null},
      "performance": {...},
      "completed_at": "..."
    }
  ],
  "best_run_id": "evt-..."
}
```

不可比条件：

- 数据集不同 → `comparable=false`
- 维度权重不同 → `comparable=false`
- 阈值不同 / 评审模型不同 → `warnings`

### 3.6 历史趋势

```bash
curl "http://localhost:8000/evaluation/trend?dataset_id=ds-standard&agent_kind=planning&limit=20"
```

返回按 `completed_at` 升序的 `TrendPoint[]`，用于前端折线图。

### 3.7 总览

```bash
curl http://localhost:8000/evaluation/dashboard
```

```json
{
  "dataset_count": 1,
  "task_count": 2,
  "completed_count": 2,
  "running_count": 0,
  "total_cases_evaluated": 10,
  "latest_task": {...},
  "recent_tasks": [...]
}
```

---

## 5. 错误约定

| 状态码 | 场景 | 响应 |
|---|---|---|
| 400 | 业务校验失败（权重不为 100、状态不允许、数据集无用例等） | `{"detail":"..."}` |
| 404 | 数据集/用例/任务/结果不存在 | `{"detail":"..."}` |
| 422 | Pydantic 请求体校验失败 | FastAPI 标准错误结构 |

业务异常通过 `main.py` 的 `ValidationError` / `NotFoundError` 处理器统一转换，前端 `ApiError` 会显示 `400/404 ...` 与 detail。

---

## 6. 兼容接口

`GET /evaluation/dataset` 仍返回 M6 内存版 `STANDARD_DATASET` 与旧指标说明，旧脚本/旧页面不受影响；Evaluation Center 使用新的 `/datasets` 系列接口。
