"""Overview 仪表盘聚合仓库（只读）。"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import case, func, select

from ..models import Project, Span, TokenUsage, Trace
from .base import BaseRepository
from .trace_filters import business_trace_filter


def _day_key(value: date) -> str:
    """统一成 YYYY-MM-DD（驱动可能返回 date 或 datetime）。"""
    return value.isoformat()[:10]


class OverviewRepository(BaseRepository):
    """聚合全局指标，供仪表盘 Overview 页展示（M8 REST API）。"""

    async def summary(self, limit: int = 10, days: int = 30) -> dict:
        """返回 trace/span/project 计数、token 成本汇总、最近 trace 与按天趋势。"""
        total_traces = (
            await self.session.scalar(
                select(func.count()).select_from(Trace).where(business_trace_filter())
            )
            or 0
        )
        failed_traces = (
            await self.session.scalar(
                select(func.count())
                .select_from(Trace)
                .where(Trace.status == "failed", business_trace_filter())
            )
            or 0
        )
        total_spans = (
            await self.session.scalar(
                select(func.count())
                .select_from(Span)
                .join(Trace, Span.trace_id == Trace.trace_id)
                .where(business_trace_filter())
            )
            or 0
        )
        total_projects = await self.session.scalar(select(func.count()).select_from(Project)) or 0
        total_tokens = (
            await self.session.scalar(
                select(func.coalesce(func.sum(TokenUsage.total_tokens), 0))
                .select_from(TokenUsage)
                .join(Trace, TokenUsage.trace_id == Trace.trace_id)
                .where(business_trace_filter())
            )
            or 0
        )
        total_cost = await self.session.scalar(
            select(func.sum(TokenUsage.estimated_cost))
            .select_from(TokenUsage)
            .join(Trace, TokenUsage.trace_id == Trace.trace_id)
            .where(business_trace_filter())
        )

        by_model_rows = (
            await self.session.execute(
                select(
                    TokenUsage.model_name,
                    func.sum(TokenUsage.total_tokens).label("total_tokens"),
                    func.sum(TokenUsage.estimated_cost).label("estimated_cost"),
                )
                .select_from(TokenUsage)
                .join(Trace, TokenUsage.trace_id == Trace.trace_id)
                .where(business_trace_filter())
                .group_by(TokenUsage.model_name)
            )
        ).all()

        recent_rows = list(
            (
                await self.session.execute(
                    select(Trace)
                    .where(business_trace_filter())
                    .order_by(Trace.started_at.desc())
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )

        # 按天聚合最近 N 天：补齐没有数据的日期，前端可以切换 7/14/30 天窗口。
        today = datetime.now(UTC).date()
        first_day = today - timedelta(days=days - 1)
        since = datetime.combine(first_day, datetime.min.time(), tzinfo=UTC)
        day_expr = func.date(Trace.started_at)

        trace_daily_rows = (
            await self.session.execute(
                select(
                    day_expr.label("day"),
                    func.count().label("trace_count"),
                    func.sum(case((Trace.status == "success", 1), else_=0)).label("success_count"),
                    func.sum(case((Trace.status == "failed", 1), else_=0)).label("failed_count"),
                )
                .select_from(Trace)
                .where(Trace.started_at >= since, business_trace_filter())
                .group_by(day_expr)
            )
        ).all()

        usage_daily_rows = (
            await self.session.execute(
                select(
                    day_expr.label("day"),
                    func.coalesce(func.sum(TokenUsage.total_tokens), 0).label("token_count"),
                    func.sum(TokenUsage.estimated_cost).label("cost"),
                )
                .select_from(TokenUsage)
                .join(Trace, TokenUsage.trace_id == Trace.trace_id)
                .where(Trace.started_at >= since, business_trace_filter())
                .group_by(day_expr)
            )
        ).all()

        trace_by_day = {
            _day_key(row.day): (
                int(row.trace_count or 0),
                int(row.success_count or 0),
                int(row.failed_count or 0),
            )
            for row in trace_daily_rows
        }
        usage_by_day = {
            _day_key(row.day): (
                int(row.token_count or 0),
                float(row.cost) if row.cost is not None else None,
            )
            for row in usage_daily_rows
        }
        daily = []
        for offset in range(days):
            day = first_day + timedelta(days=offset)
            key = day.isoformat()
            trace_count, success_count, failed_count = trace_by_day.get(key, (0, 0, 0))
            token_count, cost = usage_by_day.get(key, (0, None))
            daily.append(
                {
                    "date": key,
                    "trace_count": trace_count,
                    "success_count": success_count,
                    "failed_count": failed_count,
                    "token_count": token_count,
                    "cost": cost,
                }
            )

        return {
            "total_traces": int(total_traces),
            "failed_traces": int(failed_traces),
            "total_spans": int(total_spans),
            "total_projects": int(total_projects),
            "total_tokens": int(total_tokens),
            "total_cost": float(total_cost) if total_cost is not None else None,
            "cost_by_model": [
                {
                    "model_name": row.model_name,
                    "total_tokens": int(row.total_tokens or 0),
                    "estimated_cost": (
                        float(row.estimated_cost) if row.estimated_cost is not None else None
                    ),
                }
                for row in by_model_rows
            ],
            "recent_traces": [
                {
                    "trace_id": t.trace_id,
                    "name": t.name,
                    "status": t.status,
                    "started_at": t.started_at,
                    "duration_ms": t.duration_ms,
                }
                for t in recent_rows
            ],
            "daily": daily,
        }
