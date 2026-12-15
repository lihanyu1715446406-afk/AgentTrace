# 14 · Evaluation Center：Agent 自动化评测系统

> 功能定位：在既有 AgentTrace 采集、诊断、RAG、Memory 能力之上，新增一套**可管理数据集、异步批量执行、七维评分、可版本对比**的 Agent 自动化评测系统。
>
> 核心原则：**所有展示数据来自真实执行结果**；缺失证据标记 N/A，绝不当作 0 分。

---

## 1. 复用分析（开发前代码审计结论）

| 已有能力 | 位置 | 本次复用方式 |
|---|---|---|
| Trace / Span / TokenUsage / Project 数据模型 | `backend/app/models/trace.py`、`token_usage.py` | 评测执行直接写入既有采集表，报告里的 Trace ID 可跳现有 Trace 详情 |
| Trace / Span / Token 聚合 Repository | `backend/app/repositories/` | 复用只读查询与成本聚合；不重复实现 Token/Cost |
| 三个可执行 Agent | `backend/app/agents/`（ReAct / Planning / Multi-Agent） | 评测运行时按 `agent_kind` 构建，不复制业务逻辑 |
| LLM 工厂 / 工具注册中心 | `backend/app/core/llm.py`、`tools/base.py` | 扩展独立评审模型工厂；工具加取证包装 |
| 旧版 Evaluator / LLM judge / 标准集 | `backend/app/evaluation/` | 保留 M6 接口与测试；新增 Evaluation Center 模块，避免破坏历史验收 |
| RAG / Memory | `backend/app/rag/`、`memory/` | 评测任务可按需装配 `knowledge_search` / `memory_search` 工具 |
| 异步 SQLAlchemy / Alembic / pytest | `backend/app/core/database.py`、`backend/alembic/` | 新表通过迁移接入；测试使用隔离 PostgreSQL |
| AntD / ECharts / PageState / StatusTag | `frontend/src/` | 延续既有 UI 语言；新增雷达图、分组柱状图、趋势折线图 |

**明确不复用/不重复造轮子**

- 不新增第二套 Trace/Token/Cost 存储：评测取证写回 `traces` / `spans` / `token_usages`。
- 不引入 Celery/Redis：现有栈没有任务队列，采用进程内 `asyncio` 后台任务；重启时由启动钩子把未完成任务标记为中断。
- 不把旧版 `STANDARD_DATASET` 改掉：旧接口与旧测试继续可用；Evaluation Center 使用新的可持久化标准集 `STANDARD_EVAL_CASES`。
- **Rule-based Evaluator 使用 Python 而非 Java**：任务书内部存在「Java 实现」与「优先沿用现有技术栈」的冲突，本项目是 Python/FastAPI，Java 会引入第二套运行时且无法直接复用 Repository/Trace 数据，因此按后者执行。

---

## 2. 总体架构

```mermaid
flowchart LR
    UI["Evaluation Center<br/>React + AntD + ECharts"] -->|REST /api/evaluation| API["FastAPI Routes"]
    API --> DS["Dataset Service<br/>数据集 / 用例 / 导入导出"]
    API --> TS["Task Service<br/>创建 / 启动 / 暂停 / 取消 / 对比"]
    TS --> Runner["EvaluationRunner<br/>进程内 asyncio 后台任务"]
    Runner --> Exec["LLMCaseExecutor<br/>真实 Agent + 独立 Judge"]
    Exec --> Agents["ReAct / Planning / Multi-Agent"]
    Agents --> Tools["只读取证工具<br/>trace_query / span_query / cost_analysis<br/>knowledge_search / memory_search"]
    Exec --> Judge["LLM-as-a-Judge<br/>独立模型 + 独立成本"]
    Exec --> TraceWriter["TraceWriter"]
    TraceWriter --> PG[("PostgreSQL<br/>evaluation_* + traces/spans/token_usages")]
    DS --> PG
    TS --> PG
    Judge --> PG
```

### 分层

```
backend/app/
├── models/evaluation_center.py        # 4 张评测表
├── schemas/evaluation_center.py       # API / 领域模型、七维枚举、权重默认值
├── repositories/
│   ├── evaluation_dataset_repository.py
│   └── evaluation_task_repository.py
├── services/
│   ├── evaluation_dataset_service.py  # CRUD / CSV / JSON / 标准集
│   └── evaluation_task_service.py     # 任务生命周期 / Dashboard / 对比 / 趋势
├── evaluation/
│   ├── runner.py                      # 异步执行 + 进度 + 暂停取消 + 报告
│   ├── agent_factory.py               # 真实 Agent 装配 + 证据归一化
│   ├── instrumentation.py             # LLM 回调 + 工具包装 + token/cost
│   ├── trace_writer.py                # 评测证据写入既有 Trace 表
│   ├── metrics.py                     # 规则指标、适用性、维度聚合
│   ├── judge.py                       # 独立评审模型（扁平 schema + 容错）
│   ├── report.py                      # 报告汇总 / 失败原因 / 建议
│   ├── standard_cases.py              # 标准评测集（65 条，分层覆盖正常/异常/边界/RAG/Memory/对抗）
│   ├── ci_filters.py                  # CI 用例筛选：smoke 子集 / 失败用例回放
│   └── dataset.py / evaluator.py      # M6 旧版保留
└── api/routes/evaluation.py           # Evaluation Center REST API
```

前端：

```
frontend/src/pages/evaluation/
├── EvaluationLayout.tsx               # 总览 / 评测任务 / 数据集 / 版本对比
├── Dashboard.tsx                      # KPI + 雷达 + 近期任务
├── TaskList.tsx                       # 任务管理 + 创建
├── TaskDetail.tsx                     # 报告 + 维度 + 用例 + Trace
├── DatasetList.tsx / DatasetDetail.tsx
├── Compare.tsx                        # 分组柱状图 + 历史趋势
├── components/                        # 雷达、维度进度、创建任务、用例编辑、用例抽屉
└── charts.ts                          # 图表色板与分数色
```

CI / 门禁：

```
.github/workflows/ci.yml          # push/PR：ruff + mypy + pytest（PostgreSQL service）
.github/workflows/evaluation.yml  # 夜间/手动：真实 LLM 评测 smoke 子集 + 报告 artifact
scripts/eval_ci.py                # --tags / --limit / --rerun-failed / 阈值退出码
```

---

## 3. 七维能力模型

| 维度 | 子指标（括号为维度内权重） | 证据来源 |
|---|---|---|
| Task Completion 任务完成能力 | 执行成功(1)、任务类型准确率(1)、关键事实覆盖率(1)、答案正确性(2, judge)、答案完整度(1, judge) | Agent 输出 + 用例期望 + 评审模型 |
| Tool Calling 工具调用 | 工具选择准确率(2)、精确率(1)、召回率(1)、参数正确率(1)、工具执行成功率(1) | 工具包装记录的真实调用 |
| Planning 规划推理 | 计划产出(1)、计划遵循率(2)、计划覆盖期望步骤(1)、计划合理性(2, judge)、重规划成功率(1) | PlanningAgent 计划/步骤/重规划；Multi-Agent 角色调度 |
| RAG | Recall@K(2)、Precision@K(1)、上下文相关性(1, judge)、答案忠实度(2, judge) | `knowledge_search` 检索结果 + 期望文档/来源 |
| Memory | 记忆召回率(2)、记忆准确率(1)、记忆更新正确率(1) | `memory_search` 命中 + 期望记忆关键词 |
| Performance & Cost | 平均耗时(1)、P95 耗时(1)、Token 消耗(1)、单次成本(1) | 真实耗时 + 回调采集的 token/cost |
| Reliability | 错误率(2)、超时率(2)、重试成功率(1)、异常恢复率(1) | 任务状态 + 逐次尝试记录 |

默认维度权重（合计 100）：

```text
task_completion 25 · tool_calling 20 · planning 15 · rag 10
memory 10 · performance_cost 10 · reliability 10
```

### 3.1 不适用维度（N/A）规则

- 每个指标都有 `applicable` 与 `reason`；没有证据时 `score=null`，**绝不写 0**。
- 维度内只对 applicable 指标加权平均；若维度内全部 N/A，则该维度 `applicable=false`。
- 综合分只使用 applicable 维度，并按剩余权重重新归一化：

```text
Overall = Σ(DimensionScore_i × Weight_i) / Σ(Weight_i)   // i ∈ applicable
```

- 不适用维度仍在报告中展示，附带原因（例如「用例未定义期望文档/来源」「本次未发生重规划」）。
- 雷达图只绘制有证据的维度，N/A 维度在右侧列表和注释中明确列出，避免把缺失画成 0。

### 3.2 综合分 vs 实际通过率

- **综合分**：七维加权分（0-100），衡量能力画像。
- **实际通过率**：通过用例数 / 用例总数，衡量任务是否真正完成。
- 两者分开展示；低于 `pass_threshold` 时任务标记「未达标」。

单条用例的 `passed` 不再要求「所有维度 / 所有事实全 AND」，而是：

```text
passed = 执行成功 AND 意图正确 AND 答案非空 AND 评审未明确判失败
         AND 综合分 >= pass_threshold
```

未达标的维度会写入 `failure_reasons`（如「维度未达标：工具调用 45.0 < 60」），
报告同时给出 `dimension_pass_rates` 与 `scenario_breakdown`，可以区分
「哪一维弱」和「哪类场景弱」。硬门槛只保留执行、意图、答案与评审否决，
单个事实缺失或工具多调只扣分，不会让整条用例直接 fail。

### 3.3 分层评测集与事实匹配

- 标准集 65 条：normal 43 / abnormal 12 / boundary 10；`smoke` 11 条供 CI 快速回归，
  `easy/medium/hard` 标注难度。
- `expected_facts` 支持 `|` 分隔同义写法（如 `"超时|timeout"`），先做 NFKC + 小写 +
  去标点归一，再对 ASCII 标识符做边界匹配（`tr-demo-001` 不会命中 `tr-demo-0010`）。
- 启用 LLM 评审时，评审模型会给出 `fact_coverage` 与 `missing_facts`，用语义覆盖
  替代子串匹配，避免「意思对了但没出现原词」被误判。
- 工具维度同时记录 `tool_selection`（F1）、`tool_precision`（多调即扣分）和
  `tool_recall`（漏调即扣分）；闲聊类用例若实际调用了工具，精确率直接记 0。

### 3.4 业务数据隔离与 Agent 提示

- **评测 Trace 隔离**：Runner 写入的 Trace 标记 `metadata.source = "evaluation"`；
  业务 Trace 列表、项目级成本聚合与 Overview 默认排除评测 Trace。这样
  「项目共有几条 Trace / 平均成本」类用例不会被评测自身写入的数据污染；
  评测结果里的 Trace ID 仍可在同项目 Trace 详情页查看。
- **ReAct 工具提示**：`DiagnoseAgent` 内置系统提示，明确 `span_query` 用于失败/错误
  分析、`trace_query` 用于概览、只调必要工具；根因类问题可结合知识库/历史记忆，
  证据不足时使用「可能 / 需进一步确认」表述。
- **跨语言记忆召回**：关键词记忆检索前做中英同义词扩展（payment↔支付、
  timeout↔超时等），弥补无 embedding 时英文查询无法命中中文记忆的问题；
  语义模式不使用扩展，避免稀释向量。

---

## 4. 执行生命周期

```mermaid
stateDiagram-v2
    [*] --> pending
    pending --> queued: start
    queued --> running: runner 取到任务
    running --> paused: pause（用例之间生效）
    paused --> running: resume
    running --> completed: 全部用例 + 报告
    running --> failed: 执行异常
    queued --> cancelled: cancel
    running --> cancelled: cancel（取消 asyncio.Task）
    paused --> cancelled: cancel
    completed --> [*]
    failed --> [*]
    cancelled --> [*]
```

- 用例**顺序执行**：便于进度、限流与成本控制。
- 每个用例有独立超时；失败可按 `max_retries` 重试，逐次尝试记录在 `usage.attempts`。
- 暂停在用例之间生效；取消会直接取消当前 `asyncio.Task`，并把 pending/running 结果标记为 skipped。
- 服务重启时，`reconcile_interrupted_tasks` 把 running/queued/paused 任务标记为 failed（避免永远显示运行中）。
- 进度 = 已处理用例 / 总用例；任务与逐用例结果都由 runner 持久化，前端轮询读取。

---

## 5. 真实证据链

每条用例执行时：

1. `UsageCollector` 作为 LangChain 回调挂在被测 LLM 上，采集每次 LLM 调用的 prompt/output/token/耗时。
2. `InstrumentedTool` 包装只读工具，记录真实工具名、参数、输出、错误、耗时。
3. `normalize_evidence` 把 ReAct / Planning / Multi-Agent 的不同返回结构归一化。
4. `write_evaluation_trace` 写入一条真实 Trace：
   - 根 Span：`agent_run`
   - 子 Span：每次 LLM 调用（`span_type=llm`，附 TokenUsage）与每次工具调用（`span_type=tool`）
   - Trace metadata 带 `task_id` / `case_id` / `agent_kind` / `agent_version` / `overall_score`
5. 报告里的 Trace ID 直接跳转现有 `/traces/{trace_id}`，复用瀑布图与 Span 抽屉。

> 评测 Trace 与 SDK 采集 Trace 共用同一套存储与展示；不维护第二套观测数据模型。
>
> 评审模型使用独立 collector，**不写入被测 Agent 的 Trace**；因此 Trace 的 Token 只含 Agent，报告中的成本会分列 Agent 与评审，避免把评审开销算进被测 Agent。

Trace 根 Span 的起止时间严格覆盖 Agent 执行区间（不含评审/建议的墙钟时间），与用例 `duration_ms` 对齐。

---

## 6. LLM-as-a-Judge

- **解耦**：`get_judge_llm()` 独立模型配置（`EVALUATION_JUDGE_MODEL`，可独立 Key/Base URL），独立回调收集评审成本。
- **扁平结构化输出**：评审模型返回 `correctness` / `correctness_confidence` / `correctness_reason` 等扁平字段，再由代码转成内部 `JudgeScore`。这样即使模型把嵌套对象退化成裸数字，也不会整条 verdict 校验失败。
- **必须给理由与置信度**：每个语义评分包含 score(0-100)、confidence(0-1)、reason；低于 `judge_min_confidence` 的评分按 N/A 处理。
- **无证据返回 null**：评审提示明确要求「没有证据的维度返回 null 并说明原因」，禁止 0 分代替。
- **失败容错**：评审超时/异常重试一次；仍失败则 `judge=None`、相关指标 N/A、规则指标继续计算，不影响任务完成。
- **报告建议**：评审模型根据七维得分、最薄弱维度、失败原因生成 3~5 条可执行建议；失败时回退到规则建议，并明确标注 `source=rule`。

---

## 7. 评分与报告

报告包含：

- 综合分、及格阈值、是否达标、实际通过率
- 七维得分 + 每维子指标 + N/A 原因
- 用例统计：总数 / 已完成 / 通过 / 未通过 / 超时 / 跳过
- 平均耗时、P95、Agent/评审 Token、总成本、单用例成本
- 高频失败原因
- 最薄弱维度
- 最薄弱维度的低分用例 + 一键 Trace 跳转
- AI 优化建议（或规则建议）
- 逐用例详情：实际输出、工具调用、计划、重试、评审理由、Trace 证据

---

## 8. 前端页面

| 路由 | 页面 | 内容 |
|---|---|---|
| `/evaluation` | 总览 | KPI、最近一次能力雷达、最近评测、近期综合分、最新维度得分 |
| `/evaluation/tasks` | 评测任务 | 筛选、创建、启动/暂停/恢复/取消、进度、报告入口 |
| `/evaluation/tasks/:taskId` | 评测报告 | 七维雷达 + 进度条、统计、性能、失败原因、AI 建议、最薄弱维度低分用例 + Trace 跳转、逐用例结果 |
| `/evaluation/datasets` | 数据集 | 数据集 CRUD、导入标准集、JSON/CSV 导出 |
| `/evaluation/datasets/:datasetId` | 用例编辑 | 用例 CRUD、场景/维度/工具/事实/计划/RAG/Memory 证据锚点、导入 |
| `/evaluation/compare` | 版本对比 | 多任务分组柱状图、对比表、历史评分趋势 |

视觉延续现有 AgentTrace：AntD + 品牌蓝 + 状态色；雷达/柱状/折线均使用 ECharts，图表动画结束后再截图验证。

---

## 9. 快速开始

```bash
# 1. 迁移（新增 4 张 evaluation_* 表）
uv run python -m alembic -c backend/alembic.ini upgrade head

# 2. 启动后端 / 前端（已有流程）
uv run python -m uvicorn backend.app.main:app --reload
cd frontend && npm run dev
```

打开 `http://localhost:5173/evaluation`：

1. 右上角连接项目（`demo-project` + `agt_demo_key`）。
2. 「数据集」→「导入标准评测集」。
3. 「评测任务」→「新建评测」→ 选择数据集/Agent/版本/模型/权重 → 「创建并启动」。
4. 任务完成后查看报告；在「版本对比」选择两条已完成任务对比。

也可以用 API：

```bash
curl -X POST http://localhost:8000/evaluation/datasets/seed-standard
curl -X POST http://localhost:8000/evaluation/tasks -H "Content-Type: application/json" -d '{...}'
curl -X POST http://localhost:8000/evaluation/tasks/<task_id>/start
curl http://localhost:8000/evaluation/tasks/<task_id>/report
```

---

## 10. 真实运行示例

标准评测集已扩展到 **65 条**（normal 43 / abnormal 12 / boundary 10），其中
RAG/Memory 15 条、`smoke` 11 条。历史运行基于扩展前的 5/8 条版本，保留作为回归基准。

| 运行 | Agent | 用例数 | 综合分 | 通过率 | 结果 |
|---|---|---|---|---|---|
| planning-real-v1 | Planning | 5 | 90.71 | 100% | RAG/Memory 无证据 N/A；2 条评审 schema 失败并正确降级 |
| planning-real-v2 | Planning | 5 | 89.84 | 100% | 扁平评审 schema 修复后全部拿到语义评分 |
| react-rag-memory-v1 | ReAct | 8 | **92.31** | 100% | RAG 77.81、Memory 83.33；Planning 正确 N/A 并重归一化 |
| planning-smoke-v3 | Planning | 2 | 92.46 | 100% | 新增 `tool_precision` 后暴露「多余工具调用」扣分；综合分仍达标 |
| react-full-v1 | ReAct | 65 | 88.33 | 84.62% | 首轮完整评测：暴露评测 Trace 自污染、工具选择、跨语言记忆 3 类问题 |
| react-full-v2 | ReAct | 65 | 93.62 | 98.46% | 隔离评测 Trace + ReAct 提示 + 同义词扩展后仅剩 1 条 |
| react-full-v3 | ReAct | 65 | **93.82** | **100%** | 修正最后一条缺 trace_id 的用例后 65/65 全通过 |

CI 冒烟门禁（`scripts/eval_ci.py --tags smoke --min-pass-rate 0.6`）会输出
`artifacts/evaluation/eval-report.json` 与 `eval-report.md`；失败用例可通过
`--rerun-failed artifacts/evaluation/eval-report.json` 单独回放。

- RAG 用例真实调用 `knowledge_search`，命中 kb-timeout / kb-cost；Memory 用例真实调用 `memory_search`，命中 demo-project 的历史支付超时记忆。
- 当前 SiliconFlow Key 失效时，知识检索自动回落到 PostgreSQL 真实文档的关键词检索（`retrieval_mode=keyword_fallback`）；Memory 评测使用关键词召回。仍基于真实数据，不伪造上下文。
- 版本对比要求同数据集、同维度权重；Planning v1/v2 满足，页面可正常对比。所有分数、Token、成本、Trace 均来自真实 DeepSeek 调用。

---

## 11. 限制与后续

- **进程内 runner**：单进程、顺序执行；适合当前项目规模。生产可替换为 Celery/Redis/RQ，接口保持不变。
- **暂停粒度**：用例之间生效；长 LLM 调用不会立即中断。取消会直接取消 asyncio 任务。
- **评测 API 鉴权与项目隔离**：数据集和任务 API 使用 `X-API-Key` + `project_id`；数据集按项目隔离，任务与趋势、Dashboard 查询也限制在当前项目。旧共享数据集如果关联多个项目，不会自动归属，需要复制到项目数据集。
- **RAG/Memory 依赖真实数据**：标准集已有 15 条 RAG/Memory 用例；知识库需真实文档，记忆需 `scripts/seed_eval_memory.py`。embedding 不可用时知识检索回落关键词检索，Memory 评测使用关键词召回；恢复 embedding 服务后可切回语义检索。
- **CI 成本**：真实评测默认只跑 `smoke` 子集（11 条）并设置 `--min-pass-rate`；完整 65 条建议手动触发或夜间执行，避免 PR 上产生高额 LLM 费用。
- **价格估算**：成本按可配置的 `EVALUATION_INPUT_PRICE_PER_MTOK` / `EVALUATION_OUTPUT_PRICE_PER_MTOK` 估算，未知模型沿用同一价格并标注为估算值。
- **对比严格性**：数据集不同或维度权重不同时标记不可比；评审模型/阈值不同给出 warning。

---

## 12. 学习要点

1. **评测不是“跑一遍模型”**：需要可重复的数据集、真实证据、明确的“无证据”语义，才能让分数可解释。
2. **N/A 不是 0**：把缺失当 0 会把“没测”误判成“能力差”，最终优化方向会完全错。维度级 N/A + 权重重归一化是核心设计。
3. **确定性指标与语义评分互补**：工具选择、参数、执行成功率、耗时/成本必须规则化；答案正确性、计划合理性、忠实度交给独立评审模型。
4. **评审模型也要容错**：结构化输出可能退化、超时、失败；失败时保留规则分，语义指标 N/A，而不是把任务判死。
5. **评测证据要能回放**：每条用例生成真实 Trace，分数争议时可以回到 Span 级输入输出与 token 明细。

---

## 13. 相关文档

- [数据库设计](DATABASE.md)
- [API 文档](API.md)
- [测试报告](TEST_REPORT.md)
- [学习文档](LEARNING.md)
- 旧版 M6 评测：[docs/09-Evaluation/](../09-Evaluation/README.md)
