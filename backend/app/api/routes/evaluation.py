"""Evaluation Center API：数据集、用例、异步评测任务、报告与版本对比。

同时保留 M6 的 ``GET /evaluation/dataset`` 只读接口，避免旧前端/脚本失效。
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from ...core.database import get_db
from ...evaluation import STANDARD_DATASET
from ...evaluation.runner import EvaluationRunner
from ...schemas import EvaluationDataset
from ...schemas.evaluation_center import (
    AgentCatalogItem,
    ComparisonResponse,
    DashboardSummary,
    DatasetImportRequest,
    DatasetImportResult,
    EvaluationCaseCreate,
    EvaluationCaseRead,
    EvaluationCaseResultRead,
    EvaluationCaseUpdate,
    EvaluationDatasetCreate,
    EvaluationDatasetDetail,
    EvaluationDatasetRead,
    EvaluationDatasetUpdate,
    EvaluationTaskCreate,
    EvaluationTaskRead,
    EvaluationTaskSummary,
    TrendPoint,
)
from ...services.evaluation_dataset_service import EvaluationDatasetService
from ...services.evaluation_task_service import EvaluationTaskService
from ..dependencies import authenticate_project, get_evaluation_runner

router = APIRouter(prefix="/evaluation", tags=["evaluation"])

_METRICS = {
    "task_type_accuracy": "意图分类准确率（0~1）",
    "tool_coverage": "期望工具覆盖比例（0~1）",
    "fact_coverage": "关键事实覆盖比例（0~1）",
    "passed": "综合判定通过（意图 + 工具 + 事实全覆盖）",
    "evaluation_mode": "deterministic（精确匹配）或 llm_judge（LLM-as-judge）",
}


def _dataset_service(db: AsyncSession, project_id: uuid.UUID) -> EvaluationDatasetService:
    return EvaluationDatasetService(db, project_id)


def _task_service(
    db: AsyncSession, runner: EvaluationRunner, project_id: uuid.UUID
) -> EvaluationTaskService:
    return EvaluationTaskService(db, runner, project_id)


@router.get("/dataset", response_model=EvaluationDataset)
async def get_legacy_dataset() -> EvaluationDataset:
    """兼容 M6：返回内存标准测试集与指标说明。"""
    return EvaluationDataset(dataset_name="standard", metrics=_METRICS, samples=STANDARD_DATASET)


# ---- 元信息 ----
@router.get("/agents", response_model=list[AgentCatalogItem])
async def list_agents(
    project_id: uuid.UUID = Depends(authenticate_project),
    db: AsyncSession = Depends(get_db),
    runner: EvaluationRunner = Depends(get_evaluation_runner),
) -> list[AgentCatalogItem]:
    return _task_service(db, runner, project_id).agent_catalog()


@router.get("/dashboard", response_model=DashboardSummary)
async def get_dashboard(
    project_id: uuid.UUID = Depends(authenticate_project),
    db: AsyncSession = Depends(get_db),
    runner: EvaluationRunner = Depends(get_evaluation_runner),
) -> DashboardSummary:
    return await _task_service(db, runner, project_id).dashboard()


# ---- 数据集 ----
@router.get("/datasets", response_model=list[EvaluationDatasetRead])
async def list_datasets(
    project_id: uuid.UUID = Depends(authenticate_project),
    db: AsyncSession = Depends(get_db),
) -> list[EvaluationDatasetRead]:
    return await _dataset_service(db, project_id).list_datasets()


@router.post("/datasets", response_model=EvaluationDatasetRead, status_code=status.HTTP_201_CREATED)
async def create_dataset(
    body: EvaluationDatasetCreate,
    project_id: uuid.UUID = Depends(authenticate_project),
    db: AsyncSession = Depends(get_db),
) -> EvaluationDatasetRead:
    return await _dataset_service(db, project_id).create(body)


@router.post("/datasets/seed-standard", response_model=EvaluationDatasetRead)
async def seed_standard_dataset(
    project_id: uuid.UUID = Depends(authenticate_project),
    db: AsyncSession = Depends(get_db),
) -> EvaluationDatasetRead:
    """幂等导入标准评测集（只创建数据集/用例，不生成评测结果）。"""
    return await _dataset_service(db, project_id).seed_standard()


@router.get("/datasets/{dataset_id}", response_model=EvaluationDatasetDetail)
async def get_dataset(
    dataset_id: str,
    project_id: uuid.UUID = Depends(authenticate_project),
    db: AsyncSession = Depends(get_db),
) -> EvaluationDatasetDetail:
    return await _dataset_service(db, project_id).get(dataset_id)


@router.patch("/datasets/{dataset_id}", response_model=EvaluationDatasetRead)
async def update_dataset(
    dataset_id: str,
    body: EvaluationDatasetUpdate,
    project_id: uuid.UUID = Depends(authenticate_project),
    db: AsyncSession = Depends(get_db),
) -> EvaluationDatasetRead:
    return await _dataset_service(db, project_id).update(dataset_id, body)


@router.delete("/datasets/{dataset_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_dataset(
    dataset_id: str,
    project_id: uuid.UUID = Depends(authenticate_project),
    db: AsyncSession = Depends(get_db),
) -> Response:
    await _dataset_service(db, project_id).delete(dataset_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/datasets/{dataset_id}/cases", response_model=list[EvaluationCaseRead])
async def list_cases(
    dataset_id: str,
    project_id: uuid.UUID = Depends(authenticate_project),
    db: AsyncSession = Depends(get_db),
) -> list[EvaluationCaseRead]:
    return await _dataset_service(db, project_id).list_cases(dataset_id)


@router.post(
    "/datasets/{dataset_id}/cases",
    response_model=EvaluationCaseRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_case(
    dataset_id: str,
    body: EvaluationCaseCreate,
    project_id: uuid.UUID = Depends(authenticate_project),
    db: AsyncSession = Depends(get_db),
) -> EvaluationCaseRead:
    return await _dataset_service(db, project_id).add_case(dataset_id, body)


@router.patch("/datasets/{dataset_id}/cases/{case_id}", response_model=EvaluationCaseRead)
async def update_case(
    dataset_id: str,
    case_id: str,
    body: EvaluationCaseUpdate,
    project_id: uuid.UUID = Depends(authenticate_project),
    db: AsyncSession = Depends(get_db),
) -> EvaluationCaseRead:
    return await _dataset_service(db, project_id).update_case(dataset_id, case_id, body)


@router.delete(
    "/datasets/{dataset_id}/cases/{case_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_case(
    dataset_id: str,
    case_id: str,
    project_id: uuid.UUID = Depends(authenticate_project),
    db: AsyncSession = Depends(get_db),
) -> Response:
    await _dataset_service(db, project_id).delete_case(dataset_id, case_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/datasets/{dataset_id}/import", response_model=DatasetImportResult)
async def import_cases(
    dataset_id: str,
    body: DatasetImportRequest,
    project_id: uuid.UUID = Depends(authenticate_project),
    db: AsyncSession = Depends(get_db),
) -> DatasetImportResult:
    return await _dataset_service(db, project_id).import_cases(dataset_id, body)


@router.get("/datasets/{dataset_id}/export")
async def export_cases(
    dataset_id: str,
    format: str = Query(default="json", pattern="^(json|csv)$"),
    project_id: uuid.UUID = Depends(authenticate_project),
    db: AsyncSession = Depends(get_db),
) -> Response:
    content, media_type, filename = await _dataset_service(db, project_id).export_cases(
        dataset_id, format
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ---- 评测任务 ----
@router.post("/tasks", response_model=EvaluationTaskRead, status_code=status.HTTP_201_CREATED)
async def create_task(
    body: EvaluationTaskCreate,
    project_id: uuid.UUID = Depends(authenticate_project),
    db: AsyncSession = Depends(get_db),
    runner: EvaluationRunner = Depends(get_evaluation_runner),
) -> EvaluationTaskRead:
    if body.project_id != project_id:
        from fastapi import HTTPException

        raise HTTPException(status_code=403, detail="评测项目与 API Key 项目不匹配")
    return await _task_service(db, runner, project_id).create(body)


@router.get("/tasks", response_model=list[EvaluationTaskSummary])
async def list_tasks(
    status_filter: str | None = Query(default=None, alias="status"),
    dataset_id: str | None = None,
    agent_kind: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    project_id: uuid.UUID = Depends(authenticate_project),
    db: AsyncSession = Depends(get_db),
    runner: EvaluationRunner = Depends(get_evaluation_runner),
) -> list[EvaluationTaskSummary]:
    return await _task_service(db, runner, project_id).list_tasks(
        status=status_filter,
        dataset_id=dataset_id,
        agent_kind=agent_kind,
        limit=limit,
        offset=offset,
    )


@router.get("/tasks/{task_id}", response_model=EvaluationTaskRead)
async def get_task(
    task_id: str,
    project_id: uuid.UUID = Depends(authenticate_project),
    db: AsyncSession = Depends(get_db),
    runner: EvaluationRunner = Depends(get_evaluation_runner),
) -> EvaluationTaskRead:
    return await _task_service(db, runner, project_id).get(task_id)


@router.post("/tasks/{task_id}/start", response_model=EvaluationTaskRead)
async def start_task(
    task_id: str,
    project_id: uuid.UUID = Depends(authenticate_project),
    db: AsyncSession = Depends(get_db),
    runner: EvaluationRunner = Depends(get_evaluation_runner),
) -> EvaluationTaskRead:
    return await _task_service(db, runner, project_id).start(task_id)


@router.post("/tasks/{task_id}/pause", response_model=EvaluationTaskRead)
async def pause_task(
    task_id: str,
    project_id: uuid.UUID = Depends(authenticate_project),
    db: AsyncSession = Depends(get_db),
    runner: EvaluationRunner = Depends(get_evaluation_runner),
) -> EvaluationTaskRead:
    return await _task_service(db, runner, project_id).pause(task_id)


@router.post("/tasks/{task_id}/resume", response_model=EvaluationTaskRead)
async def resume_task(
    task_id: str,
    project_id: uuid.UUID = Depends(authenticate_project),
    db: AsyncSession = Depends(get_db),
    runner: EvaluationRunner = Depends(get_evaluation_runner),
) -> EvaluationTaskRead:
    return await _task_service(db, runner, project_id).resume(task_id)


@router.post("/tasks/{task_id}/cancel", response_model=EvaluationTaskRead)
async def cancel_task(
    task_id: str,
    project_id: uuid.UUID = Depends(authenticate_project),
    db: AsyncSession = Depends(get_db),
    runner: EvaluationRunner = Depends(get_evaluation_runner),
) -> EvaluationTaskRead:
    return await _task_service(db, runner, project_id).cancel(task_id)


@router.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(
    task_id: str,
    project_id: uuid.UUID = Depends(authenticate_project),
    db: AsyncSession = Depends(get_db),
    runner: EvaluationRunner = Depends(get_evaluation_runner),
) -> Response:
    await _task_service(db, runner, project_id).delete(task_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/tasks/{task_id}/results", response_model=list[EvaluationCaseResultRead])
async def list_task_results(
    task_id: str,
    project_id: uuid.UUID = Depends(authenticate_project),
    db: AsyncSession = Depends(get_db),
    runner: EvaluationRunner = Depends(get_evaluation_runner),
) -> list[EvaluationCaseResultRead]:
    results = await _task_service(db, runner, project_id).results(task_id)
    return [EvaluationCaseResultRead.model_validate(result) for result in results]


@router.get("/tasks/{task_id}/results/{result_id}", response_model=EvaluationCaseResultRead)
async def get_task_result(
    task_id: str,
    result_id: str,
    project_id: uuid.UUID = Depends(authenticate_project),
    db: AsyncSession = Depends(get_db),
    runner: EvaluationRunner = Depends(get_evaluation_runner),
) -> EvaluationCaseResultRead:
    result = await _task_service(db, runner, project_id).result(task_id, result_id)
    return EvaluationCaseResultRead.model_validate(result)


@router.get("/tasks/{task_id}/report")
async def get_task_report(
    task_id: str,
    project_id: uuid.UUID = Depends(authenticate_project),
    db: AsyncSession = Depends(get_db),
    runner: EvaluationRunner = Depends(get_evaluation_runner),
) -> dict:
    return await _task_service(db, runner, project_id).report(task_id)


@router.get("/tasks/{task_id}/export")
async def export_task_report(
    task_id: str,
    project_id: uuid.UUID = Depends(authenticate_project),
    db: AsyncSession = Depends(get_db),
    runner: EvaluationRunner = Depends(get_evaluation_runner),
) -> Response:
    """下载 Markdown 评测报告（总览、七维、逐用例结果）。"""
    content, media_type, filename = await _task_service(db, runner, project_id).export_report(
        task_id
    )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ---- 对比与趋势 ----
@router.get("/comparison", response_model=ComparisonResponse)
async def compare_tasks(
    task_ids: list[str] = Query(default=[]),
    project_id: uuid.UUID = Depends(authenticate_project),
    db: AsyncSession = Depends(get_db),
    runner: EvaluationRunner = Depends(get_evaluation_runner),
) -> ComparisonResponse:
    return await _task_service(db, runner, project_id).comparison(task_ids)


@router.get("/trend", response_model=list[TrendPoint])
async def get_trend(
    dataset_id: str | None = None,
    agent_kind: str | None = None,
    agent_version: str | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    project_id: uuid.UUID = Depends(authenticate_project),
    db: AsyncSession = Depends(get_db),
    runner: EvaluationRunner = Depends(get_evaluation_runner),
) -> list[TrendPoint]:
    return await _task_service(db, runner, project_id).trend(
        dataset_id=dataset_id,
        agent_kind=agent_kind,
        agent_version=agent_version,
        limit=limit,
    )
