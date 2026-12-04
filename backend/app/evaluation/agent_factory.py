"""评测运行时装配：按 Agent 类型构建真实 Agent，并归一化执行证据。

被测 Agent 复用现有 ``DiagnoseAgent`` / ``PlanningAgent`` / ``MultiAgentOrchestrator``，
不复制它们的业务逻辑；评测器只负责传入扣过回调的 LLM 与带取证的工具包装。
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.tools import BaseTool
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ..agents import DiagnoseAgent, MultiAgentOrchestrator, PlanningAgent
from ..agents.workflow_agent import WorkflowDiagnoser
from ..core.embedding import get_embedding
from ..core.execution import execution_scope
from ..core.llm import get_llm
from ..memory.manager import MemoryManager
from ..rag.retriever import KnowledgeRetriever
from ..rag.vector_store import QdrantVectorStore
from ..schemas.diagnostics import DiagnoseRequest
from ..schemas.evaluation_center import (
    AgentKind,
    EvaluationTaskRead,
    ExecutionEvidence,
    TokenUsageEvidence,
    ToolCallEvidence,
)
from ..services.diagnosis_service import DiagnosisService
from ..tools import ToolRegistry
from ..tools.knowledge_tools import build_knowledge_search_tool
from ..tools.memory_tools import build_memory_search_tool
from ..tools.runtime import prepare_tools
from .instrumentation import UsageCollector, instrument_tool


@dataclass
class TaskRuntime:
    """一个评测任务的复用运行时：Agent + 取证收集器。"""

    agent: Any
    llm: BaseChatModel
    tools: list[BaseTool]
    collector: UsageCollector
    warnings: list[str] = field(default_factory=list)
    resources: list[Any] = field(default_factory=list)

    async def close(self) -> None:
        for resource in self.resources:
            await resource.close()


class _PipelineAdapter:
    def __init__(self, service: DiagnosisService, project_id, config) -> None:
        self._service = service
        self._project_id = project_id
        self._config = config

    async def arun(self, query: str):
        return await self._service.diagnose(
            DiagnoseRequest(
                query=query,
                reflect=bool(self._config.get("reflect", True)),
                use_retrieval=bool(self._config.get("use_retrieval", True)),
                max_reanalyses=int(self._config.get("max_reanalyses", 1)),
            ),
            self._project_id,
        )


def build_agent(
    agent_kind: str,
    llm: BaseChatModel,
    tools: list[BaseTool],
    config: dict | None = None,
) -> Any:
    """按任务配置构建真实 Agent。"""
    cfg = config or {}
    if cfg.get("fixed_workflow"):
        return WorkflowDiagnoser(llm, tools, str(cfg["project_id"]))
    if agent_kind == AgentKind.REACT.value:
        return DiagnoseAgent(llm, tools, system_prompt=cfg.get("system_prompt"))
    if agent_kind == AgentKind.PLANNING.value:
        return PlanningAgent(llm, tools, max_replan=int(cfg.get("max_replan", 3)))
    if agent_kind == AgentKind.MULTI_AGENT.value:
        return MultiAgentOrchestrator(llm, tools)
    raise ValueError(f"未知 Agent 类型：{agent_kind}")


def _build_optional_tools(
    tool_names: list[str],
    *,
    project_id: str,
    session_factory: async_sessionmaker[AsyncSession],
    warnings: list[str],
    resources: list[Any] | None = None,
) -> list[BaseTool]:
    tools: list[BaseTool] = []
    registry_tools = {t.name: t for t in ToolRegistry(session_factory).build_all()}
    for name in ("trace_query", "span_query", "cost_analysis"):
        if name in tool_names and name in registry_tools:
            tools.append(registry_tools[name])

    if "knowledge_search" in tool_names:
        try:
            store = None
            embeddings = None
            try:
                embeddings = get_embedding()
                store = QdrantVectorStore.from_settings()
                if resources is not None:
                    resources.append(store)
            except Exception:
                warnings.append("向量检索未配置，将使用 PG 关键词检索")
            retriever = KnowledgeRetriever(
                embeddings,
                store,
                # embedding 不可用时回落到 PostgreSQL 真实文档的关键词检索
                session_factory=session_factory,
            )
            tools.append(build_knowledge_search_tool(retriever))
        except Exception as exc:  # 外部依赖不可用不应阻断整个任务
            warnings.append(f"knowledge_search 工具不可用，RAG 维度将标记为 N/A：{exc}")

    if "memory_search" in tool_names:
        try:
            # 评测使用关键词记忆召回：确定、可复现，不依赖外部 embedding 服务；
            # 生产 MemoryManager 仍支持语义检索与去重。
            manager = MemoryManager(session_factory)
            tools.append(build_memory_search_tool(manager, default_project_id=project_id))
        except Exception as exc:
            warnings.append(f"memory_search 工具不可用，Memory 维度将标记为 N/A：{exc}")
    return tools


def build_task_runtime(
    task: EvaluationTaskRead,
    *,
    session_factory: async_sessionmaker[AsyncSession],
    collector: UsageCollector,
) -> TaskRuntime:
    """为一个任务构建 Agent 运行时；工具只构建一次，收集器按用例 reset。"""
    warnings: list[str] = []
    resources: list[Any] = []
    llm = get_llm(model=task.agent_model, callbacks=[collector])
    tools = _build_optional_tools(
        list(task.tool_names),
        project_id=str(task.project_id),
        session_factory=session_factory,
        warnings=warnings,
        resources=resources,
    )
    # 缓存与范围约束在取证包装之外，重复取数不会计为第二次真实 DB 调用。
    instrumented = [instrument_tool(tool, collector) for tool in tools]
    config = {**task.agent_config, "project_id": str(task.project_id)}
    agent: Any
    if config.get("pipeline"):
        agent = _PipelineAdapter(
            DiagnosisService(llm, instrumented, session_factory), task.project_id, config
        )
    else:
        agent = _ScopedAgent(task.agent_kind, llm, instrumented, config, session_factory)
    return TaskRuntime(
        agent=agent,
        llm=llm,
        tools=instrumented,
        collector=collector,
        warnings=warnings,
        resources=resources,
    )


class _ScopedAgent:
    def __init__(self, kind, llm, tools, config, factory) -> None:
        self._kind, self._llm, self._tools = kind, llm, tools
        self._config, self._factory = config, factory

    async def arun(self, query: str):
        tools = prepare_tools(
            self._tools,
            session_factory=self._factory,
            project_id=uuid.UUID(self._config["project_id"]),
        )
        agent = build_agent(self._kind, self._llm, tools, self._config)
        return await agent.arun(query)


def _parse_tool_output(record) -> Any:
    raw = record.output_raw if record.output_raw is not None else record.output
    if isinstance(raw, (dict, list)):
        return raw
    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return None
    return None


def _collect_hits(records) -> tuple[list[dict], list[dict]]:
    knowledge: list[dict] = []
    memory: list[dict] = []
    for record in records:
        payload = _parse_tool_output(record)
        if not isinstance(payload, dict):
            continue
        hits = payload.get("hits")
        if not isinstance(hits, list):
            continue
        if record.tool_name == "knowledge_search":
            knowledge.extend(item for item in hits if isinstance(item, dict))
        elif record.tool_name == "memory_search":
            memory.extend(item for item in hits if isinstance(item, dict))
    return knowledge, memory


def normalize_evidence(
    *,
    agent_kind: str,
    result: Any,
    collector: UsageCollector,
    duration_ms: int,
) -> ExecutionEvidence:
    """把三种 Agent 的不同返回结构归一化成同一份执行证据。"""
    tool_calls = [
        ToolCallEvidence(
            tool_name=record.tool_name,
            args=record.args,
            output=record.output,
            ok=record.ok,
            error=record.error,
            duration_ms=record.duration_ms,
            started_at=record.started_at,
        )
        for record in collector.tool_calls
    ]
    knowledge_hits, memory_hits = _collect_hits(collector.tool_calls)
    usage = collector.usage_summary()
    usage_evidence = TokenUsageEvidence(
        model_name=str(usage.get("model_name") or ""),
        prompt_tokens=int(usage.get("prompt_tokens", 0) or 0),
        completion_tokens=int(usage.get("completion_tokens", 0) or 0),
        total_tokens=int(usage.get("total_tokens", 0) or 0),
        cost=usage.get("cost"),
    )

    answer = ""
    task_type: str | None = None
    plan_steps: list[dict] = []
    executed_steps: list[dict] = []
    replan_count = 0
    execution_error: str | None = None
    raw = result.model_dump(mode="json") if hasattr(result, "model_dump") else {}

    if agent_kind == AgentKind.PLANNING.value:
        answer = str(getattr(result, "final_report", "") or "")
        task_type = getattr(result, "task_type", None)
        plan = getattr(result, "plan", None)
        if plan is not None and getattr(plan, "steps", None):
            plan_steps = [step.model_dump(mode="json") for step in plan.steps]
        executed_steps = [
            step.model_dump(mode="json") for step in getattr(result, "step_results", [])
        ]
        replan_count = int(getattr(result, "replan_count", 0) or 0)
    elif agent_kind == AgentKind.MULTI_AGENT.value:
        answer = str(getattr(result, "final_report", "") or "")
        task_type = getattr(result, "task_type", None)
        roles = list(getattr(result, "assigned_roles", []) or [])
        plan_steps = [
            {"step_id": index + 1, "role": role, "description": f"调度 {role} 分析"}
            for index, role in enumerate(roles)
        ]
        executed_steps = [
            {
                "role": item.role,
                "summary": item.summary,
                "error": item.error,
            }
            for item in getattr(result, "analysis_results", [])
        ]
        failures = [step for step in executed_steps if step["error"]]
        if failures:
            execution_error = "部分分析失败：" + "；".join(
                f"{step['role']}: {step['error']}" for step in failures
            )
    else:
        answer = str(getattr(result, "answer", "") or "")
        task_type = None

    return ExecutionEvidence(
        answer=answer,
        task_type=task_type,
        tool_calls=tool_calls,
        plan_steps=plan_steps,
        executed_steps=executed_steps,
        replan_count=replan_count,
        knowledge_hits=knowledge_hits,
        memory_hits=memory_hits,
        usage=usage_evidence.model_dump(),
        duration_ms=duration_ms,
        error=execution_error,
        raw=raw,
    )


async def run_agent(
    runtime: TaskRuntime,
    *,
    agent_kind: str,
    query: str,
) -> ExecutionEvidence:
    """执行一次 Agent 并返回标准化证据；异常由调用方处理。"""
    started = datetime.now(UTC)
    t0 = time.perf_counter()
    async with execution_scope():
        result = await runtime.agent.arun(query)
    duration_ms = int((time.perf_counter() - t0) * 1000)
    evidence = normalize_evidence(
        agent_kind=agent_kind,
        result=result,
        collector=runtime.collector,
        duration_ms=duration_ms,
    )
    evidence.raw.setdefault("started_at", started.isoformat())
    return evidence
