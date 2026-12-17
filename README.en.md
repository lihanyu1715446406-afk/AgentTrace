# AgentTrace (Python Edition)

[简体中文](README.md) | **English**

An **AI Agent autonomous diagnosis and optimization platform** built on Multi-Agent architecture.

> An Autonomous AI Agent Observability and Diagnosis Platform.
> Core idea: let AI Agents not only *observe* another Agent, but also *understand, diagnose, and help it get better*.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?logo=postgresql&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-blue)
![MCP](https://img.shields.io/badge/MCP-purple)
![License](https://img.shields.io/badge/License-MIT-green)

## Background

The hard part of shipping AI Agents is not only "can it run", but "when it fails, can you explain why". A single Agent run usually consists of task planning, multiple LLM calls, tool calls, RAG retrieval, memory reads/writes, and multi-role collaboration. The chain is long, branching, and non-deterministic. Traditional logs and single-turn debugging struggle to answer questions like:

- Which path did this run take? At which step did it start drifting from expectations?
- Where did tokens and latency go? Did a prompt or model change make things better or worse?
- Which knowledge and which tool results supported an answer? Is the conclusion backed by evidence?
- Can pitfalls from previous projects be retrieved and reused instead of being investigated manually every time?

At the same time, most existing tools stop at "collection + display": they show latency along the call chain but do not understand Agent semantics — which knowledge an answer relied on, or why a tool was chosen. Troubleshooting still depends heavily on individual experience, and knowledge cannot accumulate.

AgentTrace is built to fill that gap: make AI Agents not only observable, but understandable, diagnosable, and — with user authorization — improvable.

## Overview

AgentTrace is a **Multi-Agent based AI Agent autonomous diagnosis and optimization platform** built with Python + LangGraph + FastAPI + PostgreSQL + Qdrant, together with a Python SDK, an MCP Server, and a React Dashboard.

Its closed loop is:

1. **Understand execution traces**: collect Trace / Span / Token data non-intrusively via the SDK, reconstructing what the Agent did at each step and how much it cost.
2. **Analyze anomalies and cost**: the Supervisor assigns roles, Trace / Error / Cost analysis Agents gather evidence in parallel, and the Report Agent consolidates; Planning is available as an independent execution architecture for task decomposition and replanning.
3. **Retrieve historical incident knowledge**: RAG over Qdrant retrieves operations manuals and past cases, while long-term memory stores episodic / semantic experience.
4. **Cross-validate and reflect**: Reflection checks evidence and consistency for every conclusion and performs a limited number of re-analyses when needed.
5. **Output evidence-backed diagnosis reports**: conclusions trace back to specific Traces / Spans / knowledge items, and Evaluation provides automated metrics.

Unlike observability tools that only offer dashboards, AgentTrace aims to connect Planning, Multi-Agent, RAG, Memory, Tool Calling, and Evaluation into one runnable diagnosis pipeline — M0–M8 each have real runnable deliverables rather than mock demos.

## Status

✅ **M0–M8 all completed** (see [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md)).

✅ **Evaluation Center (new)**: dataset management, asynchronous batch evaluation, seven-dimension scoring, independent LLM judge, real Trace evidence, and version comparison. See [docs/14-Evaluation-Center/](docs/14-Evaluation-Center/README.md).

**Diagnosis reliability & Agent workflow improvements**: project authentication and retrieval isolation, shared execution budgets, read-only tool result reuse, report verification, hybrid retrieval, and memory index recovery are in place. A paired ablation script covering six architectures has been added; real-model ablation has not been run yet, so no claim is made that Multi-Agent outperforms other architectures.

## System Architecture

![System architecture](docs/images/architecture.png)

## Diagnosis Pipeline

![Diagnosis pipeline](docs/images/pipeline.png)

The diagram above shows capability layers. The current REST diagnosis entry is orchestrated by `DiagnosisService`:

1. **Auth & retrieval**: validate the project API Key, optionally recall project knowledge and historical memory.
2. **Multi-Agent evidence gathering**: the Supervisor assigns Trace / Error / Cost roles; all roles in a round share the same read-only tool results; the Report Agent consolidates and marks evidence scope and partial failures.
3. **Reflection**: check whether analysis conclusions and the final report are supported by evidence, with limited re-analysis within budget; incomplete verification is explicitly surfaced.
4. **Memory saving**: only when explicitly enabled by the user and when verification fully passes, write to project episodic memory.

Planning supports tool-schema-based plan generation, references to previous step results, and replanning that preserves successful results. Evaluation independently handles batch evaluation and architecture comparison; it is not a mandatory step of every `/diagnose` request.

## UI Preview

The UI defaults to dark mode. Use the bottom-left control to switch to light mode and the top-right control to switch interface language (简体中文 / English / 日本語 / 한국어). All screenshots below use the default dark theme.

| Page | Description |
|---|---|
| Overview | Global metrics, model token share, recent Traces |
| Trace Explorer | Trace list queried by project + API Key |
| Trace Detail | Span waterfall, duration share, and token usage |
| AI Diagnosis | Assigned roles, per-role evidence, and final report |
| Evaluation Center | Seven-dimension scoring, tasks/datasets, real Trace evidence, version comparison |
| Knowledge Base | Knowledge document list |

![Overview](docs/images/overview.png)

![Trace Explorer](docs/images/trace-explorer.png)

![Trace Detail](docs/images/trace-detail.png)

![AI Diagnosis role pipeline and Trace analysis](docs/images/diagnose.png)

![Evaluation Center](docs/images/eval-dashboard.png)

![Evaluation report](docs/images/eval-report.png)

![Version comparison](docs/images/eval-compare.png)

![Knowledge Base](docs/images/knowledge.png)

### Multilingual UI

The Dashboard supports four interface languages: **简体中文, English (US), 日本語, 한국어**. Switch at any time from the globe button in the top-right header (instant, just like dark/light mode), or from the **Interface language** control in the **Project Connection** dialog:

- The choice is stored in browser `localStorage` and restored on reload; on first visit the browser language is matched automatically, falling back to Simplified Chinese.
- Navigation, page titles, tables, dialogs, form validation, command palette, chart legends/tooltips, status badges, pagination, number and relative-time formatting all update together, and Ant Design component locales switch as well.
- Backend-provided business data (such as report text and dataset names) is displayed as-is; fixed frontend enum labels and dimension names are translated into the current language.
- Zero third-party i18n dependencies — a lightweight React Context implementation. Translation dictionaries live in `frontend/src/i18n/messages/`, and missing entries fall back to the Chinese source text.

![Language switcher menu](docs/images/i18n-language-menu.png)

![Overview in English](docs/images/i18n-overview-en.png)

## Evaluation Center

An independent evaluation system built on top of Trace / diagnosis / RAG / Memory:

- **Dataset management**: dataset/case CRUD, normal/abnormal/boundary scenarios, JSON/CSV import/export, one-click import of the standard evaluation set.
- **Agent-under-test parameters**: when creating a task, configure ReAct system prompts, Planning replanning count, full Multi-Agent diagnosis flow, and Reflection/retrieval parameters by agent kind; the server strictly validates fields and ranges, and the task detail keeps a configuration snapshot.
- **Project isolation**: evaluation management APIs require the project API Key and `project_id`; datasets, tasks, statistics, and exports are isolated per project.
- **Asynchronous batch evaluation**: choose Agent (ReAct / Planning / Multi-Agent), version, model, tools, and weights; supports start/pause/resume/cancel and progress tracking.
- **Seven-dimension scoring**: task completion, tool calling, planning & reasoning, RAG, memory, performance & cost, reliability. Missing evidence is marked N/A and weights are renormalized — never treated as zero.
- **Real RAG/Memory evaluation**: the standard set includes 15 knowledge/memory cases; knowledge retrieval prefers vectors and falls back to keyword search over real documents when embeddings are unavailable; Memory uses real memory records (keyword mode supports Chinese/English synonym expansion). ReAct runs have RAG/Memory actually contributing to scores.
- **Independent LLM judge**: the judge model is decoupled from the Agent under test and outputs score + confidence + reason; judge failures or low confidence automatically degrade to N/A.
- **Real evidence**: every case writes real Trace/Span/TokenUsage, and Trace IDs in reports link directly to the existing waterfall view.
- **Reports and comparison**: overall score, pass rate, dimension scores, failure reasons, AI optimization suggestions; only tasks with the same dataset and weights are comparable, with historical trends (overall score / latency / cost).
- **Markdown export**: download the report from the task detail page in one click, including overview, seven-dimension scores, performance & cost, failure reasons, recommendations, and per-case results.

Quick start:

```bash
# After the backend is running, import the standard evaluation set (idempotent)
curl -X POST -H "X-API-Key: $AGENTTRACE_API_KEY" \
  "http://localhost:8000/evaluation/datasets/seed-standard?project_id=$AGENTTRACE_PROJECT_ID"

# Open http://localhost:5173/evaluation
# Connect demo-project / agt_demo_key in the top-right corner
# Datasets → Import standard set; Evaluation tasks → New evaluation → Create & start
# Open the task detail to review the seven-dimension report and "Download Markdown report"
```

For full architecture, database, API, and test report, see [docs/14-Evaluation-Center/](docs/14-Evaluation-Center/README.md).

## Tech Stack

Python 3.12 · LangGraph · LangChain · FastAPI · SQLAlchemy (asyncio) · PostgreSQL · Qdrant · MCP · React 18 + TypeScript + Vite + Ant Design + ECharts · Docker

## Core Capabilities

- **Collection (SDK)**: non-intrusive instrumentation in `sdk/agenttrace/` collects Trace / Span / token usage and reports asynchronously over HTTP (API Key auth; only hashes are stored server-side).
- **Diagnosis (Multi-Agent)**: project auth → optional knowledge/memory recall → Supervisor + Trace/Error/Cost analysis → Report → Reflection with limited re-analysis.
- **Retrieval (RAG + memory)**: vector and keyword results are fused with RRF and low-relevance hits are filtered; knowledge indexes are published by active version; long-term memory uses PostgreSQL as the source of truth, degrades to keywords on vector errors, and supports index rebuilds.
- **Execution control**: nested Agents share model-call, token, and time budgets; identical read-only tool calls are reused within a round; oversized evidence is explicitly marked as excerpts.
- **Reflection & evaluation**: evidence checks, consistency checks, limited re-analysis; Evaluation Center provides datasets, asynchronous batch evaluation, seven-dimension scoring, an independent LLM judge, reports, version comparison, and Markdown export.
- **Open interfaces (REST + MCP)**: REST API for the SDK / Dashboard; MCP Server exposes read-only diagnosis tools to other Agents.
- **Dashboard**: React Dashboard (Overview / Trace Explorer / Trace Detail / AI Diagnosis / Knowledge Base / Evaluation Center).
- **Multilingual Dashboard**: Simplified Chinese / English (US) / Japanese / Korean, switchable from the header and settings dialog, persisted locally, with Ant Design and Intl formatting kept in sync.

## Technical Highlights

- **Secure authentication**: API Keys are stored as sha256 hashes with `secrets.compare_digest` constant-time comparison; plaintext is never stored server-side (ADR-0007).
- **Non-intrusive instrumentation**: the SDK uses contextvars to attach parent/child Spans automatically, so business code needs zero changes to collect Trace / Span / Token data, reported asynchronously over HTTP (ADR-0006).
- **Single semantic source**: the MCP Server reuses the M1 LangChain tool implementations, so REST / MCP / internal tools return the same JSON semantics.
- **Human-in-the-loop**: the Memory Working graph uses LangGraph `interrupt` / `Command(resume)` for human confirmation at key nodes (ADR-0004).
- **Semantic memory**: Episodic → Semantic LLM consolidation (`distill` isolates the LLM injection point), semantic retrieval, and deduplication.
- **Traceable evidence**: Reflection checks evidence for every conclusion (`SUPPORTED / MISSING / CONTRADICTED / UNVERIFIABLE`).

## Directory Structure

```
agenttrace/
├── backend/            FastAPI app (agents / api / core / rag / memory / reflection / evaluation / repositories / models / schemas / tools)
│   └── alembic/        database migrations
├── sdk/agenttrace/     Python SDK (Tracer / Trace / Span / TraceCallbackHandler / HTTPExporter)
├── mcp_server/         MCP Server (read-only diagnosis tools)
├── frontend/           React Dashboard (Vite + AntD + ECharts, with i18n)
├── scripts/            demo scripts (seed / sdk_demo / mcp_client_demo / diagnose / memory / reflection / eval, etc.)
├── docs/               planning + progress + Evaluation Center docs
├── docker-compose.yml  one-command deployment
└── pyproject.toml      uv project config
```

## Quick Start (Local Development)

```bash
# 1. Install dependencies
uv sync

# 2. Configure environment variables (copy the example and fill in real keys)
cp .env.example .env

# 3. Start dependencies (PostgreSQL + Qdrant, via Docker)
docker compose up -d postgres qdrant

# 4. Run database migrations
uv run python -m alembic -c backend/alembic.ini upgrade head

# 5. (Optional) Seed demo data
uv run python scripts/seed_demo_data.py

# 6. Start the backend
uv run python -m uvicorn backend.app.main:app --reload

# 7. Import the standard evaluation set (after backend starts, in another terminal; idempotent)
curl -X POST -H "X-API-Key: $AGENTTRACE_API_KEY" \
  "http://localhost:8000/evaluation/datasets/seed-standard?project_id=$AGENTTRACE_PROJECT_ID"

# 8. Start the frontend Dashboard (in another terminal)
cd frontend && npm install && npm run dev
```

- Backend: http://localhost:8000 (OpenAPI docs at http://localhost:8000/docs)
- Frontend: http://localhost:5173

## Usage Guide

> Prerequisite: complete steps 1–5 of Quick Start above (services running, demo data seeded). AI Diagnosis and Knowledge Base require the corresponding API keys (see "Environment Variables").

### 1. Create a project and obtain an API Key

```bash
curl -X POST http://localhost:8000/projects \
  -H "Content-Type: application/json" \
  -d '{"name": "my-agent-project"}'
```

Response (`api_key` is returned only once; store it safely):

```json
{"project_id": "<uuid>", "name": "my-agent-project", "api_key": "agt_..."}
```

### 2. Collect Traces non-intrusively with the SDK

```python
from sdk.agenttrace import AgentTraceClient, Tracer, TraceCallbackHandler

client = AgentTraceClient(
    endpoint="http://localhost:8000",
    api_key="<api_key from the previous step>",
    project_id="<project_id from the previous step>",
)
tracer = Tracer(client)
handler = TraceCallbackHandler(tracer)

with tracer.trace("external Agent diagnosis") as trace:
    with tracer.span("agent_run", span_type="chain"):
        await agent.ainvoke(
            {"messages": [("user", "look up tr-demo-001 details")]},
            config={"callbacks": [handler]},
        )

await client.flush(trace)  # asynchronous report
```

Runnable example: `scripts/sdk_demo.py`.

### 3. View Traces in the Dashboard

Open http://localhost:5173 → **Trace Explorer**: select a project, enter the API Key, and click "Load Traces"; click a Trace ID to open details with spans / tokens / cost.

### 4. AI Diagnosis

```bash
# Single-Agent diagnosis (M1)
uv run python scripts/diagnose.py "look up trace tr-demo-001 details"

# Multi-Agent comprehensive diagnosis (M3)
uv run python scripts/diagnose_multi.py "comprehensively analyze the health of demo-project"
```

Or via the REST API:

```bash
curl -X POST 'http://localhost:8000/diagnose?project_id=<project_id>' \
  -H 'X-API-Key: <api_key returned when creating the project>' \
  -H "Content-Type: application/json" \
  -d '{"query": "analyze the trace with the highest failure rate", "use_retrieval": true, "reflect": true, "save_verified_memory": false, "max_reanalyses": 1}'
```

`project_id` is a query parameter and must match the API Key. The Dashboard uses the currently selected project's credentials, and local diagnosis history is isolated per project. If the execution budget is exhausted before a report can be returned, the API returns 429; if total elapsed time exceeds the limit, it returns 504.

### 5. Knowledge Base (RAG)

```bash
docker compose up -d qdrant
uv run python scripts/ingest_knowledge.py
```

Splits, embeds, and writes demo knowledge documents into Qdrant so later diagnoses can retrieve knowledge-augmented answers.

### 6. Expose Diagnosis Tools over MCP

```bash
# Start the MCP Server (stdio)
uv run python -m mcp_server.server

# MCP Client smoke test
uv run python scripts/mcp_client_demo.py
```

Exposes three read-only tools — `trace_query` / `span_query` / `cost_analysis` — over MCP to any MCP Client.

## Docker Compose Deployment

```bash
cp .env.example .env   # fill in real API keys
docker compose up -d --build
```

After startup:

| Service | Address |
|---|---|
| Dashboard | http://localhost:8080 |
| Backend API | http://localhost:8000 |
| PostgreSQL | localhost:5432 |
| Qdrant | http://localhost:6333 |

The backend container runs Alembic migrations automatically on startup; no manual table creation is needed.

## REST API

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/health` | None | Health check |
| GET | `/projects` | None | List projects |
| POST | `/projects` | None | Create a project (returns a one-time API Key) |
| POST | `/ingest/trace` | `X-API-Key` | SDK reports one Trace |
| GET | `/traces` | `X-API-Key` | List Traces in the project |
| GET | `/traces/{trace_id}` | `X-API-Key` | Trace detail (spans + token + cost) |
| GET | `/overview` | None | Global metrics aggregation |
| POST | `/diagnose` | `X-API-Key` | Project-scoped AI diagnosis; requires query param `project_id` |
| GET | `/knowledge` | None | List knowledge documents |
| GET | `/evaluation/dataset` | None | Compatible M6: in-memory standard set and metrics |
| GET | `/evaluation/dashboard` | `X-API-Key` + `project_id` | Evaluation Center overview |
| GET/POST | `/evaluation/datasets` | `X-API-Key` + `project_id` | List / create datasets |
| POST | `/evaluation/datasets/seed-standard` | `X-API-Key` + `project_id` | Import the standard evaluation set idempotently |
| GET/POST | `/evaluation/datasets/{id}/cases` | `X-API-Key` + `project_id` | List / add cases |
| POST | `/evaluation/datasets/{id}/import` | `X-API-Key` + `project_id` | Import cases from JSON/CSV |
| GET | `/evaluation/datasets/{id}/export` | `X-API-Key` + `project_id` | Export cases as JSON/CSV |
| POST | `/evaluation/tasks` | `X-API-Key` + `project_id` | Create an evaluation task |
| POST | `/evaluation/tasks/{id}/start` | `X-API-Key` + `project_id` | Start / pause / resume / cancel |
| GET | `/evaluation/tasks/{id}/report` | `X-API-Key` + `project_id` | Evaluation report |
| GET | `/evaluation/tasks/{id}/export` | `X-API-Key` + `project_id` | Download Markdown evaluation report |
| GET | `/evaluation/comparison` | `X-API-Key` + `project_id` | Version comparison (comparable only with the same dataset/weights) |
| GET | `/evaluation/trend` | `X-API-Key` + `project_id` | Historical overall score / latency / cost trend |

> The one-time plaintext API Key returned by `POST /projects` is used for SDK reporting, `/traces` queries, and `/diagnose`; the server stores only its hash.

> The table above lists **direct backend** (`http://localhost:8000`) paths, which the SDK uses by default. When the Dashboard accesses the backend same-origin via Vite / nginx, all paths carry an `/api` prefix (e.g. `/api/traces`, `/api/evaluation/dataset`), and the proxy strips the prefix to avoid conflicts with frontend routes `/traces` and `/evaluation`.

## SDK Usage

```python
from sdk.agenttrace import AgentTraceClient, Tracer, TraceCallbackHandler

client = AgentTraceClient(
    endpoint="http://localhost:8000", api_key="<API Key returned when creating the project>", project_id="<project_id>"
)
tracer = Tracer(client)
handler = TraceCallbackHandler(tracer)

with tracer.trace("external Agent diagnosis") as trace:
    with tracer.span("agent_run", span_type="chain"):
        await agent.ainvoke(
            {"messages": [("user", "look up tr-demo-001")]}, config={"callbacks": [handler]}
        )

await client.flush(trace)
```

Full example: `scripts/sdk_demo.py`.

## MCP Usage

Expose read-only diagnosis tools (`trace_query` / `span_query` / `cost_analysis`) over MCP:

```bash
# MCP Server (stdio, launched as a subprocess by MCP Clients)
uv run python -m mcp_server.server

# Official MCP Client smoke test (requires seeded demo data)
uv run python scripts/mcp_client_demo.py
```

The tools match the semantics of the M1 LangChain tools one-to-one and return the same JSON. See [mcp_server/README.md](mcp_server/README.md) for details.

## Testing & Code Quality

```bash
uv run ruff check                        # static checks (lint)
uv run pytest                            # unit + integration tests
uv run mypy                              # type checking
uv run pre-commit run --all-files        # pre-commit checks
```

| Item | Result |
|---|---|
| pytest | ✅ 162 passed (including diagnosis reliability and Agent workflow regressions) |
| ruff / ruff format | ✅ static and format checks passed |
| mypy | ✅ 0 errors (167 source files) |
| Frontend typecheck | ✅ `tsc --noEmit` passed |
| Frontend build | ✅ `npm run build` passed (per-page chunks + 3 vendor chunks) |
| Real evaluation | Historical results are in the test report; this round did not run real LLM, Embedding, or external Qdrant verification, so historical scores cannot be used to infer current architecture gains |
| Evaluation gate | ✅ `scripts/eval_ci.py` supports `--tags smoke` / `--rerun-failed`, outputs JSON + Markdown, and exits based on thresholds |

Detailed Evaluation Center test report: [docs/14-Evaluation-Center/TEST_REPORT.md](docs/14-Evaluation-Center/TEST_REPORT.md).

### Verification of configuration and isolation changes (2026-12-15)

- Ruff, backend MyPy, frontend TypeScript, and production build passed; 4 regression tests covering configuration directories, parameter validation, and runtime parameter passing passed.
- The 162 tests in the table above are historical full-suite results. Database integration tests in this round were not completed because the local PostgreSQL refused connections; no real-model evaluation was run.
- Before upgrading, run `uv run alembic upgrade head` to apply the dataset project ownership migration. Legacy datasets linked to a single project are automatically assigned to that project; datasets shared by multiple projects or unlinked require administrator confirmation before migration.
- Creating and starting evaluations after manual configuration is supported; automatically applying diagnosis suggestions, auto-deployment, and rollback are not yet implemented.

### Architecture Ablation Evaluation

Evaluates fixed workflow, ReAct, Planning, Multi-Agent, RAG/Memory pipeline, and Reflection pipeline in interleaved repeated runs, recording paired metric differences, tokens, cost, latency, applicable sample counts, and input/implementation fingerprints.

```bash
# By default only generates a plan and does not call models
uv run python scripts/eval_ablation.py --project demo-project --tags smoke --limit 4 --repeats 3 --seed 42

# Requires database, Qdrant, demo data, and model credentials; incurs real model cost
uv run python scripts/eval_ablation.py --project demo-project --tags smoke --limit 4 --repeats 3 --seed 42 --execute --output-dir artifacts/ablation/run-001
```

Evaluation Center APIs use `X-API-Key` and `project_id` for project authentication and data isolation; the standard evaluation set is copied independently per project. Failure reason reports keep the original text and add stable reason categories. Tests use an isolated `agenttrace_test` PostgreSQL database. Evaluation background tasks still run in a single process; a service restart marks in-flight tasks as interrupted, and they re-run from the beginning when started again.

## Environment Variables

See [.env.example](.env.example). Key variables:

- `DEEPSEEK_API_KEY` / `DEEPSEEK_BASE_URL` / `DEEPSEEK_MODEL` — diagnosis LLM
- `SILICONFLOW_API_KEY` / `SILICONFLOW_EMBEDDING_MODEL` — embedding (RAG)
- `POSTGRES_*` — database connection
- `QDRANT_URL` — vector database
- `MAX_MODEL_CALLS` / `MAX_DIAGNOSIS_TOKENS` / `MODEL_MAX_OUTPUT_TOKENS` — per-request model call and token budgets; when a provider omits usage, the application estimates it, so this is not an exact billing cap
- `MODEL_TIMEOUT_SECONDS` / `MODEL_MAX_RETRIES` / `MAX_EXECUTION_SECONDS` / `MAX_REFLECTION_ROUNDS` — model timeout, retries, total elapsed time, and reflection round limits
- `EVALUATION_JUDGE_MODEL` — evaluation judge model (defaults to `deepseek-chat`, decoupled from the Agent)
- `EVALUATION_JUDGE_API_KEY` / `EVALUATION_JUDGE_BASE_URL` — optional independent judge provider; falls back to DeepSeek when empty
- `EVALUATION_INPUT_PRICE_PER_MTOK` / `EVALUATION_OUTPUT_PRICE_PER_MTOK` — cost estimation prices (USD / 1M tokens)

## Documentation

- Project planning: [docs/00-项目规划/](docs/00-项目规划/)
- Development status: [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md)
- Diagnosis reliability: [docs/15-诊断可靠性改进.md](docs/15-诊断可靠性改进.md)
- Agent workflow & ablation: [docs/16-Agent流程优化与消融评测.md](docs/16-Agent流程优化与消融评测.md)
- Evaluation Center: [Architecture](docs/14-Evaluation-Center/README.md) · [Learning guide](docs/14-Evaluation-Center/LEARNING.md) · [Database](docs/14-Evaluation-Center/DATABASE.md) · [API](docs/14-Evaluation-Center/API.md) · [Test report](docs/14-Evaluation-Center/TEST_REPORT.md)

## License

[MIT](LICENSE) © 2026 LIHANYU
