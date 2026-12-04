"""统一诊断、预算、检索发布和规划依赖的故障回归；隔离外部模型。"""

from __future__ import annotations

import asyncio
import json
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.tools import StructuredTool

from backend.app.agents import PlanningAgent
from backend.app.core.execution import (
    BudgetExceeded,
    ExecutionBudget,
    budget_callback,
    current_budget,
    execution_scope,
)
from backend.app.evaluation.ablation import VARIANTS, schedule, source_fingerprint, summarize
from backend.app.memory.manager import MemoryManager
from backend.app.models import KnowledgeDocument
from backend.app.rag import KnowledgeIngestor, KnowledgeRetriever
from backend.app.reflection.reflector import Reflector
from backend.app.repositories import KnowledgeDocumentRepository
from backend.app.repositories.memory_record_repository import MemoryRecordRepository
from backend.app.schemas.diagnostics import DiagnoseRequest
from backend.app.schemas.memory import MemoryType
from backend.app.schemas.multi_agent import AnalysisResult, SupervisorResult
from backend.app.schemas.planning import ExecutionPlan, Intent, PlanStep, TaskType
from backend.app.schemas.reflection import EvidenceStatus
from backend.app.services.diagnosis_service import DiagnosisService
from backend.app.tools import ToolRegistry
from backend.app.tools.runtime import prepare_tools
from backend.tests._fakes import FakeEmbedding, make_in_memory_store
from backend.tests.test_planning import FakePlanningLLM


async def test_model_callback_stops_calls_and_frees_reservations():
    model = FakeListChatModel(responses=["ok"], callbacks=[budget_callback])
    budget = ExecutionBudget(1, 20000, 100)
    token = current_budget.set(budget)
    try:
        assert (await model.ainvoke("hello")).content == "ok"
        with pytest.raises(BudgetExceeded):
            await model.ainvoke("again")
        assert budget.calls == 1 and budget.reserved == 0 and budget.tokens > 0
    finally:
        current_budget.reset(token)


async def test_nested_scope_and_cancellation_do_not_leak_budget():
    async def run_one():
        async with execution_scope() as outer:
            async with execution_scope() as inner:
                assert inner is outer
                await asyncio.sleep(0)
            return outer

    first, second = await asyncio.gather(run_one(), run_one())
    assert first is not second
    assert current_budget.get() is None


async def test_total_deadline_expires_and_resets_scope(monkeypatch):
    monkeypatch.setattr(
        "backend.app.core.execution.get_settings",
        lambda: SimpleNamespace(
            max_model_calls=10,
            max_diagnosis_tokens=60000,
            model_max_output_tokens=100,
            max_execution_seconds=0.01,
        ),
    )
    with pytest.raises(TimeoutError):
        async with execution_scope():
            await asyncio.Event().wait()
    assert current_budget.get() is None

    entered = asyncio.Event()

    async def cancelled():
        async with execution_scope():
            entered.set()
            await asyncio.Event().wait()

    task = asyncio.create_task(cancelled())
    await entered.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert current_budget.get() is None


def test_parallel_token_reservations_prevent_oversubscription():
    budget = ExecutionBudget(10, 6000, 100)
    budget.start("first", "evidence")
    budget.start("second", "evidence")
    with pytest.raises(BudgetExceeded):
        budget.start("third", "evidence")
    budget.finish("first", SimpleNamespace(llm_output={"token_usage": {"total_tokens": 20}}))
    budget.finish("first")
    assert budget.tokens == 20
    budget.start("third", "evidence")


async def test_request_cache_coalesces_parallel_reads_but_not_failures():
    calls = 0

    async def fetch(value: str):
        nonlocal calls
        calls += 1
        await asyncio.sleep(0)
        return json.dumps({"error": "retry"} if value == "bad" else {"value": value})

    original = StructuredTool.from_function(coroutine=fetch, name="read", description="read")
    wrapped = prepare_tools([original])[0]
    outputs = await asyncio.gather(*(wrapped.ainvoke({"value": "ok"}) for _ in range(6)))
    assert len(set(outputs)) == 1 and calls == 1
    await wrapped.ainvoke({"value": "bad"})
    await wrapped.ainvoke({"value": "bad"})
    assert calls == 3
    await prepare_tools([original])[0].ainvoke({"value": "ok"})
    assert calls == 4


async def test_project_bound_cost_keeps_trace_granularity(seeded, session_factory):
    tools = prepare_tools(
        ToolRegistry(session_factory).build_all(),
        session_factory=session_factory,
        project_id=uuid.UUID(seeded["project_id"]),
    )
    cost = next(tool for tool in tools if tool.name == "cost_analysis")
    trace = json.loads(await cost.ainvoke({"trace_id": seeded["trace_id"]}))
    project = json.loads(await cost.ainvoke({}))
    assert trace["cost"]["total_tokens"] == 200
    assert project["cost"]["total_tokens"] == 650


async def test_pipeline_passes_retrieval_and_feedback_without_changing_query(
    seeded,
    session_factory,
    monkeypatch,
):
    contexts = []
    queries = []

    class Diagnoser:
        def __init__(self, llm, tools):
            pass

        async def arun(self, query, *, context):
            queries.append(query)
            contexts.append(dict(context))
            return SupervisorResult(
                query=query,
                task_type="error_analysis",
                assigned_roles=["error"],
                analysis_results=[
                    AnalysisResult(role="error", summary="存在超时", data={"error": "timeout"})
                ],
                final_report="存在超时",
            )

    async def retrieval(query: str, project_id: str | None = None, top_k: int = 4):
        return json.dumps({"hits": [{"text": "timeout", "memory_id": "m1"}]})

    tools = [
        StructuredTool.from_function(coroutine=retrieval, name=name, description=name)
        for name in ("knowledge_search", "memory_search")
    ]
    judges = 0

    async def judge(claim, evidence):
        nonlocal judges
        judges += 1
        return EvidenceStatus.MISSING if judges <= 2 else EvidenceStatus.SUPPORTED

    monkeypatch.setattr("backend.app.services.diagnosis_service.MultiAgentOrchestrator", Diagnoser)
    service = DiagnosisService(None, tools, session_factory, reflector=Reflector(judge=judge))
    result = await service.diagnose(
        DiagnoseRequest(query="分析超时"), uuid.UUID(seeded["project_id"])
    )
    assert queries == ["分析超时", "分析超时"]
    assert "reflection_feedback" not in contexts[0]
    assert "reflection_feedback" in contexts[1]
    assert contexts[1]["knowledge_search"]["hits"]
    assert contexts[1]["memory_search"]["hits"]
    assert result.reflection["verified"] is True
    assert result.reflection["iteration"] == 1


async def test_keyword_search_covers_old_documents_and_late_chunks(session_factory):
    async with session_factory() as session:
        session.add(
            KnowledgeDocument(
                document_id="old",
                title="manual",
                source="test",
                content="unrelated " * 300 + "\n\nupstream timeout recovery",
            )
        )
        await session.commit()
        session.add_all(
            [
                KnowledgeDocument(
                    document_id=f"new-{i}", title="noise", source="test", content="nothing relevant"
                )
                for i in range(205)
            ]
        )
        await session.commit()
    retriever = KnowledgeRetriever(None, None, session_factory=session_factory)
    hits = await retriever.retrieve("upstream timeout")
    assert hits and hits[0].document_id == "old"
    assert "upstream timeout recovery" in hits[0].text
    assert hits[0].chunk_index > 0
    assert retriever.last_mode == "keyword_fallback"
    assert await retriever.retrieve("zxqvnotpresent") == []
    assert retriever.last_mode == "no_evidence"


async def test_failed_vector_publication_keeps_previous_document(session_factory):
    store = await make_in_memory_store()
    ingestor = KnowledgeIngestor(session_factory, FakeEmbedding(), store)
    await ingestor.ingest_document(
        document_id="doc", title="old", source="test", content="old timeout"
    )
    original_upsert = store.upsert

    async def partial_failure(points):
        await original_upsert(points)
        raise RuntimeError("partial vector outage")

    store.upsert = partial_failure
    with pytest.raises(RuntimeError):
        await ingestor.ingest_document(
            document_id="doc", title="new", source="test", content="new timeout"
        )
    async with session_factory() as session:
        doc = await KnowledgeDocumentRepository(session).get_by_document_id("doc")
        assert doc.title == "old"
    retriever = KnowledgeRetriever(FakeEmbedding(), store, session_factory=session_factory)
    hits = await retriever.retrieve("new timeout")
    assert hits and all(hit.title == "old" for hit in hits)
    store.upsert = original_upsert
    await store.close()


async def test_hybrid_merges_same_chunk_and_rejects_low_vector_score(session_factory):
    store = await make_in_memory_store()
    await KnowledgeIngestor(session_factory, FakeEmbedding(), store).ingest_document(
        document_id="doc", title="timeout", source="test", content="timeout"
    )
    retriever = KnowledgeRetriever(FakeEmbedding(), store, session_factory=session_factory)
    hits = await retriever.retrieve("timeout")
    assert len(hits) == 1 and retriever.last_mode == "hybrid_rrf"
    assert hits[0].score == pytest.approx(2 / 61)
    store.search = AsyncMock(return_value=[{"id": "bad", "payload": {}, "score": 0.01}])
    assert await retriever.retrieve("unrelatedmissingword") == []
    await store.close()


async def test_memory_index_outage_keeps_database_and_can_repair(session_factory, seeded):
    store = await make_in_memory_store(collection="memory_repair")
    original_upsert = store.upsert
    store.upsert = AsyncMock(side_effect=RuntimeError("index offline"))
    manager = MemoryManager(session_factory, embedding=FakeEmbedding(), vector_index=store)
    result = await manager.record(seeded["project_id"], MemoryType.EPISODIC, "upstream timeout")
    async with session_factory() as session:
        record = await MemoryRecordRepository(session).get_by_memory_id(result.memory_id)
        assert record.metadata_["_index_state"] == "pending"
    assert (await manager.recall(seeded["project_id"], "timeout")).hits
    store.upsert = original_upsert
    assert await manager.reindex(seeded["project_id"]) == 1
    assert (await manager.recall(seeded["project_id"], "upstream timeout")).hits
    await store.close()


async def test_planning_uses_successful_step_output_as_next_argument(seeded, session_factory):
    plan = ExecutionPlan(
        task_type=TaskType.TRACE_ANALYSIS,
        summary="先查列表再查详情",
        steps=[
            PlanStep(
                step_id=1,
                description="list",
                tool_name="trace_query",
                tool_args={"project_id": seeded["project_id"]},
            ),
            PlanStep(
                step_id=2,
                description="spans",
                tool_name="span_query",
                tool_args={"trace_id": {"$ref": "1.traces.0.trace_id"}},
            ),
        ],
    )
    fake = FakePlanningLLM(Intent(task_type=TaskType.TRACE_ANALYSIS), [plan], "done")
    result = await PlanningAgent(fake, ToolRegistry(session_factory).build_all()).arun("查最近一条")
    assert all(step.ok for step in result.step_results)
    expected = json.loads(result.step_results[0].output)["traces"][0]["trace_id"]
    assert result.step_results[1].tool_args["trace_id"] == expected


async def test_failed_dependency_stops_remaining_steps_when_replans_exhausted():
    calls = AsyncMock(return_value='{"ok": true}')

    async def safe():
        return await calls()

    tool = StructuredTool.from_function(coroutine=safe, name="safe", description="safe")
    plan = ExecutionPlan(
        task_type=TaskType.TRACE_ANALYSIS,
        summary="bad dependency",
        steps=[
            PlanStep(step_id=1, description="bad", tool_name="missing"),
            PlanStep(step_id=2, description="must not run", tool_name="safe"),
        ],
    )
    fake = FakePlanningLLM(Intent(task_type=TaskType.TRACE_ANALYSIS), [plan], "partial")
    result = await PlanningAgent(fake, [tool], max_replan=0).arun("diagnose")
    assert len(result.step_results) == 1 and not result.step_results[0].ok
    calls.assert_not_called()


async def test_ablation_source_hash_detects_input_changes(session_factory, seeded):
    project_id = uuid.UUID(seeded["project_id"])
    first = await source_fingerprint(session_factory, project_id)
    assert await source_fingerprint(session_factory, project_id) == first
    await MemoryManager(session_factory).record(project_id, MemoryType.EPISODIC, "new evidence")
    assert await source_fingerprint(session_factory, project_id) != first


def test_ablation_schedule_balances_variants_and_reports_na_coverage():
    jobs = schedule(["case1", "case2"], 3, 42)
    assert jobs == schedule(["case1", "case2"], 3, 42)
    assert len(jobs) == 2 * 3 * len(VARIANTS)
    assert len(set(jobs)) == len(jobs)
    rows = [
        {
            "variant": "workflow",
            "duration_ms": n,
            "error": None,
            "usage": {"total_tokens": 10, "llm_calls": 1, "cost": None},
            "metrics": {"fact_coverage": {"score": score}},
        }
        for n, score in [(100, 100), (200, None), (300, 0)]
    ]
    stats = summarize(rows)["workflow"]
    assert stats["p95_latency_ms"] == 300
    assert stats["metrics"]["fact_coverage"]["mean"] == 50
    assert stats["metrics"]["fact_coverage"]["applicable"] == 2
    assert stats["mean_cost"] is None


@pytest.fixture
def pipeline_stub(monkeypatch):
    class Diagnoser:
        def __init__(self, llm, tools):
            pass

        async def arun(self, query, *, context):
            return SupervisorResult(
                query=query,
                task_type="trace_analysis",
                assigned_roles=["trace"],
                analysis_results=[
                    AnalysisResult(
                        role="trace",
                        summary="存在超时",
                        data={"trace_id": "tr-test-001", "error": "timeout"},
                        evidence_ids=["trace_id:tr-test-001"],
                    )
                ],
                final_report="存在超时",
            )

    monkeypatch.setattr("backend.app.services.diagnosis_service.MultiAgentOrchestrator", Diagnoser)


@pytest.mark.parametrize("remember", [False, True])
async def test_only_explicitly_requested_verified_report_is_remembered(
    seeded,
    session_factory,
    pipeline_stub,
    remember,
):
    async def supported(claim, evidence):
        return EvidenceStatus.SUPPORTED

    service = DiagnosisService(None, [], session_factory, reflector=Reflector(judge=supported))
    result = await service.diagnose(
        DiagnoseRequest(
            query="分析超时",
            use_retrieval=False,
            save_verified_memory=remember,
        ),
        uuid.UUID(seeded["project_id"]),
    )
    hits = (await MemoryManager(session_factory).recall(seeded["project_id"], "超时")).hits
    assert bool(hits) is remember
    assert result.reflection["verified"] is True
    if remember:
        assert result.reflection["saved_memory_id"] == hits[0].memory_id


@pytest.mark.parametrize(
    "status", [EvidenceStatus.MISSING, EvidenceStatus.CONTRADICTED, EvidenceStatus.UNVERIFIABLE]
)
async def test_unresolved_report_is_never_remembered(
    seeded,
    session_factory,
    pipeline_stub,
    status,
):
    async def unsupported(claim, evidence):
        return status

    result = await DiagnosisService(
        None, [], session_factory, reflector=Reflector(judge=unsupported)
    ).diagnose(
        DiagnoseRequest(
            query="分析超时",
            use_retrieval=False,
            save_verified_memory=True,
            max_reanalyses=0,
        ),
        uuid.UUID(seeded["project_id"]),
    )
    assert result.reflection["verified"] is False
    assert not (await MemoryManager(session_factory).recall(seeded["project_id"], "超时")).hits
    assert any("未保存" in warning for warning in result.warnings)


async def test_reflection_budget_exhaustion_preserves_completed_report(
    seeded,
    session_factory,
    pipeline_stub,
):
    async def exhausted(claim, evidence):
        raise BudgetExceeded("limit")

    result = await DiagnosisService(
        None, [], session_factory, reflector=Reflector(judge=exhausted)
    ).diagnose(
        DiagnoseRequest(
            query="分析超时",
            use_retrieval=False,
        ),
        uuid.UUID(seeded["project_id"]),
    )
    assert result.final_report == "存在超时" and result.reflection is None
    assert any("预算" in warning for warning in result.warnings)


async def test_stale_memory_vector_cannot_return_old_content(session_factory, seeded):
    store = await make_in_memory_store(collection="stale_memory")
    manager = MemoryManager(session_factory, embedding=FakeEmbedding(), vector_index=store)
    saved = await manager.record(seeded["project_id"], MemoryType.EPISODIC, "oldword")
    async with session_factory() as session:
        record = await MemoryRecordRepository(session).get_by_memory_id(saved.memory_id)
        record.content = "newword"
        await session.commit()
    assert not (await manager.recall(seeded["project_id"], "oldword")).hits
    await store.close()


async def test_replan_contains_successful_outputs_and_real_tool_schema():
    prompts = []
    plan = ExecutionPlan(
        task_type=TaskType.TRACE_ANALYSIS,
        summary="plan",
        steps=[
            PlanStep(step_id=1, description="fetch", tool_name="fetch"),
            PlanStep(step_id=2, description="fail", tool_name="unknown"),
        ],
    )
    recovered = ExecutionPlan(task_type=TaskType.TRACE_ANALYSIS, summary="recovered", steps=[])

    class CaptureLLM(FakePlanningLLM):
        def with_structured_output(self, schema, **kwargs):
            runnable = super().with_structured_output(schema, **kwargs)
            if schema is not ExecutionPlan:
                return runnable

            class Capture:
                async def ainvoke(self, prompt):
                    prompts.append(prompt)
                    return await runnable.ainvoke(prompt)

            return Capture()

    async def fetch():
        return '{"trace_id":"real-trace"}'

    tool = StructuredTool.from_function(
        coroutine=fetch, name="fetch", description="real schema tool"
    )
    fake = CaptureLLM(Intent(task_type=TaskType.TRACE_ANALYSIS), [plan, recovered], "done")
    result = await PlanningAgent(fake, [tool], max_replan=1).arun("diagnose")
    assert result.replan_count == 1
    assert "real schema tool" in prompts[0]
    assert "real-trace" in prompts[1]
    assert "remaining_steps" in prompts[1] and "unknown" in prompts[1]
