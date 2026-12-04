"""工具层测试：三个只读工具对真实数据返回正确 JSON。"""

from __future__ import annotations

import json
from datetime import UTC, datetime

from backend.app.agents.multi_agent.analyzers import ErrorAnalyzer
from backend.app.models import Span
from backend.app.schemas.planning import Intent, TaskType
from backend.app.tools import ToolRegistry
from mcp_server.server import query_span


def _get_tool(session_factory, name: str):
    tools = ToolRegistry(session_factory).build_all()
    return next(t for t in tools if t.name == name)


async def test_trace_query_tool_by_trace_id(seeded, session_factory):
    tool = _get_tool(session_factory, "trace_query")
    data = json.loads(await tool.ainvoke({"trace_id": seeded["trace_id"]}))
    assert data["trace"]["trace_id"] == seeded["trace_id"]
    assert data["trace"]["status"] == "success"


async def test_trace_query_tool_by_project(seeded, session_factory):
    tool = _get_tool(session_factory, "trace_query")
    data = json.loads(await tool.ainvoke({"project_id": seeded["project_id"]}))
    assert len(data["traces"]) == 2


async def test_trace_query_tool_by_project_name(seeded, session_factory):
    tool = _get_tool(session_factory, "trace_query")
    data = json.loads(await tool.ainvoke({"project_id": seeded["project_name"]}))
    assert len(data["traces"]) == 2


async def test_trace_query_tool_unknown_project_name_returns_error(seeded, session_factory):
    tool = _get_tool(session_factory, "trace_query")
    data = json.loads(await tool.ainvoke({"project_id": "不存在的项目"}))
    assert "error" in data


async def test_trace_query_tool_missing_returns_error(seeded, session_factory):
    tool = _get_tool(session_factory, "trace_query")
    data = json.loads(await tool.ainvoke({"trace_id": "nope"}))
    assert "error" in data


async def test_span_query_tool_by_trace_id(seeded, session_factory):
    tool = _get_tool(session_factory, "span_query")
    data = json.loads(await tool.ainvoke({"trace_id": seeded["trace_id"]}))
    assert len(data["spans"]) == 1
    assert data["spans"][0]["span_type"] == "llm"


async def test_span_query_tool_by_span_id(seeded, session_factory):
    tool = _get_tool(session_factory, "span_query")
    data = json.loads(await tool.ainvoke({"span_id": seeded["span_id"]}))
    assert data["span"]["span_id"] == seeded["span_id"]


async def test_long_trace_pagination_and_error_analysis(seeded, session_factory):
    """错误位于第 100 条之后时，分页和错误筛选仍能找到，MCP 与内部工具一致。"""
    now = datetime.now(UTC)
    async with session_factory() as session:
        session.add_all(
            [
                Span(
                    span_id=f"page-span-{i:03d}",
                    trace_id=seeded["trace_id"],
                    name="step",
                    span_type="tool",
                    status="error" if i == 100 else "success",
                    started_at=now,
                    error={"message": "late failure"} if i == 100 else None,
                )
                for i in range(101)
            ]
        )
        await session.commit()
    tool = _get_tool(session_factory, "span_query")
    first = json.loads(await tool.ainvoke({"trace_id": seeded["trace_id"]}))
    assert len(first["spans"]) == 100
    assert first["total_count"] == 102
    assert first["truncated"] is True
    assert first["next_offset"] == 100
    assert all(span["status"] != "error" for span in first["spans"])
    second = json.loads(
        await tool.ainvoke({"trace_id": seeded["trace_id"], "offset": first["next_offset"]})
    )
    assert len(second["spans"]) == 2
    assert second["has_more"] is False
    assert second["next_offset"] is None
    assert second["spans"][-1]["error"]["message"] == "late failure"
    assert not {s["span_id"] for s in first["spans"]} & {s["span_id"] for s in second["spans"]}

    analyzer = ErrorAnalyzer(None, [tool])
    errors = await analyzer.collect(
        Intent(task_type=TaskType.ERROR_ANALYSIS, trace_id=seeded["trace_id"])
    )
    assert errors["total_count"] == 1
    assert errors["truncated"] is False
    assert errors["spans"][0]["span_id"] == "page-span-100"
    mcp_errors = json.loads(
        await query_span(session_factory, trace_id=seeded["trace_id"], status="error")
    )
    assert mcp_errors == errors


async def test_cost_analysis_tool_by_project(seeded, session_factory):
    tool = _get_tool(session_factory, "cost_analysis")
    data = json.loads(await tool.ainvoke({"project_id": seeded["project_id"]}))
    assert data["cost"]["total_tokens"] == 650
    assert data["cost"]["total_cost"] is not None


async def test_cost_analysis_tool_by_project_name(seeded, session_factory):
    tool = _get_tool(session_factory, "cost_analysis")
    data = json.loads(await tool.ainvoke({"project_id": seeded["project_name"]}))
    assert data["cost"]["total_tokens"] == 650
