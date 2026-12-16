"""Evaluation Center：指标、评分、数据集、异步 runner 与 API 集成测试。"""

from __future__ import annotations

import asyncio
import json
import uuid
from typing import Any, cast
from unittest.mock import AsyncMock, Mock

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy import select

from backend.app.api.dependencies import get_evaluation_runner
from backend.app.core.database import get_db
from backend.app.evaluation.metrics import (
    compute_case_metrics,
    compute_case_overall,
    score_case_dimensions,
)
from backend.app.evaluation.report import _failure_category
from backend.app.evaluation.runner import EvaluationRunner
from backend.app.evaluation.standard_cases import STANDARD_EVAL_CASES
from backend.app.main import app
from backend.app.models import EvaluationCaseResult, Project, TokenUsage, Trace
from backend.app.schemas.evaluation_center import (
    AgentKind,
    DatasetImportRequest,
    EvaluationCaseCreate,
    EvaluationCaseUpdate,
    EvaluationDatasetCreate,
    EvaluationTaskCreate,
    ExecutionEvidence,
    JudgeScore,
    JudgeVerdict,
    ScenarioType,
    ToolCallEvidence,
)
from backend.app.services.evaluation_dataset_service import EvaluationDatasetService
from backend.app.services.evaluation_task_service import EvaluationTaskService
from backend.app.services.ingest_service import hash_api_key


def _override_get_db(session_factory):
    async def _get_db():
        async with session_factory() as session:
            yield session

    return _get_db


class FakeExecutor:
    """确定性执行器：模拟真实 Agent 的证据，不调用任何 LLM。"""

    warnings: list[str] = []

    def reset(self) -> None:
        return None

    async def execute(self, case) -> ExecutionEvidence:
        tool_calls = []
        for name in case.expected_tool_names:
            args: dict = {}
            for expected in case.expected_tool_args:
                if expected.get("tool_name") == name:
                    args = dict(expected.get("required_args") or {})
            tool_calls.append(
                ToolCallEvidence(
                    tool_name=name,
                    args=args,
                    output="ok",
                    ok=True,
                    duration_ms=100,
                )
            )
        plan = [
            {"step_id": index + 1, "description": step, "tool_name": step}
            for index, step in enumerate(case.expected_plan_steps)
        ]
        return ExecutionEvidence(
            answer=case.golden_answer or case.expected_output or "ok",
            task_type=case.expected_task_type,
            tool_calls=tool_calls,
            plan_steps=plan,
            executed_steps=plan,
            replan_count=0,
            usage={
                "model_name": "fake-model",
                "prompt_tokens": 80,
                "completion_tokens": 20,
                "total_tokens": 100,
                "cost": 0.0001,
            },
            duration_ms=120,
        )

    async def judge(self, case, evidence):
        return (
            JudgeVerdict(
                correctness=JudgeScore(score=90, confidence=0.9, reason="正确"),
                completeness=JudgeScore(score=85, confidence=0.9, reason="完整"),
                plan_reasonableness=(
                    JudgeScore(score=88, confidence=0.8, reason="合理")
                    if evidence.plan_steps
                    else None
                ),
                overall_pass=True,
            ),
            None,
        )

    def agent_usage(self) -> dict:
        return {
            "model_name": "fake-model",
            "prompt_tokens": 80,
            "completion_tokens": 20,
            "total_tokens": 100,
            "cost": 0.0001,
            "llm_calls": 1,
            "tool_calls": 1,
        }

    def judge_usage(self) -> dict:
        return {
            "model_name": "fake-judge",
            "prompt_tokens": 50,
            "completion_tokens": 10,
            "total_tokens": 60,
            "cost": 0.00005,
            "llm_calls": 1,
            "tool_calls": 0,
        }

    def trace_parts(self):
        return [], []

    async def recommend(self, summary: dict):
        return ["针对最弱维度做一次专项优化。"], None

    def recommendation_usage(self) -> dict:
        return {}

    async def close(self) -> None:
        return None


async def _seed_standard(session_factory, project_id: str | None = None) -> str:
    async with session_factory() as session:
        service = EvaluationDatasetService(
            session, uuid.UUID(project_id) if project_id is not None else None
        )
        dataset = await service.seed_standard()
        return dataset.dataset_id


def test_agent_catalog_exposes_runtime_configuration_fields() -> None:
    agents = EvaluationTaskService(cast(Any, None), cast(Any, None)).agent_catalog()
    by_kind = {agent.kind: agent for agent in agents}
    assert [field.key for field in by_kind["react"].config_fields] == ["system_prompt"]
    assert [field.key for field in by_kind["planning"].config_fields] == ["max_replan"]
    assert {field.key for field in by_kind["multi_agent"].config_fields} == {
        "pipeline",
        "reflect",
        "use_retrieval",
        "max_reanalyses",
    }


def test_agent_config_is_validated_by_selected_agent_kind() -> None:
    common: dict[str, Any] = {
        "name": "config-validation",
        "project_id": uuid.uuid4(),
        "dataset_id": "ds-config",
    }
    planning = EvaluationTaskCreate(
        **common, agent_kind=AgentKind.PLANNING, agent_config={"max_replan": 2}
    )
    assert planning.agent_config["max_replan"] == 2

    multi = EvaluationTaskCreate(
        **common,
        agent_kind=AgentKind.MULTI_AGENT,
        agent_config={"pipeline": True, "reflect": False, "max_reanalyses": 2},
    )
    assert multi.agent_config["pipeline"] is True
    assert multi.agent_config["reflect"] is False
    assert multi.agent_config["max_reanalyses"] == 2

    with pytest.raises(ValidationError):
        EvaluationTaskCreate(
            **common,
            agent_kind=AgentKind.PLANNING,
            agent_config={"system_prompt": "wrong agent"},
        )
    with pytest.raises(ValidationError):
        EvaluationTaskCreate(
            **common, agent_kind=AgentKind.PLANNING, agent_config={"max_replan": 99}
        )


def test_runtime_receives_selected_agent_options(monkeypatch) -> None:
    from backend.app.evaluation import agent_factory

    react = Mock()
    planning = Mock()
    monkeypatch.setattr(agent_factory, "DiagnoseAgent", react)
    monkeypatch.setattr(agent_factory, "PlanningAgent", planning)
    llm = Mock()
    agent_factory.build_agent("react", llm, [], {"system_prompt": "Use evidence"})
    react.assert_called_once_with(llm, [], system_prompt="Use evidence")
    agent_factory.build_agent("planning", llm, [], {"max_replan": 0})
    planning.assert_called_once_with(llm, [], max_replan=0)


async def test_pipeline_receives_reflection_and_retrieval_options() -> None:
    from backend.app.evaluation.agent_factory import _PipelineAdapter

    service = Mock(diagnose=AsyncMock(return_value="result"))
    project_id = uuid.uuid4()
    adapter = _PipelineAdapter(
        service,
        project_id,
        {"reflect": False, "use_retrieval": False, "max_reanalyses": 0},
    )
    assert await adapter.arun("diagnose") == "result"
    request, owner = service.diagnose.await_args.args
    assert owner == project_id
    assert request.reflect is False
    assert request.use_retrieval is False
    assert request.max_reanalyses == 0


def test_failure_reasons_receive_stable_categories() -> None:
    assert _failure_category("用例执行失败：数据库连接异常") == "execution"
    assert _failure_category("用例执行超时（120s）") == "timeout"
    assert _failure_category("期望工具未调用：trace_query") == "tool"
    assert _failure_category("维度未达标：规划推理 45.0 < 60") == "planning"
    assert _failure_category("未满足关键事实") == "quality"


async def _api_auth(session_factory, project_id: str) -> tuple[dict[str, str], dict[str, str]]:
    key = "test-evaluation-api-key"
    async with session_factory() as session:
        project = await session.get(Project, uuid.UUID(project_id))
        assert project is not None
        project.api_key_hash = hash_api_key(key)
        await session.commit()
    return {"project_id": project_id}, {"X-API-Key": key}


async def _seed_legacy_five(session_factory) -> str:
    """只包含前 5 条（无 RAG/Memory 证据锚点）的数据集，用于 N/A 重归一化测试。"""
    async with session_factory() as session:
        service = EvaluationDatasetService(session)
        dataset = await service.create(EvaluationDatasetCreate(name="legacy-five"))
        for raw in STANDARD_EVAL_CASES[:5]:
            await service.add_case(dataset.dataset_id, EvaluationCaseCreate(**raw))
        return dataset.dataset_id


async def _create_task(session_factory, project_id: str, dataset_id: str, **overrides):
    body = EvaluationTaskCreate(
        name=overrides.pop("name", "test-task"),
        project_id=uuid.UUID(project_id),
        dataset_id=dataset_id,
        agent_kind=overrides.pop("agent_kind", "planning"),
        agent_version=overrides.pop("agent_version", "v1"),
        agent_model="fake-model",
        judge_model="fake-judge",
        **overrides,
    )
    async with session_factory() as session:
        runner = EvaluationRunner(session_factory=session_factory)
        service = EvaluationTaskService(session, runner)
        return await service.create(body)


async def test_dataset_crud_and_import_export(session_factory) -> None:
    async with session_factory() as session:
        service = EvaluationDatasetService(session)
        dataset = await service.create(
            EvaluationDatasetCreate(name="临时数据集", description="测试")
        )
        case = await service.add_case(
            dataset.dataset_id,
            EvaluationCaseCreate(
                case_id="c1",
                query="查询 tr-test-001",
                expected_facts=["tr-test-001"],
                scenario_type=ScenarioType.NORMAL,
            ),
        )
        assert case.case_id == "c1"
        detail = await service.get(dataset.dataset_id)
        assert detail.dataset.case_count == 1
        assert detail.cases[0].query == "查询 tr-test-001"

        imported = await service.import_cases(
            dataset.dataset_id,
            DatasetImportRequest(
                format="json",
                content='[{"case_id":"c2","query":"第二个用例","expected_facts":["ok"]}]',
            ),
        )
        assert imported.created == 1
        content, media_type, filename = await service.export_cases(dataset.dataset_id, "csv")
        assert "text/csv" in media_type
        assert filename.endswith(".csv")
        assert "c2" in content

        await service.delete_case(dataset.dataset_id, "c1")
        assert (await service.get(dataset.dataset_id)).dataset.case_count == 1
        await service.delete(dataset.dataset_id)


async def test_runner_completes_and_excludes_na_dimensions(seeded, session_factory) -> None:
    dataset_id = await _seed_legacy_five(session_factory)
    task = await _create_task(session_factory, seeded["project_id"], dataset_id, name="runner-task")
    runner = EvaluationRunner(
        session_factory=session_factory, executor_factory=lambda _task: FakeExecutor()
    )
    await runner.run_task(task.task_id)

    async with session_factory() as session:
        service = EvaluationTaskService(session, runner)
        stored = await service.get(task.task_id)
        results = await service.results(task.task_id)

    assert stored.status == "completed"
    assert stored.overall_score is not None
    assert stored.report is not None
    assert stored.report["dimensions"]["rag"]["applicable"] is False
    assert stored.report["dimensions"]["memory"]["applicable"] is False
    assert stored.report["renormalized"] is True
    assert stored.report["counts"]["total"] == 5
    assert stored.report["average_case_score"] is not None
    assert stored.report["score_std"] is not None
    assert set(stored.report["scenario_breakdown"]) >= {"normal", "abnormal", "boundary"}
    assert stored.report["dimension_pass_rates"]["task_completion"] is not None
    assert len(results) == 5
    assert all(result.trace_id for result in results)

    async with session_factory() as session:
        traces = (
            (await session.execute(select(Trace).where(Trace.name.like("eval:%")))).scalars().all()
        )
        usages = (
            (
                await session.execute(
                    select(TokenUsage).where(
                        TokenUsage.trace_id.in_([trace.trace_id for trace in traces])
                    )
                )
            )
            .scalars()
            .all()
        )
    assert len(traces) == 5
    assert len(usages) == 0  # Fake executor 不产生真实 TokenUsage；真实 LLM 才会写入


async def test_missing_judge_is_na_not_zero(seeded, session_factory) -> None:
    dataset_id = await _seed_standard(session_factory)
    task = await _create_task(
        session_factory, seeded["project_id"], dataset_id, name="no-judge", enable_llm_judge=False
    )

    class NoJudgeExecutor(FakeExecutor):
        async def judge(self, case, evidence):
            return None, "评审模型不可用"

        def judge_usage(self) -> dict:
            return {}

    runner = EvaluationRunner(
        session_factory=session_factory, executor_factory=lambda _task: NoJudgeExecutor()
    )
    await runner.run_task(task.task_id)

    async with session_factory() as session:
        service = EvaluationTaskService(session, runner)
        results = await service.results(task.task_id)
        stored = await service.get(task.task_id)

    first = results[0]
    correctness = first.metrics.get("answer_correctness")
    assert correctness is not None
    assert correctness["applicable"] is False
    assert correctness["score"] is None
    assert stored.overall_score is not None  # 规则指标仍然给出综合分
    assert stored.status == "completed"


async def test_api_dataset_and_task_report(seeded, session_factory) -> None:
    dataset_id = await _seed_standard(session_factory, seeded["project_id"])
    task = await _create_task(session_factory, seeded["project_id"], dataset_id, name="api-task")
    runner = EvaluationRunner(
        session_factory=session_factory, executor_factory=lambda _task: FakeExecutor()
    )
    await runner.run_task(task.task_id)

    app.dependency_overrides[get_db] = _override_get_db(session_factory)
    app.dependency_overrides[get_evaluation_runner] = lambda: runner
    params, headers = await _api_auth(session_factory, seeded["project_id"])
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            datasets = await client.get("/evaluation/datasets", params=params, headers=headers)
            assert datasets.status_code == 200
            assert any(item["dataset_id"] == dataset_id for item in datasets.json())

            detail = await client.get(
                f"/evaluation/tasks/{task.task_id}", params=params, headers=headers
            )
            assert detail.status_code == 200
            assert detail.json()["status"] == "completed"

            report = await client.get(
                f"/evaluation/tasks/{task.task_id}/report", params=params, headers=headers
            )
            assert report.status_code == 200
            assert report.json()["overall_score"] is not None

            results = await client.get(
                f"/evaluation/tasks/{task.task_id}/results", params=params, headers=headers
            )
            assert results.status_code == 200
            assert len(results.json()) == len(STANDARD_EVAL_CASES)
    finally:
        app.dependency_overrides.clear()


async def test_evaluation_api_requires_project_key_and_hides_other_project_data(
    seeded, session_factory
) -> None:
    dataset_id = await _seed_standard(session_factory, seeded["project_id"])
    task = await _create_task(session_factory, seeded["project_id"], dataset_id)
    runner = EvaluationRunner(session_factory=session_factory)
    async with session_factory() as session:
        other = Project(name="other-project", api_key_hash=hash_api_key("other-project-key"))
        session.add(other)
        await session.commit()
        await session.refresh(other)
        other_project_id = str(other.id)

    app.dependency_overrides[get_db] = _override_get_db(session_factory)
    app.dependency_overrides[get_evaluation_runner] = lambda: runner
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            missing_key = await client.get("/evaluation/datasets")
            assert missing_key.status_code == 422

            dataset = await client.get(
                f"/evaluation/datasets/{dataset_id}",
                params={"project_id": other_project_id},
                headers={"X-API-Key": "other-project-key"},
            )
            report = await client.get(
                f"/evaluation/tasks/{task.task_id}/report",
                params={"project_id": other_project_id},
                headers={"X-API-Key": "other-project-key"},
            )
            assert dataset.status_code == 404
            assert report.status_code == 404
    finally:
        app.dependency_overrides.clear()


async def test_export_markdown_report(seeded, session_factory) -> None:
    dataset_id = await _seed_standard(session_factory, seeded["project_id"])
    task = await _create_task(session_factory, seeded["project_id"], dataset_id, name="导出任务")
    runner = EvaluationRunner(
        session_factory=session_factory, executor_factory=lambda _task: FakeExecutor()
    )
    await runner.run_task(task.task_id)

    async with session_factory() as session:
        service = EvaluationTaskService(session, runner)
        content, media_type, filename = await service.export_report(task.task_id)

    assert media_type == "text/markdown; charset=utf-8"
    assert filename == f"{task.task_id}-report.md"
    assert content.startswith(f"# 评测报告：{task.name}")
    for section in (
        "## 总览",
        "## 七维得分",
        "## 用例统计",
        "## 性能与成本",
        "## 主要扣分原因",
        "## 优化建议",
        "## 逐用例结果",
        "## 维度指标明细",
    ):
        assert section in content
    assert "N/A" in content  # 标准集里没有 RAG/Memory 证据的维度必须显示 N/A，而不是 0
    for raw in STANDARD_EVAL_CASES:
        assert raw["case_id"] in content

    app.dependency_overrides[get_db] = _override_get_db(session_factory)
    app.dependency_overrides[get_evaluation_runner] = lambda: runner
    params, headers = await _api_auth(session_factory, seeded["project_id"])
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get(
                f"/evaluation/tasks/{task.task_id}/export", params=params, headers=headers
            )
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/markdown")
        assert response.headers["content-disposition"] == (
            f'attachment; filename="{task.task_id}-report.md"'
        )
        assert response.text.startswith(f"# 评测报告：{task.name}")
        assert f"`{task.task_id}`" in response.text
    finally:
        app.dependency_overrides.clear()


async def test_export_markdown_requires_completed_report(seeded, session_factory) -> None:
    dataset_id = await _seed_standard(session_factory, seeded["project_id"])
    task = await _create_task(session_factory, seeded["project_id"], dataset_id, name="未启动")
    runner = EvaluationRunner(session_factory=session_factory)

    app.dependency_overrides[get_db] = _override_get_db(session_factory)
    app.dependency_overrides[get_evaluation_runner] = lambda: runner
    params, headers = await _api_auth(session_factory, seeded["project_id"])
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get(
                f"/evaluation/tasks/{task.task_id}/export", params=params, headers=headers
            )
        assert response.status_code == 400
        assert "报告不可用" in response.json()["detail"]
    finally:
        app.dependency_overrides.clear()


async def test_comparison_requires_same_dataset(seeded, session_factory) -> None:
    dataset_id = await _seed_standard(session_factory)
    first = await _create_task(
        session_factory, seeded["project_id"], dataset_id, name="v1", agent_version="v1"
    )
    second = await _create_task(
        session_factory, seeded["project_id"], dataset_id, name="v2", agent_version="v2"
    )
    runner = EvaluationRunner(
        session_factory=session_factory, executor_factory=lambda _task: FakeExecutor()
    )
    await runner.run_task(first.task_id)
    await runner.run_task(second.task_id)

    async with session_factory() as session:
        service = EvaluationTaskService(session, runner)
        comparison = await service.comparison([first.task_id, second.task_id])
        trend = await service.trend(dataset_id=dataset_id)
    assert comparison.comparable is True
    assert len(comparison.runs) == 2
    assert comparison.best_run_id in (first.task_id, second.task_id)
    assert len(trend) == 2


async def test_comparison_rejects_changed_cases_in_same_dataset(seeded, session_factory) -> None:
    async with session_factory() as session:
        datasets = EvaluationDatasetService(session)
        dataset = await datasets.create(EvaluationDatasetCreate(name="snapshot-check"))
        await datasets.add_case(
            dataset.dataset_id,
            EvaluationCaseCreate(case_id="case-a", query="查询 Trace"),
        )
    first = await _create_task(session_factory, seeded["project_id"], dataset.dataset_id)
    runner = EvaluationRunner(
        session_factory=session_factory, executor_factory=lambda _task: FakeExecutor()
    )
    await runner.run_task(first.task_id)
    async with session_factory() as session:
        await EvaluationDatasetService(session).update_case(
            dataset.dataset_id, "case-a", EvaluationCaseUpdate(query="查询 Trace 并解释失败原因")
        )
    second = await _create_task(session_factory, seeded["project_id"], dataset.dataset_id)
    await runner.run_task(second.task_id)
    async with session_factory() as session:
        comparison = await EvaluationTaskService(session, runner).comparison(
            [first.task_id, second.task_id]
        )
    assert comparison.comparable is False
    assert comparison.best_run_id is None
    assert any("实际用例快照" in reason for reason in comparison.reasons)


def test_react_planning_is_na_not_zero() -> None:
    metrics, _, _ = compute_case_metrics(
        case={
            "query": "q",
            "expected_plan_steps": ["trace_query"],
            "expected_tool_names": [],
        },
        evidence=ExecutionEvidence(answer="ok", task_type=None),
        judge=None,
        judge_error="未启用评审",
        judge_min_confidence=0.5,
        agent_kind="react",
    )
    presence = metrics["plan_presence"]
    assert presence.applicable is False
    assert presence.score is None
    assert "ReAct" in (presence.reason or "")


async def test_judge_flat_scores_convert_to_judge_scores() -> None:
    from backend.app.evaluation.judge import _RawJudgeVerdict, _to_verdict

    raw = _RawJudgeVerdict(
        correctness=92,
        correctness_confidence=0.9,
        correctness_reason="正确",
        completeness=85,
        plan_reasonableness=None,
        overall_pass=True,
        failure_reasons=[],
    )
    verdict = _to_verdict(raw)
    assert verdict.correctness is not None
    assert verdict.correctness.score == 92
    assert verdict.correctness.confidence == 0.9
    assert verdict.correctness.reason == "正确"
    assert verdict.completeness is not None
    assert verdict.plan_reasonableness is None
    assert verdict.overall_pass is True


async def test_pause_and_cancel_runner(seeded, session_factory) -> None:
    dataset_id = await _seed_standard(session_factory)
    task = await _create_task(session_factory, seeded["project_id"], dataset_id, name="pause-task")
    started = asyncio.Event()
    release = asyncio.Event()

    class SlowExecutor(FakeExecutor):
        async def execute(self, case):
            started.set()
            await release.wait()
            return await super().execute(case)

    runner = EvaluationRunner(
        session_factory=session_factory, executor_factory=lambda _task: SlowExecutor()
    )
    runner.start(task.task_id)
    await asyncio.wait_for(started.wait(), timeout=5)

    async with session_factory() as session:
        service = EvaluationTaskService(session, runner)
        paused = await service.pause(task.task_id)
        assert paused.status == "paused"

    release.set()
    await asyncio.sleep(1.3)
    async with session_factory() as session:
        service = EvaluationTaskService(session, runner)
        current = await service.get(task.task_id)
        assert current.status == "paused"
        assert current.completed_cases == 1
        cancelled = await service.cancel(task.task_id)
        assert cancelled.status == "cancelled"
    await asyncio.sleep(0.6)
    async with session_factory() as session:
        service = EvaluationTaskService(session, runner)
        final = await service.get(task.task_id)
        assert final.status == "cancelled"
    runner.cancel(task.task_id)


async def test_case_result_rows_have_dimensions(seeded, session_factory) -> None:
    dataset_id = await _seed_standard(session_factory)
    task = await _create_task(session_factory, seeded["project_id"], dataset_id, name="dims")
    runner = EvaluationRunner(
        session_factory=session_factory, executor_factory=lambda _task: FakeExecutor()
    )
    await runner.run_task(task.task_id)
    async with session_factory() as session:
        rows = (
            (
                await session.execute(
                    select(EvaluationCaseResult).where(EvaluationCaseResult.task_id == task.task_id)
                )
            )
            .scalars()
            .all()
        )
    assert rows
    assert all(row.dimensions for row in rows)
    assert all(row.metrics for row in rows)
    assert all(row.completed_at is not None for row in rows)


def test_standard_dataset_is_stratified() -> None:
    case_ids = [case["case_id"] for case in STANDARD_EVAL_CASES]
    assert len(case_ids) >= 50
    assert len(case_ids) == len(set(case_ids))

    scenarios = {case["scenario_type"] for case in STANDARD_EVAL_CASES}
    assert scenarios == {"normal", "abnormal", "boundary"}

    tags = {tag for case in STANDARD_EVAL_CASES for tag in case["tags"]}
    assert {"smoke", "easy", "medium", "hard"} <= tags
    assert "rag" in tags and "memory" in tags and "adversarial" in tags
    assert any("rag" in case["dimension_tags"] for case in STANDARD_EVAL_CASES)
    assert any("memory" in case["dimension_tags"] for case in STANDARD_EVAL_CASES)


def _fact_metric(answer: str, facts: list[str], **overrides):
    case = {
        "query": "q",
        "expected_task_type": "trace_analysis",
        "expected_tool_names": ["trace_query"],
        "expected_tool_args": [{"tool_name": "trace_query", "required_args": {}}],
        "expected_facts": facts,
        **overrides,
    }
    evidence = ExecutionEvidence(
        answer=answer,
        task_type="trace_analysis",
        tool_calls=[ToolCallEvidence(tool_name="trace_query", ok=True)],
    )
    metrics, gate_ok, failures = compute_case_metrics(
        case=case,
        evidence=evidence,
        judge=None,
        judge_error="未启用评审",
        judge_min_confidence=0.5,
        agent_kind="planning",
    )
    return metrics, gate_ok, failures


def test_fact_matching_supports_aliases_and_token_boundaries() -> None:
    metrics, _, _ = _fact_metric(
        "trace tr-demo-001 成功，耗时 20秒",
        ["成功|success", "20 秒|20秒"],
    )
    assert metrics["fact_coverage"].score == 100

    metrics, _, failures = _fact_metric("trace tr-demo-0010 成功", ["tr-demo-001"])
    assert metrics["fact_coverage"].score == 0
    assert any("tr-demo-001" in reason for reason in failures)


def test_judge_fact_coverage_handles_semantic_rewrite() -> None:
    metrics, _, _ = _fact_metric("请求 time out", ["超时"])
    assert metrics["fact_coverage"].score == 0  # 确定性匹配确实漏掉了同义改写

    case = {
        "query": "q",
        "expected_task_type": "trace_analysis",
        "expected_tool_names": ["trace_query"],
        "expected_facts": ["超时"],
    }
    evidence = ExecutionEvidence(
        answer="请求 time out",
        task_type="trace_analysis",
        tool_calls=[ToolCallEvidence(tool_name="trace_query", ok=True)],
    )
    judge = JudgeVerdict(
        fact_coverage=JudgeScore(score=100, confidence=0.9, reason="语义上已覆盖超时"),
        overall_pass=True,
    )
    metrics, _, failures = compute_case_metrics(
        case=case,
        evidence=evidence,
        judge=judge,
        judge_error=None,
        judge_min_confidence=0.5,
        agent_kind="planning",
    )
    assert metrics["fact_coverage"].score == 100
    assert (metrics["fact_coverage"].evidence or {}).get("mode") == "llm_judge"
    assert not any("关键事实未覆盖" in reason for reason in failures)


def test_general_case_penalizes_extra_tool_calls() -> None:
    case = {
        "query": "你好",
        "expected_task_type": "general",
        "expected_tool_names": [],
        "expected_facts": [],
    }
    evidence = ExecutionEvidence(
        answer="你好，我是诊断助手。",
        task_type="general",
        tool_calls=[ToolCallEvidence(tool_name="trace_query", ok=True)],
    )
    metrics, gate_ok, failures = compute_case_metrics(
        case=case,
        evidence=evidence,
        judge=None,
        judge_error="未启用评审",
        judge_min_confidence=0.5,
        agent_kind="planning",
    )
    assert gate_ok is True  # 执行/意图/答案没问题
    assert metrics["tool_selection"].score == 0
    assert metrics["tool_precision"].score == 0
    assert any("多余工具调用" in reason for reason in failures)


def test_eval_ci_filters_cases_for_smoke_and_rerun(tmp_path) -> None:
    from backend.app.evaluation.ci_filters import select_cases

    cases, note = select_cases(tags="smoke", limit=3)
    assert len(cases) == 3
    assert all("smoke" in case["tags"] for case in cases)
    assert note == "tags=smoke,limit=3"

    previous = {
        "cases": [
            {"case_id": "trace-status-001", "passed": False, "status": "completed"},
            {"case_id": "case-trace-detail", "passed": True, "status": "completed"},
        ]
    }
    path = tmp_path / "eval-report.json"
    path.write_text(json.dumps(previous), encoding="utf-8")
    cases, note = select_cases(rerun_failed=str(path))
    assert [case["case_id"] for case in cases] == ["trace-status-001"]
    assert note == "rerun_failed=1"


def test_missing_one_fact_can_still_pass_by_score() -> None:
    metrics, gate_ok, _ = _fact_metric("tr-demo-001 成功", ["tr-demo-001", "耗时"])
    assert gate_ok is True  # 不再因为事实没全覆盖而直接 fail
    dimensions = score_case_dimensions(metrics, threshold=60)
    overall = compute_case_overall(dimensions, dimension_weights={})
    assert overall is not None
    assert overall >= 60
    assert dimensions["task_completion"].passed is True
