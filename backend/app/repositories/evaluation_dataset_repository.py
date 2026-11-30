"""评测数据集与用例的持久化仓库。"""

from __future__ import annotations

from sqlalchemy import func, select

from ..models import EvaluationCase, EvaluationDataset
from .base import BaseRepository


class EvaluationDatasetRepository(BaseRepository):
    """数据集与用例的 CRUD；事务提交由 Service 层负责。"""

    async def list_datasets(self) -> list[EvaluationDataset]:
        result = await self.session.execute(
            select(EvaluationDataset).order_by(EvaluationDataset.created_at.desc())
        )
        return list(result.scalars().all())

    async def get(self, dataset_id: str) -> EvaluationDataset | None:
        result = await self.session.execute(
            select(EvaluationDataset).where(EvaluationDataset.dataset_id == dataset_id)
        )
        return result.scalar_one_or_none()

    async def get_by_name(self, name: str) -> EvaluationDataset | None:
        result = await self.session.execute(
            select(EvaluationDataset).where(EvaluationDataset.name == name)
        )
        return result.scalar_one_or_none()

    async def add(self, dataset: EvaluationDataset) -> EvaluationDataset:
        self.session.add(dataset)
        await self.session.flush()
        return dataset

    async def delete(self, dataset: EvaluationDataset) -> None:
        await self.session.delete(dataset)

    async def count_cases(self, dataset_id: str, *, enabled_only: bool = False) -> int:
        stmt = (
            select(func.count())
            .select_from(EvaluationCase)
            .where(EvaluationCase.dataset_id == dataset_id)
        )
        if enabled_only:
            stmt = stmt.where(EvaluationCase.enabled.is_(True))
        return int(await self.session.scalar(stmt) or 0)

    async def list_cases(
        self, dataset_id: str, *, enabled_only: bool = False
    ) -> list[EvaluationCase]:
        stmt = (
            select(EvaluationCase)
            .where(EvaluationCase.dataset_id == dataset_id)
            .order_by(EvaluationCase.created_at.asc())
        )
        if enabled_only:
            stmt = stmt.where(EvaluationCase.enabled.is_(True))
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_case(self, dataset_id: str, case_id: str) -> EvaluationCase | None:
        result = await self.session.execute(
            select(EvaluationCase).where(
                EvaluationCase.dataset_id == dataset_id,
                EvaluationCase.case_id == case_id,
            )
        )
        return result.scalar_one_or_none()

    async def add_case(self, case: EvaluationCase) -> EvaluationCase:
        self.session.add(case)
        await self.session.flush()
        return case

    async def delete_case(self, case: EvaluationCase) -> None:
        await self.session.delete(case)
