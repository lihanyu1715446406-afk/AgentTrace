"""Span 查询仓库（只读）。"""

from __future__ import annotations

from sqlalchemy import func, select

from ..models import Span
from .base import BaseRepository


class SpanRepository(BaseRepository):
    """查询 Span 数据的只读仓库。"""

    async def get_by_span_id(self, span_id: str) -> Span | None:
        result = await self.session.execute(select(Span).where(Span.span_id == span_id))
        return result.scalar_one_or_none()

    async def list_by_trace(
        self,
        trace_id: str,
        *,
        status: str | None = None,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[Span]:
        query = select(Span).where(Span.trace_id == trace_id)
        if status is not None:
            query = query.where(Span.status == status)
        query = query.order_by(Span.started_at.asc(), Span.span_id.asc()).offset(offset)
        if limit is not None:
            query = query.limit(limit)
        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def count_by_trace(self, trace_id: str, *, status: str | None = None) -> int:
        query = select(func.count()).select_from(Span).where(Span.trace_id == trace_id)
        if status is not None:
            query = query.where(Span.status == status)
        return int(await self.session.scalar(query) or 0)
