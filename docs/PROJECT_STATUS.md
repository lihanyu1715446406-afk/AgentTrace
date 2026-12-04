# AgentTrace 项目开发进度

> 依据：v2.0 第二十一章 21.5，每次开发结束必须更新本文件。

## 当前状态

- **当前里程碑**：M8（MCP + 工程化）——✅ 验收通过；**Evaluation Center（M9）**——✅ 已交付（2026-11-30）
- **整体阶段**：M0~M8 + Evaluation Center 全部完成；5 项遗留优化全部完成并验证（后端 ruff/pytest/mypy 全绿 + 前端构建通过 + pre-commit 已装）
- **最后更新**：2026-11-30

## 里程碑进度

| 里程碑 | 主题 | 状态 |
|---|---|---|
| M0 | 项目初始化与架构设计 | ✅ 已完成（验收通过） |
| M1 | 单 Agent + Tool Calling | ✅ 已完成（验收通过） |
| M2 | Planning | ✅ 已完成（验收通过） |
| M3 | Multi-Agent | ✅ 已完成（验收通过） |
| M4 | RAG | ✅ 已完成（验收通过） |
| M5 | Memory | ✅ 已完成（验收通过） |
| M6 | Reflection + Evaluation | ✅ 已完成（验收通过） |
| M7 | SDK 与数据采集 | ✅ 已完成（验收通过） |
| M8 | MCP + 工程化 | ✅ 已完成（验收通过） |
| M9 | Evaluation Center（新增） | ✅ 已完成（2026-11-30，真实评测跑通） |

## Evaluation Center（M9，2026-11-30）

**目标**：在既有 Trace / Agent / RAG / Memory 能力上，新增可管理数据集、异步批量评测、七维评分、独立 LLM 评审、报告与版本对比的完整系统。

### 交付内容

- **数据层**：`evaluation_datasets` / `evaluation_cases` / `evaluation_tasks` / `evaluation_case_results` 四张表；迁移 `536c996f9610_evaluation_center.py`。
- **数据集**：CRUD、正常/异常/边界场景、工具参数/事实/计划/RAG 文档/Memory 关键词等证据锚点、JSON/CSV 导入导出、标准集一键导入。
- **任务**：创建 / 启动 / 暂停 / 恢复 / 取消；进度轮询；逐用例超时与重试；重启中断复位。
- **评测引擎**：复用 ReAct / Planning / Multi-Agent；LLM 回调 + 工具包装采集真实证据；每条用例写入真实 Trace/Span/TokenUsage。
- **七维评分**：Task Completion / Tool Calling / Planning / RAG / Memory / Performance & Cost / Reliability；N/A 维度不参与综合分并按剩余权重重归一化；综合分与实际通过率分开。
- **LLM-as-a-Judge**：独立模型/独立成本，扁平分数字段 + 置信度 + 理由；评审失败/低置信度降级 N/A。
- **报告**：七维得分、子指标、通过率、耗时/P95、Token/成本、失败原因、最薄弱维度、AI 建议、逐用例 Trace。
- **版本对比**：同数据集 + 同权重才可比；分组柱状图、维度表、性能成本表、历史趋势（综合分/耗时/成本）。
- **前端**：Evaluation Center 六个路由（总览/任务/报告/数据集/用例编辑/版本对比），雷达 + 柱状 + 折线 + 进度条 + Trace 跳转。
- **文档**：`docs/14-Evaluation-Center/README.md`（架构/学习）、`DATABASE.md`、`API.md`、`TEST_REPORT.md`。

### 验收结果

| 项 | 结果 |
|---|---|
| 后端测试 | ✅ 98 passed（含 Evaluation Center 15 项） |
| ruff / format / mypy | ✅ All checks passed / 173 files formatted / 0 errors（156 files） |
| 前端 tsc / build | ✅ 通过；3653 modules，页面级 chunk + 3 vendor chunk |
| 真实评测 | ✅ Planning 5/5：v2 89.84；ReAct 8/8（含 RAG/Memory）：92.31，RAG 77.81、Memory 83.33；Planning 对 ReAct 正确 N/A |
| 版本对比 | ✅ v1 90.71 vs v2 89.84，同数据集/同权重可比；性能成本表与趋势可用 |
| 证据链 | ✅ 每条用例真实 Trace ID 可跳现有瀑布图 |
| 数据原则 | ✅ 无 mock 结果进入 UI；缺失证据严格 N/A，不当 0 |

### 已知限制

- 进程内 asyncio runner（无 Celery/Redis），服务重启会中断任务并标记 failed。
- 暂停在用例之间生效；取消会直接取消 asyncio 任务。
- RAG/Memory 需要真实知识与记忆数据；标准集已含 3 条用例，记忆需运行 `scripts/seed_eval_memory.py`。当前 SiliconFlow Key 失效，知识检索回落关键词检索，Memory 评测使用关键词召回。
- 评测 API 暂未接项目鉴权；成本为按配置价格估算。
- 详细限制与测试记录见 `docs/14-Evaluation-Center/TEST_REPORT.md`。

## M5 验收结果（ruff + pytest 已通过）

| 验收项 | 结果 |
|---|---|
| Checkpointer（短期记忆/中断恢复） | ✅ `WorkingMemory` + `interrupt`/`Command(resume)`；生产用 `AsyncPostgresSaver`，测试用 `InMemorySaver` |
| Working Memory | ✅ LangGraph State + Checkpointer（`memory/working.py`） |
| Episodic / Semantic Memory | ✅ 共用 `MemoryRecord` 表，`MemoryType` 区分（EPISODIC/SEMANTIC/PROCEDURAL） |
| 检索 | ✅ `MemoryManager.recall`（project + 类型 + PG `ILIKE` 关键词） |
| 更新 | ✅ `MemoryManager.update` |
| 去重 | ✅ 写入前精确内容匹配，命中则更新而非新增 |
| 巩固 | ✅ `MemoryManager.consolidate`（LLM 把 episodic 提炼成 semantic；`distill` 注入点隔离 LLM） |
| Agent 在新任务中检索历史经历 | ✅ `memory_search` 只读工具 + `ToolRegistry` 可选 `memory_tool` |
| `uv run pytest` 全绿 | ✅ 41 passed（33 旧 + 8 新），2 warnings（M1 `create_react_agent` 弃用） |
| `uv run ruff check` | ✅ All checks passed |
| 学习文档 07 产出 | ✅ 见下文 |

## M5 完成内容

- **短期记忆（Working + Checkpointer）** `backend/app/memory/working.py`：`WorkingMemory` 封装「analyze → confirm（`interrupt`）→ finalize」三节点图，`start` 停在人工确认点、`resume` 用同一 `thread_id` 恢复；体现 ADR-0004「Human-in-the-loop」。
- **Checkpointer 配置** `backend/app/memory/checkpoint.py`：`get_checkpoint_conn_string()`（psycopg 连接串，复用全局 PG 配置）+ `build_in_memory_checkpointer()`（测试用）。
- **长期记忆管理** `backend/app/memory/manager.py`：`MemoryManager` 提供 `record`（去重）、`recall`（ILIKE 检索）、`update`、`consolidate`（LLM 巩固）；`distill` 注入点隔离 LLM。
- **数据访问** `backend/app/repositories/memory_record_repository.py`：`MemoryRecordRepository`（add/get/list_by_project/find_duplicate/search）。
- **结构化模型** `backend/app/schemas/memory.py`：`MemoryType` / `MemoryRecordRead` / `MemoryWriteResult` / `MemorySearchResult` / `ConsolidationDraft` / `ConsolidationResult` / `WorkingSnapshot`。
- **检索工具** `backend/app/tools/memory_tools.py`：`build_memory_search_tool`（只读 `memory_search`）；`tools/base.py` 的 `ToolRegistry` 加可选 `memory_tool`。
- **脚本** `scripts/memory_demo.py`（长期记忆全流程 + Agent 检索）、`scripts/memory_checkpoint_demo.py`（PG 持久化中断恢复）。
- **依赖** `pyproject.toml` 加 `langgraph-checkpoint-postgres>=2.0`（生产 PG checkpointer）。
- **测试** `backend/tests/test_memory.py`（8）：写入/去重、关键词+类型检索、更新、巩固（distill 注入）、无情景记忆跳过、memory_search 工具、中断恢复（确认 + 拒绝）。
- **代码质量**：修复 isort（`schemas/__init__.py` 的 memory 排序）、UP040（`DistillFunc` 用 PEP 695 `type` 别名）、State 定义不加 `from __future__ import annotations`。

## M6 验收结果（ruff + pytest 已通过）

| 验收项 | 结果 |
|---|---|
| 证据检查（识别缺证据结论） | ✅ `Reflector.reflect` 逐条结论 vs 工具数据，判定 `EvidenceStatus`（SUPPORTED/MISSING/CONTRADICTED/UNVERIFIABLE） |
| 一致性检查 | ✅ `Reflector` 检查结论间矛盾（`ConsistencyIssue`） |
| 有限重分析 | ✅ `ReflectiveDiagnoser`：`needs_reanalysis` + `max_reflections` 双条件控制循环 |
| 标准测试集 | ✅ `STANDARD_DATASET`（4 条样本，基于 seed 演示数据） |
| 自动化评估 | ✅ `Evaluator.evaluate`：task_type_accuracy / tool_coverage / fact_coverage / passed |
| LLM-as-a-Judge | ✅ `build_llm_judge`（`_JudgeVerdict` 结构化输出） |
| `uv run pytest` 全绿 | ✅ 51 passed（41 旧 + 10 新），2 warnings（M1 `create_react_agent` 弃用） |
| `uv run ruff check` | ✅ All checks passed |
| 学习文档 08/09 产出 | ✅ 见下文 |

## M6 完成内容

- **反思（Reflection）** `backend/app/reflection/reflector.py`：`Reflector` 对 `SupervisorResult` 逐条结论做证据检查（`ClaimCheck` + 四态 `EvidenceStatus`）+ 一致性检查（`ConsistencyIssue`）；`judge`/`consistency_checker` 注入点隔离 LLM。
- **有限重分析** `backend/app/reflection/reflective_agent.py`：`ReflectiveDiagnoser` 包装诊断函数，`needs_reanalysis` + `max_reflections` 控制循环。
- **评估（Evaluation）** `backend/app/evaluation/evaluator.py`：`Evaluator.evaluate` 算 task_type_accuracy / tool_coverage / fact_coverage / passed；`build_llm_judge` 提供 LLM-as-judge。
- **标准测试集** `backend/app/evaluation/dataset.py`：`STANDARD_DATASET`（4 条样本）。
- **结构化模型** `backend/app/schemas/reflection.py`（`EvidenceStatus`/`ClaimCheck`/`ConsistencyIssue`/`ReflectionResult`/`ReflectiveResult`）、`backend/app/schemas/evaluation.py`（`EvalSample`/`CaseOutput`/`EvalCaseResult`/`EvalReport`）。
- **脚本** `scripts/reflection_demo.py`（真实 LLM 反思 + 重分析）、`scripts/eval_demo.py`（真实 LLM 评估）。
- **测试** `backend/tests/test_reflection.py`（6）、`backend/tests/test_evaluation.py`（4）。

## M7 验收结果（ruff + pytest 已通过）

| 验收项 | 结果 |
|---|---|
| Python SDK | ✅ `sdk/agenttrace/`（`AgentTraceClient` / `Tracer` / `Trace` / `Span`） |
| Trace/Span 管理 | ✅ `Tracer.start_trace/end_trace/start_span/end_span` |
| 父子关系 | ✅ `Span.parent_span_id` + contextvars 自动挂父 Span |
| Token 记录 | ✅ `Span.record_token_usage` → 上报汇总 → `TokenUsage` |
| 异步上报 | ✅ `AgentTraceClient.flush`（httpx AsyncClient） |
| LangGraph 集成 | ✅ `TraceCallbackHandler`（on_llm_start/end + on_tool_start/end） |
| 鉴权 | ✅ `IngestService`（sha256 + `compare_digest`，只存哈希） |
| 采集展示闭环 | ✅ `POST /ingest/trace` + `GET /traces`（复用只读 Repository） |
| `uv run pytest` | ✅ 60 passed（51 旧 + 9 新） |
| `uv run ruff check` | ✅ All checks passed |
| 学习文档 10 产出 | ✅ 见下文 |

## M7 完成内容

- **Python SDK** `sdk/agenttrace/`：`client.py`（`AgentTraceClient`：flush/list_traces/get_trace）、`trace.py`（`Trace`）、`span.py`（`Span` + `record_token_usage`）、`tracer.py`（`Tracer`：上下文管理器 + 装饰器）、`context.py`（`_current_trace`/`_current_span` 两个 contextvars）、`langgraph.py`（`TraceCallbackHandler`）、`exporters/http.py`（`HTTPExporter`）。
- **后端采集链路**：`schemas/ingest.py`（`TraceIngest`/`SpanIngest`/`TokenUsageIngest`/`IngestResult`/`ProjectCreate` 等）→ `services/ingest_service.py`（`IngestService`：`create_project`/`authenticate`/`ingest`；sha256 + `compare_digest`）→ `repositories/ingest_repository.py`（`IngestRepository` 写入）→ `api/routes/{ingest,projects,traces}.py` + `api/dependencies.py`（`authenticate_project`）。
- **路由**：`POST /projects`（建项目 + 一次性返回明文 Key）、`POST /ingest/trace`（上报）、`GET /traces`、`GET /traces/{trace_id}`（展示）。
- **测试** `backend/tests/test_sdk.py`（5：父子关系/token/同步装饰器/异步装饰器 flush/payload）、`backend/tests/test_ingest.py`（4：哈希存储/落库+父子+token/坏 key 拒绝/未知项目拒绝）。
- **脚本** `scripts/sdk_demo.py`：真实 LangGraph Agent（`create_react_agent` + `TraceCallbackHandler`）采集 → 上报 → 查询展示真实数据。
- **依赖** `pyproject.toml`：`httpx` 从 dev 组提升为主依赖（SDK 运行时上报需要）。
- **ADR**：ADR-0006（SDK 走 HTTP 上报，不直连 DB）、ADR-0007（API Key sha256 + `compare_digest`）已写入 `系统架构设计.md`。

## M8 验收结果（ruff + pytest 已通过）

| 验收项 | 结果 |
|---|---|
| MCP Server | ✅ `mcp_server/server.py`：`MCPServer("AgentTrace")` + `@mcp.tool()` 注册 3 个只读工具（已迁移到 mcp 2.x API） |
| MCP Tools | ✅ `trace_query` / `span_query` / `cost_analysis`，复用 M1 `query_trace`/`query_span`/`analyze_cost`，语义单源 |
| MCP Client 可调用工具 | ✅ `scripts/mcp_client_demo.py`（stdio 连接 + `list_tools` + `call_tool`） |
| REST API 完善 | ✅ 新增 `GET /overview`、`GET /projects`、`POST /diagnose`、`GET /knowledge`、`GET /evaluation/dataset` |
| 鉴权 | ✅ M7 已实现：`X-API-Key` + `project_id` 匹配（sha256 + `compare_digest`） |
| React Dashboard | ✅ `frontend/`（Vite+React+TS+AntD+ECharts，6 页：总览/Trace 浏览器/Trace 详情/AI 诊断/知识库/评估） |
| Docker | ✅ `backend/Dockerfile` + `frontend/Dockerfile` + `frontend/nginx.conf` + `docker-compose.yml`（postgres/qdrant/backend/frontend） |
| Docker 一键部署运行 | ✅ `docker compose up -d --build` 四容器全 Up；后端迁移成功 + `GET /health` → `{"status":"ok"}` |
| 集成测试 | ✅ `backend/tests/test_api.py`（ASGI + 依赖覆盖，3→5 个）；`test_mcp.py`（5 个） |
| README | ✅ 完善部署/SDK/MCP/API/测试说明 |
| 学习文档 11/12/13 | ✅ 见下文 |
| `uv run pytest` | ✅ 70 passed（2 warnings：M1 `create_react_agent` 弃用） |
| `uv run ruff check` | ✅ All checks passed |

## M8 完成内容

- **MCP Server + 工具** `mcp_server/server.py`：`query_trace`/`query_span`/`analyze_cost` 三个实现（复用 `TraceRepository`/`SpanRepository`/`TokenUsageRepository`）+ `build_server(session_factory=None)` 工厂 + `@mcp.tool()` 注册 + stdio 入口。已从 v1 `FastMCP` 迁移到 mcp 2.x `MCPServer`（`from mcp.server.mcpserver import MCPServer`）。
- **MCP Client 冒烟** `scripts/mcp_client_demo.py`：stdio 拉起 `mcp_server.server`，`initialize → list_tools → call_tool`。
- **REST API 完善**：`routes/overview.py`（`GET /overview`）、`routes/projects.py`（`GET /projects`）、`routes/diagnose.py`（`POST /diagnose`，Multi-Agent）、`routes/knowledge.py`（`GET /knowledge`）、`routes/evaluation.py`（`GET /evaluation/dataset`）；新增 `OverviewRepository.summary()`、`ProjectRepository.list()`、`schemas/{overview,rag,evaluation}` 相关模型、`dependencies.get_llm_dependency/get_tools_dependency`。
- **React Dashboard** `frontend/`：Vite+React+TS+AntD+ECharts，6 页全部对接真实 REST 接口；`api/client.ts`（fetch 封装）、`apiKey.ts`（localStorage 存 project_id + API Key）、`hooks/useAsync.ts`。
- **Docker**：`backend/Dockerfile`（uv sync → alembic → uvicorn）、`frontend/Dockerfile`（node 构建 → nginx）、`frontend/nginx.conf`（SPA 回退 + API 反代）、`docker-compose.yml`（四服务）、`.dockerignore`。
- **测试** `backend/tests/test_api.py`（新增 `test_list_knowledge`、`test_evaluation_dataset`）、`backend/tests/test_mcp.py`（迁移到 `await server.list_tools()`）。
- **依赖** `pyproject.toml`：`mcp>=1.0`（解析到 mcp 2.3.0）。

## 遗留优化项（依次优化，2026-11-20）

对 M0~M8 收官后遗留的 5 个优化项依次处理（代码 + 后端回归验证已完成）：

| # | 优化项 | 状态 |
|---|---|---|
| 1 | `create_react_agent` → `langchain.agents.create_agent` | ✅ 代码 + 文档已改（`react_agent.py`、`scripts/sdk_demo.py`、`test_react_agent.py`、docs 02/03） |
| 2 | project_id「名称 vs UUID」解析 | ✅ `ProjectRepository.resolve()` + `trace_tools.py`/`cost_tools.py`/`mcp_server/server.py` + 6 个测试 |
| 3 | RAG/Memory 语义检索 + 语义去重 | ✅ `MemoryManager` 语义模式 + `memory/factory.py` + `tests/_fakes.py` + 3 个语义记忆测试；docs 07 已更新 |
| 4 | 前端 chunk 分割 | ✅ 路由级 `React.lazy` + `vite.config.ts` `manualChunks`（react/antd/echarts）；`npm run build` 通过，拆成 6 页面 chunk + 3 vendor chunk，主入口 11.6 kB |
| 5 | `pre-commit install` + `mypy` 校验 | ✅ `pre-commit` 加入 dev 依赖、`[tool.mypy]` 加 `files`；mypy 31 错误已清零（0 errors）；`git init` + `pre-commit install` 已装到 `.git/hooks/pre-commit` |

## 已知问题

- **检索质量随查询措辞波动**（M4/M6 遗留）：语义检索缓解但未根治，M6 用 Recall@K 量化。
- **语义记忆模式未经真实环境冒烟**：`build_semantic_memory_manager` 依赖真实 SiliconFlow embedding + Qdrant，测试用 `tests/_fakes.py` 隔离；真实链路待冒烟脚本验证。
- Docker 构建的「load metadata」阶段不走 Docker Desktop 代理、会直连污染 IP（daemon `docker pull` 正常）：本次用「先 `docker pull` 预拉基础镜像，再 build」绕开。

## 下一步

- M0~M8 + Evaluation Center 已完成；已继续加固诊断 Agent 主流程、知识/记忆检索与可重复架构对比。
- 后端回归验证 ✅：`uv run ruff check`（All checks passed）、`uv run ruff format --check`（173 files formatted）、`uv run pytest`（98 passed）、`uv run mypy`（0 errors，156 files）。
- 前端验证 ✅：`tsc --noEmit` 通过；`npm run build`（6.87s，页面级 chunk + vendor chunk；ECharts 已按需引入）。
- Evaluation Center 真实评测 ✅：Planning 5/5：v2 89.84；ReAct 8/8（含 RAG/Memory）：92.31，RAG 77.81、Memory 83.33；Planning 对 ReAct 正确 N/A 并重归一化；版本对比/性能成本表/趋势可用。
- 评测集与指标加固 ✅（2026-12-02）：标准集扩到 65 条并分层；新增 `tool_precision` / `tool_recall`、事实同义匹配与评审 `fact_coverage`；单用例通过改为「硬门槛 + 综合分阈值」；新增 `scenario_breakdown` / `dimension_pass_rates` 与 CI 门禁 `scripts/eval_ci.py`。
- 完整评测暴露问题后的首批优化 ✅（2026-12-02）：评测 Trace 按 `metadata.source` 与业务查询隔离；ReAct 增加工具/根因分析系统提示；关键词记忆检索增加中英同义词扩展；修正两条缺少 trace_id 的标准用例与身份期望事实。
- pre-commit ✅：`git init` + `uv run pre-commit install` 已装到 `.git/hooks/pre-commit`；`uv run pre-commit run --all-files` 三 hook（ruff / ruff-format / mypy）全 Passed。
- 换行符统一 ✅：新增 `.gitattributes`（`* text=auto eol=lf`），消掉 Windows `git add` 的 CRLF 警告。

### Evaluation Center 后续可做

1. 把进程内 runner 替换为 Celery/Redis/RQ，支持多进程与重启恢复。
2. 评测 API 增加登录/项目鉴权与租户隔离。
3. 恢复有效 embedding 服务，把知识检索/Memory 从关键词兜底切回语义检索。
4. 增加成本趋势的独立折线/预算告警；支持按模型/Prompt 维度筛选对比。
5. 导出 PDF/Markdown 评测报告。

## 对应学习文档

### 诊断可靠性与评测准确性加固（2026-12-04）

- Span 查询支持数据库分页、状态筛选和明确的证据完整性标记；ErrorAnalyzer 直接检索错误 Span，MCP 复用同一实现。
- 专业分析节点增加可配置超时与失败隔离；汇总失败时返回已有分析；部分失败不会被评测判为完整执行成功。
- Reflector 增加最终报告证据审查；修复事实匹配的常见否定、英文边界与 RAG 文档/来源双重命中的 Recall 计算。
- 新报告保存实际用例快照和评分配置指纹，严格阻止不一致条件的版本比较；历史报告需重新评测后再比较。
- 验证：完整回归 135 passed；随后补充数字匹配边界后，相关模块 56 passed。Ruff 与 mypy 通过。
- 设计、兼容性与后续边界见 [诊断可靠性与评测准确性改进](15-诊断可靠性改进.md)。

### Agent 主流程与检索可靠性（2026-12-04）

- `/diagnose` 现要求项目 Key，接入项目范围工具、请求内只读缓存、知识/记忆召回和有限 Reflection；只有显式请求且复核全通过才存项目记忆。
- 模型调用、Token 预留、模型超时、总耗时和分析轮次都有请求级上限。证据送入模型前显式提示节选；响应证据本身保留。
- Planning 计划基于实际注册工具 schema，可引用前步成功输出；重规划包含已完成结果及剩余计划。
- RAG 混合召回并按文档活动版本过滤；知识索引失败不会覆盖已发布版本。Memory 数据库存储优先，向量索引失败可关键词降级并显式重建。
- 增加六种架构的交错、配对消融脚本，记录实现/输入指纹、逐用例证据及适用率；尚未执行真实模型对比，不预判 Multi-Agent 收益。
- 验证：pytest 162 passed；mypy 167 个源文件无错误；Ruff、前端 TypeScript/生产构建、消融脚本 dry-run 通过。生产构建提示 Ant Design/ECharts vendor chunk 较大。
- 详见 [Agent 流程优化与消融评测](16-Agent流程优化与消融评测.md)。

- 规划文档：`docs/00-项目规划/`。
- 学习文档（15 要素格式）：`docs/02-Agent基础`、`docs/03-Tool-Calling`、`docs/04-Planning`、`docs/05-Multi-Agent`、`docs/06-RAG`、`docs/07-Memory`、`docs/08-Reflection`、`docs/09-Evaluation`、`docs/10-SDK与数据采集`、`docs/11-MCP`、`docs/12-工程化`、`docs/13-项目源码解析`。
- Evaluation Center：`docs/14-Evaluation-Center/README.md`（架构）、`LEARNING.md`（学习）、`DATABASE.md`、`API.md`、`TEST_REPORT.md`。
