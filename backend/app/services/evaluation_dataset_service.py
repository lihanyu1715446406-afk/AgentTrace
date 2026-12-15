"""评测数据集业务：CRUD、标准集导入、JSON/CSV 导入导出。"""

from __future__ import annotations

import csv
import io
import json
import uuid
from typing import Any

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.exceptions import NotFoundError
from ..core.exceptions import ValidationError as BusinessValidationError
from ..evaluation.standard_cases import (
    STANDARD_DATASET_DESCRIPTION,
    STANDARD_DATASET_ID,
    STANDARD_DATASET_NAME,
    STANDARD_EVAL_CASES,
)
from ..models import EvaluationCase, EvaluationDataset
from ..repositories.evaluation_dataset_repository import EvaluationDatasetRepository
from ..schemas.evaluation_center import (
    DatasetImportRequest,
    DatasetImportResult,
    EvaluationCaseCreate,
    EvaluationCaseRead,
    EvaluationCaseUpdate,
    EvaluationDatasetCreate,
    EvaluationDatasetDetail,
    EvaluationDatasetRead,
    EvaluationDatasetUpdate,
)

_LIST_FIELDS = (
    "expected_tool_names",
    "expected_facts",
    "expected_plan_steps",
    "expected_document_ids",
    "expected_sources",
    "expected_memory_keywords",
    "dimension_tags",
    "tags",
)

_CSV_FIELDS = [
    "case_id",
    "query",
    "expected_output",
    "golden_answer",
    "expected_task_type",
    "expected_tool_names",
    "expected_tool_args",
    "expected_facts",
    "expected_plan_steps",
    "expected_document_ids",
    "expected_sources",
    "expected_memory_keywords",
    "dimension_tags",
    "tags",
    "scenario_type",
    "enabled",
]


def _dataset_read(dataset: EvaluationDataset, case_count: int = 0) -> EvaluationDatasetRead:
    return EvaluationDatasetRead(
        dataset_id=dataset.dataset_id,
        name=dataset.name,
        description=dataset.description,
        case_count=case_count,
        created_at=dataset.created_at,
        updated_at=dataset.updated_at,
    )


def _case_read(case: EvaluationCase) -> EvaluationCaseRead:
    return EvaluationCaseRead(
        case_id=case.case_id,
        dataset_id=case.dataset_id,
        query=case.query,
        expected_output=case.expected_output,
        golden_answer=case.golden_answer,
        expected_task_type=case.expected_task_type,
        expected_tool_names=list(case.expected_tool_names or []),
        expected_tool_args=list(case.expected_tool_args or []),
        expected_facts=list(case.expected_facts or []),
        expected_plan_steps=list(case.expected_plan_steps or []),
        expected_document_ids=list(case.expected_document_ids or []),
        expected_sources=list(case.expected_sources or []),
        expected_memory_keywords=list(case.expected_memory_keywords or []),
        dimension_tags=[str(item) for item in (case.dimension_tags or [])],
        tags=list(case.tags or []),
        scenario_type=case.scenario_type,
        metadata=case.metadata_,
        enabled=case.enabled,
        created_at=case.created_at,
        updated_at=case.updated_at,
    )


def _apply_case_body(
    case: EvaluationCase, body: EvaluationCaseCreate | EvaluationCaseUpdate
) -> None:
    data = body.model_dump(exclude_unset=True)
    for field in _LIST_FIELDS:
        if field in data and data[field] is not None:
            data[field] = [str(item) for item in data[field]]
    if "expected_tool_args" in data and data["expected_tool_args"] is not None:
        data["expected_tool_args"] = [
            item.model_dump() if hasattr(item, "model_dump") else item
            for item in data["expected_tool_args"]
        ]
    if "scenario_type" in data and data["scenario_type"] is not None:
        data["scenario_type"] = str(data["scenario_type"])
    if "metadata" in data:
        case.metadata_ = data.pop("metadata")
    for field, value in data.items():
        if value is not None and hasattr(case, field):
            setattr(case, field, value)


class EvaluationDatasetService:
    """数据集与用例的业务服务。"""

    def __init__(self, session: AsyncSession, project_id: uuid.UUID | None = None) -> None:
        self._session = session
        self._project_id = project_id
        self._repo = EvaluationDatasetRepository(session, project_id)

    async def list_datasets(self) -> list[EvaluationDatasetRead]:
        datasets = await self._repo.list_datasets()
        return [
            _dataset_read(dataset, await self._repo.count_cases(dataset.dataset_id))
            for dataset in datasets
        ]

    async def get(self, dataset_id: str) -> EvaluationDatasetDetail:
        dataset = await self._repo.get(dataset_id)
        if dataset is None:
            raise NotFoundError(f"评测数据集不存在：{dataset_id}")
        cases = await self._repo.list_cases(dataset_id)
        return EvaluationDatasetDetail(
            dataset=_dataset_read(dataset, len(cases)),
            cases=[_case_read(case) for case in cases],
        )

    async def create(self, body: EvaluationDatasetCreate) -> EvaluationDatasetRead:
        if await self._repo.get_by_name(body.name) is not None:
            raise BusinessValidationError(f"数据集名称已存在：{body.name}")
        dataset = EvaluationDataset(
            dataset_id=f"ds-{uuid.uuid4().hex[:12]}",
            project_id=self._project_id,
            name=body.name,
            description=body.description,
        )
        await self._repo.add(dataset)
        await self._session.commit()
        await self._session.refresh(dataset)
        return _dataset_read(dataset, 0)

    async def update(self, dataset_id: str, body: EvaluationDatasetUpdate) -> EvaluationDatasetRead:
        dataset = await self._repo.get(dataset_id)
        if dataset is None:
            raise NotFoundError(f"评测数据集不存在：{dataset_id}")
        data = body.model_dump(exclude_unset=True)
        if "name" in data and data["name"] and data["name"] != dataset.name:
            if await self._repo.get_by_name(data["name"]) is not None:
                raise BusinessValidationError(f"数据集名称已存在：{data['name']}")
        for field, value in data.items():
            if value is not None:
                setattr(dataset, field, value)
        await self._session.commit()
        await self._session.refresh(dataset)
        return _dataset_read(dataset, await self._repo.count_cases(dataset_id))

    async def delete(self, dataset_id: str) -> None:
        dataset = await self._repo.get(dataset_id)
        if dataset is None:
            raise NotFoundError(f"评测数据集不存在：{dataset_id}")
        for case in await self._repo.list_cases(dataset_id):
            await self._repo.delete_case(case)
        await self._repo.delete(dataset)
        await self._session.commit()

    async def list_cases(self, dataset_id: str) -> list[EvaluationCaseRead]:
        if await self._repo.get(dataset_id) is None:
            raise NotFoundError(f"评测数据集不存在：{dataset_id}")
        return [_case_read(case) for case in await self._repo.list_cases(dataset_id)]

    async def add_case(self, dataset_id: str, body: EvaluationCaseCreate) -> EvaluationCaseRead:
        if await self._repo.get(dataset_id) is None:
            raise NotFoundError(f"评测数据集不存在：{dataset_id}")
        case_id = body.case_id or f"case-{uuid.uuid4().hex[:12]}"
        if await self._repo.get_case(dataset_id, case_id) is not None:
            raise BusinessValidationError(f"用例 ID 已存在：{case_id}")
        case = EvaluationCase(
            case_id=case_id,
            dataset_id=dataset_id,
            query=body.query,
            scenario_type=str(body.scenario_type),
            enabled=body.enabled,
        )
        _apply_case_body(case, body)
        await self._repo.add_case(case)
        await self._session.commit()
        await self._session.refresh(case)
        return _case_read(case)

    async def update_case(
        self, dataset_id: str, case_id: str, body: EvaluationCaseUpdate
    ) -> EvaluationCaseRead:
        if await self._repo.get(dataset_id) is None:
            raise NotFoundError(f"评测数据集不存在：{dataset_id}")
        case = await self._repo.get_case(dataset_id, case_id)
        if case is None:
            raise NotFoundError(f"用例不存在：{dataset_id}/{case_id}")
        _apply_case_body(case, body)
        await self._session.commit()
        await self._session.refresh(case)
        return _case_read(case)

    async def delete_case(self, dataset_id: str, case_id: str) -> None:
        if await self._repo.get(dataset_id) is None:
            raise NotFoundError(f"评测数据集不存在：{dataset_id}")
        case = await self._repo.get_case(dataset_id, case_id)
        if case is None:
            raise NotFoundError(f"用例不存在：{dataset_id}/{case_id}")
        await self._repo.delete_case(case)
        await self._session.commit()

    async def seed_standard(self) -> EvaluationDatasetRead:
        """幂等导入标准评测集（只建数据集/用例，不生成任何评测结果）。"""
        scoped_id = (
            f"{STANDARD_DATASET_ID}-{self._project_id.hex}"
            if self._project_id is not None
            else STANDARD_DATASET_ID
        )
        dataset = await self._repo.get(scoped_id)
        if dataset is None:
            dataset = EvaluationDataset(
                dataset_id=scoped_id,
                project_id=self._project_id,
                name=STANDARD_DATASET_NAME,
                description=STANDARD_DATASET_DESCRIPTION,
            )
            await self._repo.add(dataset)
        for raw in STANDARD_EVAL_CASES:
            body = EvaluationCaseCreate(**raw)
            case = await self._repo.get_case(scoped_id, body.case_id or "")
            if case is None:
                case = EvaluationCase(
                    case_id=body.case_id or f"case-{uuid.uuid4().hex[:12]}",
                    dataset_id=scoped_id,
                    query=body.query,
                    scenario_type=str(body.scenario_type),
                    enabled=body.enabled,
                )
                _apply_case_body(case, body)
                await self._repo.add_case(case)
            else:
                _apply_case_body(case, body)
        await self._session.commit()
        await self._session.refresh(dataset)
        return _dataset_read(dataset, await self._repo.count_cases(scoped_id))

    async def import_cases(
        self, dataset_id: str, request: DatasetImportRequest
    ) -> DatasetImportResult:
        dataset = await self._repo.get(dataset_id)
        if dataset is None:
            raise NotFoundError(f"评测数据集不存在：{dataset_id}")
        try:
            rows = self._parse_import(request)
        except (ValueError, json.JSONDecodeError) as exc:
            raise BusinessValidationError(f"导入内容解析失败：{exc}") from exc

        created = updated = skipped = 0
        errors: list[str] = []
        for index, row in enumerate(rows, start=1):
            try:
                body = EvaluationCaseCreate(**row)
            except (ValidationError, TypeError) as exc:
                errors.append(f"第 {index} 行校验失败：{exc}")
                continue
            case_id = body.case_id or f"case-{uuid.uuid4().hex[:12]}"
            existing = await self._repo.get_case(dataset_id, case_id)
            if existing is not None:
                if request.mode == "append":
                    skipped += 1
                    continue
                _apply_case_body(existing, body)
                updated += 1
            else:
                case = EvaluationCase(
                    case_id=case_id,
                    dataset_id=dataset_id,
                    query=body.query,
                    scenario_type=str(body.scenario_type),
                    enabled=body.enabled,
                )
                _apply_case_body(case, body)
                await self._repo.add_case(case)
                created += 1
        await self._session.commit()
        await self._session.refresh(dataset)
        return DatasetImportResult(
            created=created,
            updated=updated,
            skipped=skipped,
            errors=errors,
            dataset=_dataset_read(dataset, await self._repo.count_cases(dataset_id)),
        )

    def _parse_import(self, request: DatasetImportRequest) -> list[dict]:
        if request.format == "json":
            parsed = json.loads(request.content)
            if isinstance(parsed, dict):
                parsed = parsed.get("cases", [])
            if not isinstance(parsed, list):
                raise ValueError("JSON 必须是用例数组，或包含 cases 数组的对象")
            rows = [self._normalize_row(item) for item in parsed if isinstance(item, dict)]
        else:
            reader = csv.DictReader(io.StringIO(request.content))
            rows = []
            for raw in reader:
                row: dict[str, Any] = {}
                for key, value in raw.items():
                    if key is None or value is None or value == "":
                        continue
                    if key in _LIST_FIELDS:
                        row[key] = self._split_list(value)
                    elif key == "expected_tool_args":
                        row[key] = json.loads(value)
                    elif key == "metadata":
                        row[key] = json.loads(value)
                    elif key == "enabled":
                        row[key] = value.strip().lower() in ("1", "true", "yes", "y")
                    else:
                        row[key] = value
                rows.append(row)
        return rows

    @staticmethod
    def _normalize_row(item: dict) -> dict:
        row = dict(item)
        if "case_id" not in row and "sample_id" in row:
            row["case_id"] = row.pop("sample_id")
        return row

    @staticmethod
    def _split_list(value: str) -> list[str]:
        text = value.strip()
        if not text:
            return []
        if text.startswith("["):
            parsed = json.loads(text)
            return [str(item) for item in parsed]
        return [part.strip() for part in text.split("|") if part.strip()]

    async def export_cases(self, dataset_id: str, fmt: str) -> tuple[str, str, str]:
        detail = await self.get(dataset_id)
        if fmt == "csv":
            buffer = io.StringIO()
            writer = csv.DictWriter(buffer, fieldnames=_CSV_FIELDS)
            writer.writeheader()
            for case in detail.cases:
                payload = case.model_dump(mode="json")
                row: dict[str, Any] = {}
                for field in _CSV_FIELDS:
                    value = payload.get(field)
                    if isinstance(value, (list, dict)):
                        row[field] = json.dumps(value, ensure_ascii=False)
                    elif value is None:
                        row[field] = ""
                    else:
                        row[field] = value
                writer.writerow(row)
            return (
                buffer.getvalue(),
                "text/csv; charset=utf-8",
                f"{dataset_id}.csv",
            )
        content = json.dumps(
            [case.model_dump(mode="json") for case in detail.cases],
            ensure_ascii=False,
            indent=2,
        )
        return content, "application/json; charset=utf-8", f"{dataset_id}.json"
