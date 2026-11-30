"""把一次评测用例的真实执行取证写成 Trace/Span/TokenUsage。

写回的是既有采集表，所以评测证据可以直接复用现有 Trace 详情页、瀑布图和
Token/Cost 聚合，不需要第二套观测数据模型。
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ..models import Span, TokenUsage, Trace
from ..repositories.ingest_repository import IngestRepository
from .instrumentation import LLMCallRecord, ToolCallRecord


def _max_time(values: list[datetime | None]) -> datetime | None:
    present = [v for v in values if v is not None]
    return max(present) if present else None


def _min_time(values: list[datetime | None]) -> datetime | None:
    present = [v for v in values if v is not None]
    return min(present) if present else None


async def write_evaluation_trace(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    project_id: uuid.UUID,
    task_id: str,
    case_id: str,
    case_query: str,
    answer: str,
    agent_kind: str,
    agent_version: str,
    status: str,
    llm_calls: list[LLMCallRecord],
    tool_calls: list[ToolCallRecord],
    started_at: datetime | None,
    ended_at: datetime | None,
    error: str | None,
    extra_metadata: dict | None = None,
) -> str | None:
    """写入一条评测 Trace；失败返回 None（不阻断用例评分）。"""
    trace_id = f"eval-{uuid.uuid4().hex[:20]}"
    root_id = f"{trace_id}-root"
    try:
        now = datetime.now(UTC)
        call_starts = [c.started_at for c in llm_calls] + [t.started_at for t in tool_calls]
        call_ends = [c.ended_at for c in llm_calls] + [t.ended_at for t in tool_calls]
        trace_start = _min_time([started_at, *call_starts]) or now
        trace_end = _max_time([ended_at, *call_ends]) or now
        duration_ms = max(int((trace_end - trace_start).total_seconds() * 1000), 0)

        root = Span(
            span_id=root_id,
            trace_id=trace_id,
            parent_span_id=None,
            name=f"{agent_kind}_run",
            span_type="agent",
            status=status,
            started_at=trace_start,
            ended_at=trace_end,
            duration_ms=duration_ms,
            input={"query": case_query, "case_id": case_id, "task_id": task_id},
            output={"answer": answer[:4000]},
            error={"message": error} if error else None,
            metadata_={"source": "evaluation", "agent_version": agent_version},
        )
        spans = [root]
        usages: list[TokenUsage] = []

        for index, llm_call in enumerate(llm_calls):
            span_id = f"{trace_id}-llm-{index}"
            spans.append(
                Span(
                    span_id=span_id,
                    trace_id=trace_id,
                    parent_span_id=root_id,
                    name=llm_call.model_name or "llm",
                    span_type="llm",
                    status="error" if llm_call.error else "success",
                    started_at=llm_call.started_at,
                    ended_at=llm_call.ended_at,
                    duration_ms=llm_call.duration_ms,
                    input={"prompt": llm_call.prompt},
                    output={"content": llm_call.output},
                    error={"message": llm_call.error} if llm_call.error else None,
                    metadata_={"source": "evaluation"},
                )
            )
            if llm_call.prompt_tokens or llm_call.completion_tokens or llm_call.total_tokens:
                usages.append(
                    TokenUsage(
                        trace_id=trace_id,
                        span_id=span_id,
                        model_name=llm_call.model_name or "unknown",
                        prompt_tokens=llm_call.prompt_tokens,
                        completion_tokens=llm_call.completion_tokens,
                        total_tokens=llm_call.total_tokens,
                        estimated_cost=(
                            Decimal(str(llm_call.cost)) if llm_call.cost is not None else None
                        ),
                        currency="USD",
                    )
                )

        for index, tool_call in enumerate(tool_calls):
            spans.append(
                Span(
                    span_id=f"{trace_id}-tool-{index}",
                    trace_id=trace_id,
                    parent_span_id=root_id,
                    name=tool_call.tool_name,
                    span_type="tool",
                    status="success" if tool_call.ok else "error",
                    started_at=tool_call.started_at,
                    ended_at=tool_call.ended_at,
                    duration_ms=tool_call.duration_ms,
                    input={"args": tool_call.args},
                    output=({"output": tool_call.output} if tool_call.output is not None else None),
                    error={"message": tool_call.error} if tool_call.error else None,
                    metadata_={"source": "evaluation"},
                )
            )

        trace = Trace(
            trace_id=trace_id,
            project_id=project_id,
            name=f"eval:{agent_kind}:{case_id}"[:255],
            status=status,
            started_at=trace_start,
            ended_at=trace_end,
            duration_ms=duration_ms,
            metadata_={
                "source": "evaluation",
                "task_id": task_id,
                "case_id": case_id,
                "agent_kind": agent_kind,
                "agent_version": agent_version,
                **(extra_metadata or {}),
            },
        )

        async with session_factory() as session:
            await IngestRepository(session).save_trace(trace, spans, usages)
            await session.commit()
        return trace_id
    except Exception:
        # 取证失败不应让一条已经执行完的用例变成 0 分；调用方会记录 trace_error。
        return None
