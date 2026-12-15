"""评测任务与逐用例结果的持久化仓库。"""

from __future__ import annotations

import uuid

from sqlalchemy import func, select

from ..models import EvaluationCaseResult, EvaluationTask
from .base import BaseRepository


class EvaluationTaskRepository(BaseRepository):
    """任务/结果 CRUD 与列表查询；事务提交由 Service/Runner 负责。"""

    def __init__(self, session, project_id: uuid.UUID | None = None) -> None:
        super().__init__(session)
        self.project_id = project_id

    async def add(self, task: EvaluationTask) -> EvaluationTask:
        self.session.add(task)
        await self.session.flush()
        return task

    async def get(self, task_id: str) -> EvaluationTask | None:
        stmt = select(EvaluationTask).where(EvaluationTask.task_id == task_id)
        if self.project_id is not None:
            stmt = stmt.where(EvaluationTask.project_id == self.project_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_tasks(
        self,
        *,
        status: str | None = None,
        dataset_id: str | None = None,
        agent_kind: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[EvaluationTask]:
        stmt = select(EvaluationTask).order_by(EvaluationTask.created_at.desc())
        if self.project_id is not None:
            stmt = stmt.where(EvaluationTask.project_id == self.project_id)
        if status:
            stmt = stmt.where(EvaluationTask.status == status)
        if dataset_id:
            stmt = stmt.where(EvaluationTask.dataset_id == dataset_id)
        if agent_kind:
            stmt = stmt.where(EvaluationTask.agent_kind == agent_kind)
        result = await self.session.execute(stmt.limit(limit).offset(offset))
        return list(result.scalars().all())

    async def count(
        self,
        *,
        status: str | None = None,
        dataset_id: str | None = None,
        agent_kind: str | None = None,
    ) -> int:
        stmt = select(func.count()).select_from(EvaluationTask)
        if self.project_id is not None:
            stmt = stmt.where(EvaluationTask.project_id == self.project_id)
        if status:
            stmt = stmt.where(EvaluationTask.status == status)
        if dataset_id:
            stmt = stmt.where(EvaluationTask.dataset_id == dataset_id)
        if agent_kind:
            stmt = stmt.where(EvaluationTask.agent_kind == agent_kind)
        return int(await self.session.scalar(stmt) or 0)

    async def count_all(self) -> int:
        stmt = select(func.count()).select_from(EvaluationTask)
        if self.project_id is not None:
            stmt = stmt.where(EvaluationTask.project_id == self.project_id)
        return int(await self.session.scalar(stmt) or 0)

    async def count_completed(self) -> int:
        stmt = (
            select(func.count())
            .select_from(EvaluationTask)
            .where(EvaluationTask.status == "completed")
        )
        if self.project_id is not None:
            stmt = stmt.where(EvaluationTask.project_id == self.project_id)
        return int(await self.session.scalar(stmt) or 0)

    async def count_running(self) -> int:
        stmt = (
            select(func.count())
            .select_from(EvaluationTask)
            .where(EvaluationTask.status.in_(["queued", "running", "paused"]))
        )
        if self.project_id is not None:
            stmt = stmt.where(EvaluationTask.project_id == self.project_id)
        return int(await self.session.scalar(stmt) or 0)

    async def total_evaluated_cases(self) -> int:
        stmt = select(func.coalesce(func.sum(EvaluationTask.completed_cases), 0))
        if self.project_id is not None:
            stmt = stmt.where(EvaluationTask.project_id == self.project_id)
        return int(await self.session.scalar(stmt) or 0)

    async def list_recent_summaries(self, limit: int = 8) -> list[EvaluationTask]:
        stmt = select(EvaluationTask).order_by(EvaluationTask.created_at.desc())
        if self.project_id is not None:
            stmt = stmt.where(EvaluationTask.project_id == self.project_id)
        result = await self.session.execute(stmt.limit(limit))
        return list(result.scalars().all())

    async def latest_completed(self) -> EvaluationTask | None:
        stmt = (
            select(EvaluationTask)
            .where(EvaluationTask.status == "completed")
            .order_by(EvaluationTask.completed_at.desc())
        )
        if self.project_id is not None:
            stmt = stmt.where(EvaluationTask.project_id == self.project_id)
        result = await self.session.execute(stmt.limit(1))
        return result.scalar_one_or_none()

    async def list_completed_by_ids(self, task_ids: list[str]) -> list[EvaluationTask]:
        if not task_ids:
            return []
        stmt = select(EvaluationTask).where(
            EvaluationTask.task_id.in_(task_ids), EvaluationTask.status == "completed"
        )
        if self.project_id is not None:
            stmt = stmt.where(EvaluationTask.project_id == self.project_id)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_trend(
        self,
        *,
        dataset_id: str | None = None,
        agent_kind: str | None = None,
        agent_version: str | None = None,
        limit: int = 20,
    ) -> list[EvaluationTask]:
        stmt = (
            select(EvaluationTask)
            .where(EvaluationTask.status == "completed")
            .order_by(EvaluationTask.completed_at.desc())
            .limit(limit)
        )
        if dataset_id:
            stmt = stmt.where(EvaluationTask.dataset_id == dataset_id)
        if agent_kind:
            stmt = stmt.where(EvaluationTask.agent_kind == agent_kind)
        if agent_version:
            stmt = stmt.where(EvaluationTask.agent_version == agent_version)
        if self.project_id is not None:
            stmt = stmt.where(EvaluationTask.project_id == self.project_id)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def add_results(self, results: list[EvaluationCaseResult]) -> None:
        self.session.add_all(results)
        await self.session.flush()

    async def list_results(self, task_id: str) -> list[EvaluationCaseResult]:
        result = await self.session.execute(
            select(EvaluationCaseResult)
            .where(EvaluationCaseResult.task_id == task_id)
            .order_by(EvaluationCaseResult.created_at.asc())
        )
        return list(result.scalars().all())

    async def get_result(self, task_id: str, result_id: str) -> EvaluationCaseResult | None:
        result = await self.session.execute(
            select(EvaluationCaseResult).where(
                EvaluationCaseResult.task_id == task_id,
                EvaluationCaseResult.result_id == result_id,
            )
        )
        return result.scalar_one_or_none()

    async def get_result_by_case(self, task_id: str, case_id: str) -> EvaluationCaseResult | None:
        result = await self.session.execute(
            select(EvaluationCaseResult).where(
                EvaluationCaseResult.task_id == task_id,
                EvaluationCaseResult.case_id == case_id,
            )
        )
        return result.scalar_one_or_none()

    async def delete_results(self, task_id: str) -> None:
        results = await self.list_results(task_id)
        for item in results:
            await self.session.delete(item)
        await self.session.flush()
