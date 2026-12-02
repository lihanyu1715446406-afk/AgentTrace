"""仓库层只读查询测试（真实 PostgreSQL 隔离库）。"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from backend.app.models import Span, TokenUsage, Trace
from backend.app.repositories import (
    OverviewRepository,
    SpanRepository,
    TokenUsageRepository,
    TraceRepository,
)


async def test_trace_repository_get_by_trace_id(seeded, session_factory):
    async with session_factory() as session:
        repo = TraceRepository(session)
        trace = await repo.get_by_trace_id(seeded["trace_id"])
        assert trace is not None
        assert trace.name == "登录链路诊断"
        assert trace.status == "success"


async def test_trace_repository_get_missing_returns_none(seeded, session_factory):
    async with session_factory() as session:
        repo = TraceRepository(session)
        assert await repo.get_by_trace_id("does-not-exist") is None


async def test_trace_repository_list_by_project(seeded, session_factory):
    async with session_factory() as session:
        repo = TraceRepository(session)
        traces = await repo.list_by_project(uuid.UUID(seeded["project_id"]))
        trace_ids = {t.trace_id for t in traces}
        assert len(traces) == 2
        assert seeded["trace_id"] in trace_ids
        assert seeded["failed_trace_id"] in trace_ids


async def test_span_repository_list_by_trace(seeded, session_factory):
    async with session_factory() as session:
        repo = SpanRepository(session)
        spans = await repo.list_by_trace(seeded["trace_id"])
        assert len(spans) == 1
        assert spans[0].span_type == "llm"


async def test_token_usage_aggregate_by_project(seeded, session_factory):
    async with session_factory() as session:
        repo = TokenUsageRepository(session)
        summary = await repo.aggregate_by_project(uuid.UUID(seeded["project_id"]))
        assert summary["total_tokens"] == 650  # 200 + 450
        assert len(summary["by_model"]) == 1
        assert summary["by_model"][0]["model_name"] == "deepseek-chat"
        assert summary["total_cost"] is not None


async def test_token_usage_aggregate_by_trace(seeded, session_factory):
    async with session_factory() as session:
        repo = TokenUsageRepository(session)
        summary = await repo.aggregate_by_trace(seeded["trace_id"])
        assert summary["total_tokens"] == 200


async def test_business_queries_exclude_evaluation_traces(seeded, session_factory):
    """评测 Trace 不能污染业务列表、项目成本与 Overview 聚合。"""
    now = datetime.now(UTC)
    async with session_factory() as session:
        session.add(
            Trace(
                trace_id="eval-test-001",
                project_id=uuid.UUID(seeded["project_id"]),
                name="eval:react:case-demo",
                status="success",
                started_at=now,
                ended_at=now,
                duration_ms=10,
                metadata_={"source": "evaluation", "task_id": "evt-test"},
            )
        )
        await session.flush()
        session.add(
            Span(
                span_id="eval-span-001",
                trace_id="eval-test-001",
                name="llm_call",
                span_type="llm",
                status="success",
                started_at=now,
                ended_at=now,
                duration_ms=10,
                metadata_={"source": "evaluation"},
            )
        )
        await session.flush()
        session.add(
            TokenUsage(
                trace_id="eval-test-001",
                span_id="eval-span-001",
                model_name="eval-model",
                prompt_tokens=1000,
                completion_tokens=1000,
                total_tokens=2000,
                estimated_cost=Decimal("1.0"),
                currency="USD",
            )
        )
        await session.commit()

    project_id = uuid.UUID(seeded["project_id"])
    async with session_factory() as session:
        traces = await TraceRepository(session).list_by_project(project_id)
        assert {trace.trace_id for trace in traces} == {
            seeded["trace_id"],
            seeded["failed_trace_id"],
        }

        summary = await TokenUsageRepository(session).aggregate_by_project(project_id)
        assert summary["total_tokens"] == 650
        assert all(item["model_name"] != "eval-model" for item in summary["by_model"])

        overview = await OverviewRepository(session).summary()
        assert overview["total_traces"] == 2
        assert overview["total_spans"] == 2
        assert overview["total_tokens"] == 650
        assert all(item["trace_id"] != "eval-test-001" for item in overview["recent_traces"])
