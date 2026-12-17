# AgentTrace（Python 版）

**简体中文** | [English](README.en.md)

基于 Multi-Agent 的 **AI Agent 自主诊断与优化平台**。

> An Autonomous AI Agent Observability and Diagnosis Platform.
> 核心理念：让 AI Agent 不仅「观察」另一个 Agent，还能「理解、诊断、并帮助它变得更好」。

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?logo=postgresql&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-blue)
![MCP](https://img.shields.io/badge/MCP-purple)
![License](https://img.shields.io/badge/License-MIT-green)

## 项目背景

AI Agent 的落地难点，除了「能不能跑通」，更在于「跑不通时能不能说清楚为什么」。一次 Agent 执行往往由任务规划、多次 LLM 调用、Tool 调用、RAG 检索、记忆读写和多角色协作组成，链路长、分支多、结果不确定。传统日志和单轮调试很难回答这些问题：

- 这一轮到底走了哪条路径？在哪一步开始偏离预期？
- Token 和耗时主要花在哪里？换 Prompt 或模型之后是变好还是变差？
- 出错时依据了哪些知识、哪几次工具返回？结论有没有证据支撑？
- 上一个项目踩过的坑，能不能被检索、复用，而不是每次都靠人肉排查？

同时，现有工具大多停留在「采集 + 展示」：能看到调用链的延迟，却理解不了 Agent 的语义——不知道一次回答依据了哪条知识、为什么选择这个工具。排障仍然高度依赖个人经验，知识无法沉淀。

AgentTrace 想补上的正是这一段：让 AI Agent 不仅能被「观察」，还能被「理解、诊断，并在用户授权后变得更好」。

## 项目介绍

AgentTrace 是一个基于 **Multi-Agent** 的 AI Agent **自主诊断与优化平台**，使用 Python + LangGraph + FastAPI + PostgreSQL + Qdrant 构建，配套 Python SDK、MCP Server 和 React Dashboard。

它的工作闭环是：

1. **理解执行轨迹**：通过 SDK 无侵入采集 Trace / Span / Token，还原 Agent 每一步做了什么、花了多少成本。
2. **分析异常与成本**：Supervisor 分配角色，Trace / Error / Cost 分析 Agent 并行取证，Report Agent 汇总；Planning 作为独立执行架构提供任务拆解与重规划。
3. **检索历史故障知识**：基于 Qdrant 的 RAG 检索运维手册与历史案例，长期记忆沉淀 Episodic / Semantic 经验。
4. **交叉验证与反思**：Reflection 对每条结论做证据检查与一致性检查，必要时进行有限次重分析。
5. **输出带证据链的诊断报告**：结论可追溯到具体的 Trace / Span / 知识条目，并由 Evaluation 给出自动化评估指标。

与只做「看板」的观测工具不同，AgentTrace 的目标是把 Planning、Multi-Agent、RAG、Memory、Tool Calling、Evaluation 六个方向真正串成一条可运行的诊断链路——M0~M8 每个阶段都有真实可运行的产出，而非 mock 演示。

## 项目状态

✅ **M0~M8 已全部完成**（见 [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md)）。

✅ **Evaluation Center（新增）**：可管理数据集、异步批量评测、七维评分、独立 LLM 评审、真实 Trace 证据、版本对比。见 [docs/14-Evaluation-Center/](docs/14-Evaluation-Center/README.md)。

**诊断可靠性与 Agent 流程优化**：项目鉴权与检索隔离、共享执行预算、只读工具结果复用、报告复核、混合检索和记忆索引恢复已接入。新增六种架构的配对消融脚本；真实模型消融尚未运行，暂不宣称 Multi-Agent 优于其他架构。

## 系统架构

![系统架构](docs/images/architecture.png)

## 诊断流水线

![诊断流水线](docs/images/pipeline.png)

上图展示能力分层；当前 REST 诊断入口由 `DiagnosisService` 编排，实际流程为：

1. **鉴权与检索**：校验项目 API Key，可选召回项目知识与历史记忆。
2. **Multi-Agent 取证**：Supervisor 分配 Trace / Error / Cost 角色，同一轮共享相同只读工具调用结果，Report Agent 汇总并标注证据范围与部分失败。
3. **Reflection**：检查分析结论和最终报告的证据支持情况，在预算内有限重分析；复核未完成时明确提示。
4. **记忆保存**：仅用户显式开启保存，且复核完整通过时写入项目情景记忆。

Planning 支持基于工具 schema 的计划生成、前序步骤结果引用及保留成功结果的重规划；Evaluation 独立负责批量评测与架构比较，并非每次 `/diagnose` 请求的必经步骤。

## 界面预览

界面默认深色主题，可在左下角一键切换浅色，右上角切换界面语言（简体中文 / English / 日本語 / 한국어）；以下截图均为默认深色界面。

| 页面 | 说明 |
|---|---|
| 总览 | 全局指标、模型 Token 占比、最近 Trace |
| Trace 浏览器 | 按项目 + API Key 查询 Trace 列表 |
| Trace 详情 | Span 瀑布图、耗时占比与 Token 用量 |
| AI 诊断 | 查看调度角色、各角色的分析证据与最终报告 |
| 评估中心 | 七维评分、评测任务/数据集、真实 Trace 证据、版本对比 |
| 知识库 | 知识库文档列表 |

![总览](docs/images/overview.png)

![Trace 浏览器](docs/images/trace-explorer.png)

![Trace 详情](docs/images/trace-detail.png)

![AI 诊断的角色调度管线与 Trace 分析](docs/images/diagnose.png)

![评估中心](docs/images/eval-dashboard.png)

![评测报告](docs/images/eval-report.png)

![版本对比](docs/images/eval-compare.png)

![知识库](docs/images/knowledge.png)

### 多语言界面

Dashboard 支持 **简体中文、English (US)、日本語、한국어** 四种界面语言，在顶栏右上角的地球图标按钮即可随时切换（与深浅色模式一样即时生效），也可在「项目连接」弹窗的「界面语言」中切换：

- 选择结果保存在浏览器 `localStorage`，刷新或下次打开自动恢复；首次访问按浏览器语言自动匹配，无法匹配时默认简体中文。
- 导航、页面标题、表格、弹窗、表单校验、命令面板、图表图例与提示、状态标签、分页、数字与相对时间格式都会同步切换，Ant Design 组件语言也随之切换。
- 后端返回的业务数据（如报告正文、数据集名称）保持原样展示；前端固定的枚举标签与维度名称会按当前语言翻译。
- 零第三方依赖，基于 React Context 的轻量实现，翻译字典位于 `frontend/src/i18n/messages/`，缺失译文自动回退中文原文。

![语言切换菜单](docs/images/i18n-language-menu.png)

![English 界面总览](docs/images/i18n-overview-en.png)

## Evaluation Center

在既有 Trace/诊断/RAG/Memory 能力上新增的独立评测系统：

- **数据集管理**：数据集/用例 CRUD，正常/异常/边界场景，JSON/CSV 导入导出，一键导入标准评测集。
- **被测 Agent 参数**：创建任务时按类型配置 ReAct 系统提示词、Planning 重规划次数、Multi-Agent 完整诊断流程及 Reflection/检索参数；服务端严格校验字段与范围，任务详情保留配置快照。
- **项目隔离**：评测管理接口要求项目 API Key 和 `project_id`；数据集、任务、统计与导出按项目隔离。
- **异步批量评测**：选择 Agent（ReAct / Planning / Multi-Agent）、版本、模型、工具与权重；支持启动/暂停/恢复/取消、进度跟踪。
- **七维评分**：任务完成、工具调用、规划推理、RAG、记忆、性能与成本、稳定性；缺失证据标记 N/A 并重新归一化，绝不当 0 分。
- **RAG/Memory 真实评测**：标准集含 15 条知识库/记忆用例；知识检索优先向量，embedding 不可用时回落到真实知识文档的关键词检索；Memory 使用真实记忆记录（关键词模式支持中英同义词扩展）。ReAct 运行中 RAG/Memory 已实际参与评分。
- **独立 LLM 评审**：评审模型与被测 Agent 解耦，输出分数 + 置信度 + 理由；评审失败/低置信度自动降级为 N/A。
- **真实证据**：每条用例写入真实 Trace/Span/TokenUsage，报告里的 Trace ID 直接跳现有瀑布图。
- **报告与对比**：综合分、通过率、维度得分、失败原因、AI 优化建议；同数据集 + 同权重才可对比，支持历史趋势（综合分/耗时/成本）。
- **Markdown 导出**：任务详情页一键下载报告，包含总览、七维得分、性能与成本、失败原因、优化建议与逐用例结果，便于归档和分享。

快速体验：

```bash
# 后端启动后，导入标准评测集（幂等）
curl -X POST -H "X-API-Key: $AGENTTRACE_API_KEY" \
  "http://localhost:8000/evaluation/datasets/seed-standard?project_id=$AGENTTRACE_PROJECT_ID"

# 打开 http://localhost:5173/evaluation
# 右上角连接 demo-project / agt_demo_key
# 数据集 → 导入标准评测集；评测任务 → 新建评测 → 创建并启动
# 完成后进入任务详情，可查看七维报告并「下载 Markdown 报告」
```

完整架构、数据库、API 与测试报告见 [docs/14-Evaluation-Center/](docs/14-Evaluation-Center/README.md)。

## 技术栈

Python 3.12 · LangGraph · LangChain · FastAPI · SQLAlchemy(asyncio) · PostgreSQL · Qdrant · MCP · React 18 + TypeScript + Vite + Ant Design + ECharts · Docker

## 核心能力

- **采集（SDK）**：`sdk/agenttrace/` 无侵入埋点，采集 Trace / Span / Token 用量，异步 HTTP 上报（API Key 鉴权，服务端只存哈希）。
- **诊断（Multi-Agent）**：项目鉴权 → 可选知识/记忆召回 → Supervisor + Trace/Error/Cost 分析 → Report → Reflection 与有限重分析。
- **检索（RAG + 记忆）**：向量与关键词结果通过 RRF 融合，过滤低相关命中；知识索引按活动版本发布，长期记忆以 PostgreSQL 为正文真源，向量异常时关键词降级并支持重建索引。
- **执行控制**：嵌套 Agent 共享模型调用、Token 和耗时预算；相同只读工具调用在轮内复用，超长证据明确标注节选。
- **反思与评估**：证据检查、一致性检查、有限重分析；Evaluation Center 提供数据集、异步批量评测、七维评分、独立 LLM 评审、报告、版本对比与 Markdown 导出。
- **开放（REST + MCP）**：REST API 供 SDK / Dashboard 使用；MCP Server 把只读诊断工具开放给其他 Agent。
- **展示（Dashboard）**：React Dashboard（总览 / Trace 浏览器 / Trace 详情 / AI 诊断 / 知识库 / Evaluation Center）。
- **多语言（Dashboard）**：简体中文 / English (US) / 日本語 / 한국어 四种界面语言，顶栏与设置弹窗均可切换，偏好本地持久化，Ant Design 与 Intl 格式化同步。

## 技术亮点

- **安全鉴权**：API Key 用 sha256 哈希存储 + `secrets.compare_digest` 常数时间比较，服务端不存明文（ADR-0007）。
- **无侵入埋点**：SDK 通过 contextvars 自动挂父子 Span，业务代码零改动即可采集 Trace / Span / Token，异步 HTTP 上报（ADR-0006）。
- **语义单源**：MCP Server 复用 M1 的 LangChain 工具实现，REST / MCP / 内部工具返回同一套 JSON 语义。
- **Human-in-the-loop**：Memory 的 Working 图通过 LangGraph `interrupt` / `Command(resume)` 在关键节点人工确认（ADR-0004）。
- **语义记忆**：Episodic → Semantic 的 LLM 巩固（`distill` 注入点隔离 LLM），语义检索 + 去重。
- **证据可追溯**：Reflection 对每条结论做证据检查（`SUPPORTED / MISSING / CONTRADICTED / UNVERIFIABLE`）。

## 目录结构

```
agenttrace/
├── backend/            FastAPI 应用（agents / api / core / rag / memory / reflection / evaluation / repositories / models / schemas / tools）
│   └── alembic/        数据库迁移
├── sdk/agenttrace/     Python SDK（Tracer / Trace / Span / TraceCallbackHandler / HTTPExporter）
├── mcp_server/         MCP Server（只读诊断工具）
├── frontend/           React Dashboard（Vite + AntD + ECharts，含 i18n 多语言）
├── scripts/            演示脚本（seed / sdk_demo / mcp_client_demo / diagnose / memory / reflection / eval 等）
├── docs/               项目规划 + 开发进度 + Evaluation Center 文档
├── docker-compose.yml  一键部署
└── pyproject.toml      uv 项目配置
```

## 快速开始（本地开发）

```bash
# 1. 安装依赖
uv sync

# 2. 配置环境变量（复制示例并填入真实 Key）
cp .env.example .env

# 3. 启动依赖（PostgreSQL + Qdrant，可用 Docker）
docker compose up -d postgres qdrant

# 4. 执行数据库迁移
uv run python -m alembic -c backend/alembic.ini upgrade head

# 5. （可选）写入演示数据
uv run python scripts/seed_demo_data.py

# 6. 启动后端
uv run python -m uvicorn backend.app.main:app --reload

# 7. 导入标准评测集（后端启动后，另开终端；幂等）
curl -X POST -H "X-API-Key: $AGENTTRACE_API_KEY" \
  "http://localhost:8000/evaluation/datasets/seed-standard?project_id=$AGENTTRACE_PROJECT_ID"

# 8. 启动前端 Dashboard（另开终端）
cd frontend && npm install && npm run dev
```

- 后端：http://localhost:8000（OpenAPI 文档 http://localhost:8000/docs）
- 前端：http://localhost:5173

## 使用教程

> 前置：先完成上方「快速开始」的 1~5 步（服务已启动、演示数据已写入）。AI 诊断与知识库步骤需要配置对应 API Key（见「环境变量」）。

### 1. 创建接入项目，获取 API Key

```bash
curl -X POST http://localhost:8000/projects \
  -H "Content-Type: application/json" \
  -d '{"name": "my-agent-project"}'
```

返回（`api_key` 仅此一次返回，请妥善保存）：

```json
{"project_id": "<uuid>", "name": "my-agent-project", "api_key": "agt_..."}
```

### 2. 用 SDK 无侵入采集 Trace

```python
from sdk.agenttrace import AgentTraceClient, Tracer, TraceCallbackHandler

client = AgentTraceClient(
    endpoint="http://localhost:8000",
    api_key="<上一步的 api_key>",
    project_id="<上一步的 project_id>",
)
tracer = Tracer(client)
handler = TraceCallbackHandler(tracer)

with tracer.trace("外部 Agent 诊断") as trace:
    with tracer.span("agent_run", span_type="chain"):
        await agent.ainvoke(
            {"messages": [("user", "查询 tr-demo-001 详情")]},
            config={"callbacks": [handler]},
        )

await client.flush(trace)  # 异步上报
```

完整可运行示例：`scripts/sdk_demo.py`。

### 3. 在 Dashboard 查看 Trace

打开 http://localhost:5173 →「Trace 浏览器」：选择项目、填 API Key、点「加载 Traces」；点击 Trace ID 进入详情，查看 spans / token / 成本。

### 4. AI 诊断

```bash
# 单 Agent 诊断（M1）
uv run python scripts/diagnose.py "查询 trace tr-demo-001 的详情"

# Multi-Agent 综合诊断（M3）
uv run python scripts/diagnose_multi.py "全面分析 demo-project 的健康状况"
```

或通过 REST API：

```bash
curl -X POST 'http://localhost:8000/diagnose?project_id=<project_id>' \
  -H 'X-API-Key: <创建项目返回的 api_key>' \
  -H "Content-Type: application/json" \
  -d '{"query": "分析失败率最高的 trace", "use_retrieval": true, "reflect": true, "save_verified_memory": false, "max_reanalyses": 1}'
```

`project_id` 为查询参数，必须与 API Key 对应。Dashboard 使用当前所选项目凭据，本地诊断历史按项目隔离。达到执行预算且尚无可返回报告时返回 429，总耗时超限返回 504。

### 5. 知识库（RAG）

```bash
docker compose up -d qdrant
uv run python scripts/ingest_knowledge.py
```

把演示知识文档切分、向量化写入 Qdrant，后续诊断可检索知识库增强回答。

### 6. 通过 MCP 开放诊断工具

```bash
# 启动 MCP Server（stdio）
uv run python -m mcp_server.server

# MCP Client 冒烟
uv run python scripts/mcp_client_demo.py
```

把 `trace_query` / `span_query` / `cost_analysis` 三个只读工具以 MCP 协议开放给任意 MCP Client。

## Docker Compose 一键部署

```bash
cp .env.example .env   # 填入真实 API Key
docker compose up -d --build
```

启动后：

| 服务 | 地址 |
|---|---|
| Dashboard | http://localhost:8080 |
| 后端 API | http://localhost:8000 |
| PostgreSQL | localhost:5432 |
| Qdrant | http://localhost:6333 |

后端容器启动时自动执行 Alembic 迁移，无需手动建表。

## REST API

| 方法 | 路径 | 鉴权 | 说明 |
|---|---|---|---|
| GET | `/health` | 无 | 健康检查 |
| GET | `/projects` | 无 | 列出项目 |
| POST | `/projects` | 无 | 创建项目（返回一次性 API Key） |
| POST | `/ingest/trace` | `X-API-Key` | SDK 上报一条 Trace |
| GET | `/traces` | `X-API-Key` | 列出项目下 Trace |
| GET | `/traces/{trace_id}` | `X-API-Key` | Trace 详情（spans + token + 成本） |
| GET | `/overview` | 无 | 全局指标聚合 |
| POST | `/diagnose` | `X-API-Key` | 项目范围 AI 诊断；需查询参数 `project_id` |
| GET | `/knowledge` | 无 | 列出知识库文档 |
| GET | `/evaluation/dataset` | 无 | 兼容 M6：内存标准集与指标 |
| GET | `/evaluation/dashboard` | `X-API-Key` + `project_id` | Evaluation Center 总览 |
| GET/POST | `/evaluation/datasets` | `X-API-Key` + `project_id` | 数据集列表 / 创建 |
| POST | `/evaluation/datasets/seed-standard` | `X-API-Key` + `project_id` | 幂等导入标准评测集 |
| GET/POST | `/evaluation/datasets/{id}/cases` | `X-API-Key` + `project_id` | 用例列表 / 新增 |
| POST | `/evaluation/datasets/{id}/import` | `X-API-Key` + `project_id` | JSON/CSV 导入用例 |
| GET | `/evaluation/datasets/{id}/export` | `X-API-Key` + `project_id` | JSON/CSV 导出用例 |
| POST | `/evaluation/tasks` | `X-API-Key` + `project_id` | 创建评测任务 |
| POST | `/evaluation/tasks/{id}/start` | `X-API-Key` + `project_id` | 启动/暂停/恢复/取消 |
| GET | `/evaluation/tasks/{id}/report` | `X-API-Key` + `project_id` | 评测报告 |
| GET | `/evaluation/tasks/{id}/export` | `X-API-Key` + `project_id` | 下载 Markdown 评测报告 |
| GET | `/evaluation/comparison` | `X-API-Key` + `project_id` | 版本对比（同数据集/同权重才可比） |
| GET | `/evaluation/trend` | `X-API-Key` + `project_id` | 历史综合分/耗时/成本趋势 |

> `POST /projects` 返回的一次性明文 API Key 用于 SDK 上报、`/traces` 查询与 `/diagnose` 诊断；服务端只存哈希。

> 上表是**直连后端**（`http://localhost:8000`）的路径，SDK 默认按此访问。Dashboard 经 Vite / nginx 同源访问时统一带 `/api` 前缀（如 `/api/traces`、`/api/evaluation/dataset`），由代理去掉前缀后转发，避免与前端路由 `/traces`、`/evaluation` 冲突。

## SDK 使用

```python
from sdk.agenttrace import AgentTraceClient, Tracer, TraceCallbackHandler

client = AgentTraceClient(
    endpoint="http://localhost:8000", api_key="<创建项目返回的 Key>", project_id="<project_id>"
)
tracer = Tracer(client)
handler = TraceCallbackHandler(tracer)

with tracer.trace("外部 Agent 诊断") as trace:
    with tracer.span("agent_run", span_type="chain"):
        await agent.ainvoke(
            {"messages": [("user", "查询 tr-demo-001")]}, config={"callbacks": [handler]}
        )

await client.flush(trace)
```

完整示例见 `scripts/sdk_demo.py`。

## MCP 使用

把只读诊断工具（`trace_query` / `span_query` / `cost_analysis`）以 MCP 协议开放：

```bash
# MCP Server（stdio，供 MCP Client 以子进程方式拉起）
uv run python -m mcp_server.server

# 官方 MCP Client 冒烟（需先 seed 演示数据）
uv run python scripts/mcp_client_demo.py
```

工具与 M1 的 LangChain 工具语义一一对应，返回同样的 JSON。详见 [mcp_server/README.md](mcp_server/README.md)。

## 测试与代码质量

```bash
uv run ruff check                        # 静态检查（lint）
uv run pytest                            # 单元 + 集成测试
uv run mypy                              # 类型检查
uv run pre-commit run --all-files        # 提交前检查
```

| 项 | 结果 |
|---|---|
| pytest | ✅ 162 passed（含诊断可靠性与 Agent 流程回归） |
| ruff / ruff format | ✅ 静态检查与格式检查通过 |
| mypy | ✅ 0 errors（167 个源文件） |
| 前端类型检查 | ✅ `tsc --noEmit` 通过 |
| 前端构建 | ✅ `npm run build` 通过（页面级 chunk + 3 vendor chunk） |
| 真实评测 | 历史版本结果见测试报告；本轮未运行真实 LLM、Embedding 或外部 Qdrant 验证，不能据历史分数推断当前架构收益 |
| 评测门禁 | ✅ `scripts/eval_ci.py` 支持 `--tags smoke` / `--rerun-failed`，输出 JSON + Markdown 并按阈值退出 |

Evaluation Center 详细测试报告：[docs/14-Evaluation-Center/TEST_REPORT.md](docs/14-Evaluation-Center/TEST_REPORT.md)。

### 本次配置与隔离改动的验证（2026-12-15）

- Ruff、后端 MyPy、前端 TypeScript 和生产构建通过；配置目录、参数校验及运行时参数传递的 4 项回归测试通过。
- 上表的 162 项测试结果为历史全量结果。本次数据库集成测试因本机 PostgreSQL 拒绝连接未完成；未运行真实模型评测。
- 升级前执行 `uv run alembic upgrade head`，应用数据集项目归属迁移。仅关联一个项目的旧数据集自动归属该项目；多项目共用或未关联的数据集需管理员确认后迁移。
- 当前支持手动配置后创建并启动评测；尚未实现根据诊断建议自动修改配置、自动部署或回滚。

### 架构消融评测

对固定工作流、ReAct、Planning、Multi-Agent、RAG/Memory 管线、Reflection 管线进行交错重复评测，记录配对指标差值、Token、成本、延迟、适用样本数及输入/实现指纹。

```bash
# 默认只生成计划，不调用模型
uv run python scripts/eval_ablation.py --project demo-project --tags smoke --limit 4 --repeats 3 --seed 42

# 需数据库、Qdrant、演示数据及模型凭据；会产生真实模型费用
uv run python scripts/eval_ablation.py --project demo-project --tags smoke --limit 4 --repeats 3 --seed 42 --execute --output-dir artifacts/ablation/run-001
```

评测中心 API 使用 `X-API-Key` 和 `project_id` 做项目鉴权与数据隔离；标准评测集按项目独立复制。失败原因报告保留原始文本，并增加稳定的原因分类。测试使用隔离的 `agenttrace_test` PostgreSQL 数据库。评测后台任务仍为单进程执行，服务重启会标记中断，重新启动时从头运行。

## 环境变量

见 [.env.example](.env.example)。关键项：

- `DEEPSEEK_API_KEY` / `DEEPSEEK_BASE_URL` / `DEEPSEEK_MODEL` — 诊断 LLM
- `SILICONFLOW_API_KEY` / `SILICONFLOW_EMBEDDING_MODEL` — Embedding（RAG）
- `POSTGRES_*` — 数据库连接
- `QDRANT_URL` — 向量库
- `MAX_MODEL_CALLS` / `MAX_DIAGNOSIS_TOKENS` / `MODEL_MAX_OUTPUT_TOKENS` — 请求模型调用与 Token 预算；供应商未返回用量时使用应用侧估算，并非精确账单上限
- `MODEL_TIMEOUT_SECONDS` / `MODEL_MAX_RETRIES` / `MAX_EXECUTION_SECONDS` / `MAX_REFLECTION_ROUNDS` — 模型超时、重试、总耗时及反思轮次上限
- `EVALUATION_JUDGE_MODEL` — 评测评审模型（默认 `deepseek-chat`，与 Agent 解耦）
- `EVALUATION_JUDGE_API_KEY` / `EVALUATION_JUDGE_BASE_URL` — 可选，独立评审供应商；留空回落 DeepSeek
- `EVALUATION_INPUT_PRICE_PER_MTOK` / `EVALUATION_OUTPUT_PRICE_PER_MTOK` — 成本估算价格（USD / 1M tokens）

## 文档

- 项目规划：[docs/00-项目规划/](docs/00-项目规划/)
- 开发进度：[docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md)
- 诊断可靠性：[docs/15-诊断可靠性改进.md](docs/15-诊断可靠性改进.md)
- Agent 流程与消融：[docs/16-Agent流程优化与消融评测.md](docs/16-Agent流程优化与消融评测.md)
- Evaluation Center：[架构说明](docs/14-Evaluation-Center/README.md) · [学习文档](docs/14-Evaluation-Center/LEARNING.md) · [数据库](docs/14-Evaluation-Center/DATABASE.md) · [API](docs/14-Evaluation-Center/API.md) · [测试报告](docs/14-Evaluation-Center/TEST_REPORT.md)

## License

[MIT](LICENSE) © 2026 LIHANYU
