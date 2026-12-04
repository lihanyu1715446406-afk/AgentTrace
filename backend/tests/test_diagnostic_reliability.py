"""诊断失败隔离与评测可比性的回归测试，不依赖外部模型。"""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from langchain_core.tools import StructuredTool

from backend.app.agents import MultiAgentOrchestrator
from backend.app.agents.multi_agent.analyzers import CostAnalyzer
from backend.app.evaluation.agent_factory import normalize_evidence
from backend.app.evaluation.comparability import (
    SCORING_VERSION,
    dataset_fingerprint,
    scoring_fingerprint,
)
from backend.app.evaluation.instrumentation import UsageCollector
from backend.app.evaluation.metrics import compute_case_metrics
from backend.app.schemas.evaluation_center import ExecutionEvidence
from backend.app.schemas.multi_agent import (
    AnalysisDraft,
    AnalysisResult,
    AnalyzerRole,
    SupervisorDecision,
    SupervisorResult,
)
from backend.app.schemas.planning import Intent, TaskType
from backend.app.services.evaluation_task_service import EvaluationTaskService
from backend.tests.test_multi_agent import FakeMultiLLM


def _model():
    return FakeMultiLLM(
        Intent(task_type=TaskType.TRACE_ANALYSIS, trace_id="test-trace"),
        SupervisorDecision(assigned_roles=[AnalyzerRole.TRACE, AnalyzerRole.COST]),
        [AnalysisDraft(summary="Trace 已取证", findings=["有 1 个 Span"])],
        "综合分析结果。",
    )


@pytest.mark.parametrize("failure", ["exception", "json_error", "invalid_json"])
async def test_one_failed_analyzer_keeps_successful_results(failure):
    async def trace_query(trace_id: str):
        return json.dumps({"trace": {"trace_id": trace_id}})

    async def span_query(trace_id: str):
        return json.dumps({"spans": [{"span_id": "s1"}]})

    async def cost_analysis(trace_id: str):
        if failure == "exception":
            raise RuntimeError("cost unavailable")
        if failure == "json_error":
            return json.dumps({"error": "cost unavailable"})
        return "not JSON"

    tools = [
        StructuredTool.from_function(name=fn.__name__, description=fn.__name__, coroutine=fn)
        for fn in (trace_query, span_query, cost_analysis)
    ]
    result = await MultiAgentOrchestrator(_model(), tools).arun("分析 Trace 和成本")
    by_role = {analysis.role: analysis for analysis in result.analysis_results}
    assert by_role["trace"].error is None
    assert by_role["trace"].data["spans"] == [{"span_id": "s1"}]
    assert by_role["cost"].error
    assert by_role["cost"].findings == []
    assert "诊断完整性" in result.final_report
    assert "cost" in result.final_report


async def test_analyzer_timeout_returns_failure_and_cancels_tool():
    cancelled = asyncio.Event()

    async def cost_analysis(trace_id: str):
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()

    tool = StructuredTool.from_function(
        name="cost_analysis", description="cost", coroutine=cost_analysis
    )
    analyzer = CostAnalyzer(_model(), [tool], timeout_seconds=0.02)
    state = {"user_query": "成本", "intent": Intent(task_type=TaskType.COST_ANALYSIS, trace_id="t")}
    result = (await analyzer(state))["analysis_results"][0]
    assert result.error and "时限" in result.error
    assert cancelled.is_set()


async def test_analyzer_does_not_swallow_external_cancellation():
    async def cost_analysis(trace_id: str):
        raise asyncio.CancelledError

    tool = StructuredTool.from_function(
        name="cost_analysis", description="cost", coroutine=cost_analysis
    )
    analyzer = CostAnalyzer(_model(), [tool])
    with pytest.raises(asyncio.CancelledError):
        await analyzer(
            {"user_query": "成本", "intent": Intent(task_type=TaskType.COST_ANALYSIS, trace_id="t")}
        )


async def test_report_failure_preserves_analysis():
    from backend.app.agents.multi_agent.report_agent import ReportAgent
    from backend.app.schemas.multi_agent import AnalysisResult

    llm = SimpleNamespace(ainvoke=AsyncMock(side_effect=RuntimeError("report unavailable")))
    result = await ReportAgent(llm)(
        {
            "user_query": "诊断",
            "analysis_results": [
                AnalysisResult(role="trace", summary="Span 超时", findings=["span-1 出错"]),
                AnalysisResult(role="cost", summary="成本分析未完成", error="cost unavailable"),
            ],
        }
    )
    assert "span-1 出错" in result["final_report"]
    assert "cost unavailable" in result["final_report"]
    assert "汇总暂不可用" in result["final_report"]


async def test_report_marks_incomplete_span_evidence():
    from backend.app.agents.multi_agent.report_agent import ReportAgent

    result = await ReportAgent(_model())(
        {
            "user_query": "诊断",
            "analysis_results": [
                AnalysisResult(
                    role="trace",
                    summary="当前页未见错误",
                    data={"spans": [{"status": "success"}], "truncated": True, "total_count": 101},
                )
            ],
        }
    )
    assert "仅覆盖部分记录" in result["final_report"]
    assert "101" in result["final_report"]


def test_partial_diagnosis_is_not_scored_as_execution_success():
    result = SupervisorResult(
        query="诊断",
        task_type="trace_analysis",
        assigned_roles=["trace", "cost"],
        analysis_results=[
            AnalysisResult(role="trace", summary="Trace 已取证"),
            AnalysisResult(role="cost", summary="未完成", error="cost unavailable"),
        ],
        final_report="部分诊断报告",
    )
    evidence = normalize_evidence(
        agent_kind="multi_agent", result=result, collector=UsageCollector(), duration_ms=10
    )
    assert evidence.answer == "部分诊断报告"
    assert evidence.error and "cost unavailable" in evidence.error
    metrics, gate_ok, _ = compute_case_metrics(
        case={},
        evidence=evidence,
        judge=None,
        judge_error=None,
        judge_min_confidence=0.5,
        agent_kind="multi_agent",
    )
    assert metrics["execution_success"].score == 0
    assert gate_ok is False


@pytest.mark.parametrize(
    ("answer", "fact", "expected"),
    [
        ("没有发生超时", "超时", 0),
        ("未检测到超时", "超时", 0),
        ("并非超时，而是连接被拒绝", "超时", 0),
        ("没有超时", "没有超时", 100),
        ("上游发生超时", "超时|timeout", 100),
        ("之前没有超时；本次发生超时", "超时", 100),
        ("没有发生错误，但上游超时", "超时", 100),
        ("no timeout occurred", "timeout", 0),
        ("no evidence of timeout", "timeout", 0),
        ("upstream timeout occurred", "timeout", 100),
        ("an upstream timeout occurred", "upstream timeout", 100),
        ("trace tr-demo-0010 failed", "tr-demo-001", 0),
        ("trace tr-demo-001 failed", "tr-demo-001", 100),
        ("耗时 20秒", "20 秒|20秒", 100),
        ("共 20,000 token", "20000", 100),
        ("共 20000 token", "20,000", 100),
        ("耗时 20.5 秒", "20.5", 100),
        ("耗时 20.5 秒", "205", 0),
    ],
)
def test_fact_coverage_handles_direct_negation_and_boundaries(answer, fact, expected):
    metrics, _, _ = compute_case_metrics(
        case={"expected_facts": [fact]},
        evidence=ExecutionEvidence(answer=answer),
        judge=None,
        judge_error=None,
        judge_min_confidence=0.5,
        agent_kind="react",
    )
    assert metrics["fact_coverage"].score == expected


@pytest.mark.parametrize(
    ("documents", "sources", "hits", "expected"),
    [
        (["doc"], ["manual"], [{"document_id": "doc", "source": "manual"}], 100),
        (["same"], ["same"], [{"document_id": "same", "source": "other"}], 50),
        (["doc"], [], [{"document_id": "doc"}, {"document_id": "doc"}], 100),
        (["doc"], ["manual"], [], 0),
    ],
)
def test_rag_recall_counts_documents_and_sources_separately(documents, sources, hits, expected):
    metrics, _, _ = compute_case_metrics(
        case={"expected_document_ids": documents, "expected_sources": sources},
        evidence=ExecutionEvidence(knowledge_hits=hits),
        judge=None,
        judge_error=None,
        judge_min_confidence=0.5,
        agent_kind="react",
    )
    assert metrics["rag_recall"].score == expected


def test_dataset_fingerprint_ignores_order_and_timestamps_but_tracks_content():
    first = {"case_id": "a", "query": "q1", "created_at": "yesterday"}
    second = {"case_id": "b", "expected_facts": ["timeout"]}
    digest = dataset_fingerprint([first, second])
    assert digest == dataset_fingerprint([second, {**first, "created_at": "today"}])
    assert digest != dataset_fingerprint([{**first, "query": "q2"}, second])
    assert digest != dataset_fingerprint([first])
    assert dataset_fingerprint([{}]) is None


def _comparison_task(task_id):
    task = SimpleNamespace(
        task_id=task_id,
        dataset_id="ds",
        name=task_id,
        dimension_weights={"task_completion": 1.0},
        metric_weights={},
        metric_config={},
        pass_threshold=60.0,
        enable_llm_judge=True,
        judge_model="judge",
        judge_min_confidence=0.5,
        agent_kind="react",
        agent_version=task_id,
        agent_model="agent",
        overall_score=80.0,
        pass_rate=1.0,
        completed_at=datetime.now(UTC),
    )
    task.report = {
        "dataset_fingerprint": dataset_fingerprint([{"case_id": "a", "query": "q"}]),
        "scoring_fingerprint": scoring_fingerprint(task),
        "scoring_version": SCORING_VERSION,
    }
    return task


@pytest.mark.parametrize(
    "difference",
    ["none", "metric_weights", "metric_config", "judge_confidence", "dataset", "version", "legacy"],
)
async def test_comparison_checks_immutable_inputs_and_scoring(monkeypatch, difference):
    first, second = _comparison_task("a"), _comparison_task("b")
    if difference == "metric_weights":
        second.metric_weights = {"fact_coverage": 10.0}
    elif difference == "metric_config":
        second.metric_config = {"latency_target_ms": 100000}
    elif difference == "judge_confidence":
        second.judge_min_confidence = 0.99
    second.report["scoring_fingerprint"] = scoring_fingerprint(second)
    if difference == "dataset":
        second.report["dataset_fingerprint"] = dataset_fingerprint(
            [{"case_id": "a", "query": "q2"}]
        )
    elif difference == "version":
        second.report["scoring_version"] = "older"
    elif difference == "legacy":
        second.report = {}
    service = EvaluationTaskService(AsyncMock(), AsyncMock())
    monkeypatch.setattr(
        service,
        "_repo",
        SimpleNamespace(list_completed_by_ids=AsyncMock(return_value=[first, second])),
    )
    monkeypatch.setattr(
        service,
        "_datasets",
        SimpleNamespace(get=AsyncMock(return_value=SimpleNamespace(name="ds"))),
    )
    result = await service.comparison(["a", "b"])
    assert result.comparable is (difference == "none")
    if difference == "none":
        assert result.best_run_id in ("a", "b")
    else:
        assert result.reasons
        assert result.best_run_id is None
