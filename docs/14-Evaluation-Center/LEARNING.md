# Evaluation Center 学习文档

> 对应实现：`backend/app/evaluation/`、`backend/app/services/evaluation_*`、`frontend/src/pages/evaluation/`
> 建议先读 [README](README.md) 的架构与七维模型，再读本篇理解“为什么这样设计”。

---

## 1. 学习目标

- 理解 Agent 评测系统为什么需要**数据集、任务、逐用例结果、证据**四层结构。
- 掌握七维评分、维度内加权、N/A 判定与权重重归一化。
- 理解规则指标与 LLM-as-a-Judge 的边界，以及评审失败时如何保持分数诚实。
- 理解如何用 LangChain 回调 + 工具包装采集真实执行证据，并写回现有 Trace。
- 理解异步 runner 的生命周期、暂停/取消/重启恢复。
- 理解版本对比为什么要求同数据集、同权重。

---

## 2. 基础概念

| 概念 | 说明 | 类比 |
|---|---|---|
| Dataset | 可复用的测试集 | 测试套件 |
| Case | 一条输入 + 期望 + 证据锚点 | 一个测试用例 |
| Task | 一次评测运行（数据集 + Agent 版本 + 权重 + 评审配置） | 一次 CI 构建 |
| Case Result | 单条用例的真实执行、指标、评审、Trace | 一条测试报告 |
| Evidence | Agent 输出、工具调用、计划、检索命中、token/耗时 | 运行日志 |
| Metric | 可量化的子指标，如工具选择准确率 | 断言/度量 |
| Dimension | 七维能力之一，由多个 metric 组成 | 测试分组 |
| applicable / N/A | 该指标是否有证据可算 | `skip`，不是 `assert 0` |
| Judge | 独立的语义评审模型 | 柔性断言 + 评分 |
| Trace | 一次执行的 Span 级证据 | 可回放的录像 |

---

## 3. 设计动机

### 3.1 为什么评测数据必须持久化？

内存里的 `STANDARD_DATASET` 适合冒烟，但无法：

- 管理多套数据集、增删改用例；
- 保存历史任务与逐用例结果；
- 对比不同版本；
- 回放某次评测的证据。

因此数据集/任务/结果落 PostgreSQL，旧版 M6 接口保留兼容。

### 3.2 为什么 N/A 不能当 0？

假设某数据集没有定义 RAG 期望文档，RAG 维度自然无法计算。如果把它记 0：

- 综合分被无端拉低；
- 用户会误以为“RAG 能力差”，实际是“没测”；
- 优化方向会完全错。

正确做法：

- 指标 `score=null, applicable=false, reason="用例未定义期望文档/来源"`；
- 维度内只对 applicable 指标加权；
- 维度全 N/A 时，综合分按剩余权重重新归一化。

### 3.3 为什么评审模型要独立？

- 被测 Agent 与裁判共用模型/实例会污染成本、超时与上下文；
- 评审模型失败不应影响被测 Agent 的规则指标；
- 独立 client / collector 让评审成本单独统计，报告可区分 Agent 与 Judge。

### 3.4 为什么评测要写真实 Trace？

分数争议时，需要回到 Span 级证据：哪次 LLM 调用、工具参数是什么、耗时多少、是否报错。评测证据写回既有 `traces/spans/token_usages`，直接复用瀑布图与抽屉，不造第二套观测系统。

---

## 4. 底层原理

### 4.1 七维评分

```text
MetricScore: 0-100 或 null（N/A）
DimensionScore = Σ(metric.score × metric.weight) / Σ(metric.weight)   // 仅 applicable
Overall = Σ(dimension.score × dimension.weight) / Σ(dimension.weight) // 仅 applicable 维度
```

两层加权：

- **维度内**：固定/可覆盖的 metric 权重（如工具选择 2、参数 1、执行 1）。
- **维度间**：用户配置的七维权重，合计 100；N/A 维度剔除后重新归一化。

### 4.2 N/A 与重归一化示例

用户权重：`task 25 / tool 20 / planning 15 / rag 10 / memory 10 / perf 10 / reliability 10`。

若 RAG、Memory 都 N/A：

```text
使用权重 = 25 + 20 + 15 + 10 + 10 = 80
Overall = Σ(score_i × weight_i) / 80
```

报告里 `renormalized=true`、`weights_used` 只列出实际参与维度，N/A 维度仍展示原因。

### 4.3 规则指标 vs 语义评分

| 类型 | 例子 | 优点 | 局限 |
|---|---|---|---|
| 规则 | 工具集合、参数键、执行成功、耗时、token | 稳定、可复现、便宜 | 无法判断“答案是否真的解决了问题” |
| LLM Judge | 正确性、完整度、计划合理性、上下文相关性、忠实度 | 语义等价、能解释 | 模型波动、成本、需要容错 |

两者不是替代关系：规则指标保证底线，语义评分补足质量。

### 4.4 执行取证

```text
ChatOpenAI(callbacks=[UsageCollector])
   └─ on_chat_model_start → 记录 start/model/prompt
   └─ on_llm_end         → 记录 output/token/耗时/成本

InstrumentedTool(inner, collector)
   └─ _arun → 记录 tool_name/args/output/error/耗时 → 调用 inner.ainvoke
```

- LangChain 回调负责 LLM 维度。
- 工具包装负责 tool 维度（比依赖回调更可控，能保证每次调用都被记录）。
- 归一化后写 Trace：根 `agent_run` + LLM/Tool 子 Span + TokenUsage。

### 4.5 独立评审与容错

评审输出使用**扁平 schema**：

```python
correctness: float | None
correctness_confidence: float | None
correctness_reason: str
...
```

再由 `_to_verdict` 转成内部 `JudgeScore`。原因：部分模型会把嵌套对象退化成裸数字；扁平字段更稳。

失败路径：

```text
judge 超时/异常 → 重试 1 次 → 仍失败 → judge=None
→ 相关语义指标 N/A（reason=评审失败）
→ 规则指标继续 → 任务完成
```

低置信度（< `judge_min_confidence`）同样按 N/A 处理，避免用不可靠评分污染综合分。

### 4.6 异步 runner 生命周期

```text
POST /start → status=queued → asyncio.create_task(run_task)
run_task:
  1. 加载 task/dataset/cases；status=running
  2. 预创建 pending case results
  3. for case in cases:
       - 检查 paused/cancelled
       - 执行（超时 + 可选重试）
       - 评审
       - 计算指标/维度
       - 写 Trace/Span/TokenUsage
       - 保存 result，更新 progress
  4. 聚合报告 + 生成建议；status=completed
异常 → failed；取消 → cancelled；服务重启 → reconcile 标记 interrupted
```

暂停在用例之间生效；取消会取消当前 asyncio 任务。

### 4.7 版本对比可解释性

只有以下条件一致才 `comparable=true`：

- 同一 `dataset_id`
- 同一 `dimension_weights`

阈值/评审模型不同会产生 warning。否则分数差异可能来自数据集或评分标准，而不是 Agent 版本。

---

## 5. 一次评测的调用链

```mermaid
sequenceDiagram
    participant UI as Evaluation Center
    participant API as FastAPI
    participant S as Task Service
    participant R as Runner
    participant A as Agent
    participant J as Judge
    participant T as TraceWriter
    participant DB as PostgreSQL
    UI->>API: POST /tasks/{id}/start
    API->>S: start()
    S->>DB: status=queued
    S->>R: asyncio.create_task(run_task)
    R->>DB: status=running + pending results
    loop 每条用例
        R->>A: agent.arun(query)
        A-->>R: answer + tool calls (collector)
        R->>J: judge(case, evidence)
        J-->>R: verdict/score/confidence/reason
        R->>T: write Trace/Spans/TokenUsage
        T->>DB: commit
        R->>DB: case result + progress
    end
    R->>DB: report + overall + pass_rate
    UI->>API: GET /tasks/{id}/report
```

---

## 6. 技术选型

| 项 | 选择 | 原因 |
|---|---|---|
| 确定性指标 | Python `metrics.py` | 复用 Repository/Agent，避免 Java 第二运行时 |
| 语义评分 | 独立 ChatOpenAI + 结构化输出 | 与 Agent 解耦、可解释 |
| 异步执行 | 进程内 asyncio | 现有栈无队列；当前规模足够 |
| 证据存储 | 既有 traces/spans/token_usages | 不重复造观测模型 |
| 数据集格式 | PostgreSQL + JSONB | 灵活证据锚点；易扩展 |
| 导入导出 | JSON / CSV | 通用、可版本化 |
| 前端图表 | ECharts | 雷达/柱状/折线统一 |

---

## 7. 源码定位

| 文件 | 职责 |
|---|---|
| `backend/app/models/evaluation_center.py` | 四张评测表 |
| `backend/app/schemas/evaluation_center.py` | 枚举/权重/评分/报告/对比模型 |
| `backend/app/services/evaluation_dataset_service.py` | 数据集、用例、导入导出、标准集 |
| `backend/app/services/evaluation_task_service.py` | 任务生命周期、Dashboard、对比、趋势 |
| `backend/app/evaluation/runner.py` | 异步执行、进度、暂停取消、报告 |
| `backend/app/evaluation/agent_factory.py` | Agent 构建、工具装配、证据归一化 |
| `backend/app/evaluation/instrumentation.py` | LLM 回调、工具包装、成本估算 |
| `backend/app/evaluation/metrics.py` | 七维指标、N/A、聚合 |
| `backend/app/evaluation/judge.py` | 独立评审、扁平 schema、建议 |
| `backend/app/evaluation/report.py` | 报告、失败原因、规则建议 |
| `backend/app/evaluation/trace_writer.py` | 评测 Trace 写入 |
| `backend/app/api/routes/evaluation.py` | REST API |
| `frontend/src/pages/evaluation/` | Evaluation Center 页面 |

---

## 8. 源码解析

### 8.1 维度评分（`metrics.py`）

```python
applicable = {k: m for k, m in metrics.items() if m.score is not None}
if not applicable:
    return DimensionScore(score=None, applicable=False, reason=...)
score = sum(m.score * weights.get(k, m.weight) for k, m in applicable.items()) / sum(
    weights.get(k, m.weight) for k in applicable
)
```

关键：`score is None` 的指标不会进入分母。

### 8.2 N/A 指标（`metrics.py`）

```python
if not expected_plan and not plan_steps:
    metrics["plan_presence"] = _na(
        "plan_presence", "planning", "本次未产出计划，用例也未定义期望计划"
    )
```

### 8.3 评审扁平分数转换（`judge.py`）

```python
def _judge_score(score, confidence, reason):
    if score is None:
        return None
    return JudgeScore(
        score=max(0.0, min(100.0, float(score))),
        confidence=max(0.0, min(1.0, float(confidence or 0.8))),
        reason=reason,
    )
```

### 8.4 异步 runner（`runner.py`）

```python
for case in cases:
    action = await self._wait_for_control(task_id)
    if action != "continue":
        await self._mark_cancelled(task_id, case.case_id)
        return
    result = await self._run_case(task, case, executor)
    await self._update_progress(...)
```

`_wait_for_control` 轮询任务状态，实现暂停/取消。

### 8.5 Trace 写入（`trace_writer.py`）

```python
root = Span(name=f"{agent_kind}_run", span_type="agent", ...)
for i, call in enumerate(llm_calls):
    spans.append(Span(name=call.model_name, span_type="llm", parent_span_id=root_id))
    usages.append(TokenUsage(...))
for i, call in enumerate(tool_calls):
    spans.append(Span(name=call.tool_name, span_type="tool", parent_span_id=root_id))
```

---

## 9. 代码示例

### 9.1 通过 API 跑一次评测

```bash
# 导入标准集（幂等，不生成结果）
curl -X POST http://localhost:8000/evaluation/datasets/seed-standard

# 创建任务
curl -X POST http://localhost:8000/evaluation/tasks -H "Content-Type: application/json" -d '{
  "name": "planning-v2",
  "project_id": "<project_id>",
  "dataset_id": "ds-standard",
  "agent_kind": "planning",
  "agent_version": "v2",
  "agent_model": "deepseek-chat",
  "enable_llm_judge": true
}'

# 启动 + 查询
curl -X POST http://localhost:8000/evaluation/tasks/<task_id>/start
curl http://localhost:8000/evaluation/tasks/<task_id>/report
```

### 9.2 补充 RAG 证据锚点

```json
{
  "case_id": "rag-case-1",
  "query": "登录失败应该如何排查？",
  "expected_document_ids": ["doc-runbook-001"],
  "expected_sources": ["docs/runbook.md"],
  "expected_facts": ["检查 token 过期"]
}
```

只有 Agent 真实调用 `knowledge_search` 并命中文档时，RAG 维度才会参与评分。

---

## 10. 常见问题

**Q：为什么综合分和通过率不一样？**
综合分是七维加权能力分；通过率是真正通过用例的比例。一个任务可能综合分高但少数关键用例失败，反之亦然。

**Q：为什么某些维度是 N/A？**
没有证据。常见原因：用例没定义期望文档/记忆关键词；Agent 没调用对应工具；评审模型失败/低置信度。N/A 不参与综合分。

**Q：评审模型挂了怎么办？**
语义指标 N/A，规则指标继续算；任务不会因评审失败被判 0。报告会记录 judge error。

**Q：评测 Trace 为什么会比用例耗时长？**
不会。修复后 Trace 根 Span 只覆盖 Agent 执行区间，不含评审；评审成本单独统计。若看到旧数据，可能是修复前的历史运行。

**Q：暂停后能立刻停吗？**
暂停在用例之间生效；长 LLM 调用不会立即中断。取消会直接取消 asyncio 任务。

**Q：服务重启后任务怎么办？**
启动钩子把 running/queued/paused 任务标记为 failed（中断），避免永远显示运行中。

**Q：成本是准确值吗？**
按配置的 input/output 价格估算；未知模型沿用同一价格，报告标注为估算值。

---

## 11. 练习

1. 给标准集增加一条“空查询/非法 trace”的边界用例，观察规则指标与 judge 的差异。
2. 关闭 LLM 评审再跑一次，对比综合分与 N/A 指标数量。
3. 把 RAG/Memory 权重设为 0，观察 `renormalized` 与 `weights_used`。
4. 人为让评审模型超时，验证任务仍完成、语义指标 N/A、规则分保留。
5. 用同一数据集跑两个不同 `agent_version`，验证对比页面的 `comparable` 逻辑。

---

## 12. 总结

评测系统的价值不在“打分”，而在**让分数可信、可解释、可回放**：

- 数据集与证据锚点让评测可复现；
- 规则指标与独立评审互补；
- N/A 与权重重归一化防止“没测”被误读为“能力差”；
- 真实 Trace 让每个分数都能回到 Span 级证据；
- 同数据集/同权重让版本对比有解释力。

---

## 13. 相关文档

- [架构与功能说明](README.md)
- [数据库设计](DATABASE.md)
- [API 文档](API.md)
- [测试报告](TEST_REPORT.md)
- 旧版 M6 评测：[docs/09-Evaluation/](../09-Evaluation/README.md)
