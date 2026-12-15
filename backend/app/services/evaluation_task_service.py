"""评测任务业务：创建、启动、暂停/取消、报告、对比、Dashboard。"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import get_settings
from ..core.exceptions import NotFoundError
from ..core.exceptions import ValidationError as BusinessValidationError
from ..evaluation.markdown import render_markdown_report
from ..evaluation.runner import EvaluationRunner
from ..models import EvaluationTask, Project
from ..repositories.evaluation_dataset_repository import EvaluationDatasetRepository
from ..repositories.evaluation_task_repository import EvaluationTaskRepository
from ..schemas.evaluation_center import (
    AGENT_LABELS,
    DEFAULT_TOOL_NAMES,
    AgentCatalogItem,
    AgentConfigField,
    AgentKind,
    ComparisonResponse,
    ComparisonRun,
    DashboardSummary,
    EvaluationDimension,
    EvaluationTaskCreate,
    EvaluationTaskRead,
    EvaluationTaskSummary,
    PerformanceSummary,
    TrendPoint,
)

_DIMENSION_ORDER = [dimension.value for dimension in EvaluationDimension]


def _summary(task: EvaluationTask) -> EvaluationTaskSummary:
    return EvaluationTaskSummary.model_validate(task)


def _read(task: EvaluationTask) -> EvaluationTaskRead:
    return EvaluationTaskRead.model_validate(task)


class EvaluationTaskService:
    """任务编排；真正的执行委托给 ``EvaluationRunner``。"""

    def __init__(
        self,
        session: AsyncSession,
        runner: EvaluationRunner,
        project_id: uuid.UUID | None = None,
    ) -> None:
        self._session = session
        self._runner = runner
        self._project_id = project_id
        self._repo = EvaluationTaskRepository(session, project_id)
        self._datasets = EvaluationDatasetRepository(session, project_id)

    async def create(self, body: EvaluationTaskCreate) -> EvaluationTaskRead:
        project_id = self._project_id or body.project_id
        if self._project_id is not None and body.project_id != self._project_id:
            raise BusinessValidationError("评测项目与当前 API Key 项目不匹配")
        dataset = await self._datasets.get(body.dataset_id)
        if dataset is None:
            raise NotFoundError(f"评测数据集不存在：{body.dataset_id}")
        if dataset.project_id is not None and dataset.project_id != project_id:
            raise NotFoundError(f"评测数据集不存在：{body.dataset_id}")
        if dataset.project_id is None:
            dataset.project_id = project_id
        case_count = await self._datasets.count_cases(body.dataset_id, enabled_only=True)
        if case_count == 0:
            raise BusinessValidationError("数据集没有启用的测试用例")
        if await self._session.get(Project, body.project_id) is None:
            raise NotFoundError(f"项目不存在：{body.project_id}")

        settings = get_settings()
        task = EvaluationTask(
            task_id=f"evt-{uuid.uuid4().hex[:20]}",
            project_id=project_id,
            name=body.name,
            dataset_id=body.dataset_id,
            agent_kind=str(body.agent_kind),
            agent_version=body.agent_version,
            agent_model=body.agent_model or settings.deepseek_model,
            agent_config=body.agent_config,
            tool_names=body.tool_names or list(DEFAULT_TOOL_NAMES),
            dimension_weights=body.dimension_weights,
            metric_weights=body.metric_weights,
            metric_config=body.metric_config,
            pass_threshold=body.pass_threshold,
            enable_llm_judge=body.enable_llm_judge,
            judge_model=body.judge_model or settings.evaluation_judge_model,
            judge_min_confidence=body.judge_min_confidence,
            case_timeout_seconds=body.case_timeout_seconds,
            max_retries=body.max_retries,
            status="pending",
            total_cases=case_count,
        )
        await self._repo.add(task)
        await self._session.commit()
        await self._session.refresh(task)
        return _read(task)

    async def list_tasks(
        self,
        *,
        status: str | None = None,
        dataset_id: str | None = None,
        agent_kind: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[EvaluationTaskSummary]:
        tasks = await self._repo.list_tasks(
            status=status,
            dataset_id=dataset_id,
            agent_kind=agent_kind,
            limit=limit,
            offset=offset,
        )
        return [_summary(task) for task in tasks]

    async def get(self, task_id: str) -> EvaluationTaskRead:
        task = await self._repo.get(task_id)
        if task is None:
            raise NotFoundError(f"评测任务不存在：{task_id}")
        return _read(task)

    async def start(self, task_id: str) -> EvaluationTaskRead:
        task = await self._require(task_id)
        if task.status == "paused":
            raise BusinessValidationError("任务已暂停，请使用恢复接口")
        if task.status in ("queued", "running"):
            raise BusinessValidationError("任务已在执行中")
        if task.status not in ("pending", "failed", "cancelled"):
            raise BusinessValidationError(f"当前状态不可启动：{task.status}")
        if task.status in ("failed", "cancelled"):
            await self._repo.delete_results(task_id)
        task.status = "queued"
        task.progress = 0.0
        task.completed_cases = 0
        task.passed_cases = 0
        task.failed_cases = 0
        task.error_cases = 0
        task.timeout_cases = 0
        task.overall_score = None
        task.pass_rate = None
        task.report = None
        task.error_message = None
        task.started_at = None
        task.completed_at = None
        await self._session.commit()
        await self._session.refresh(task)
        self._runner.start(task_id)
        return _read(task)

    async def pause(self, task_id: str) -> EvaluationTaskRead:
        task = await self._require(task_id)
        if task.status not in ("queued", "running"):
            raise BusinessValidationError(f"当前状态不可暂停：{task.status}")
        task.status = "paused"
        await self._session.commit()
        await self._session.refresh(task)
        return _read(task)

    async def resume(self, task_id: str) -> EvaluationTaskRead:
        task = await self._require(task_id)
        if task.status != "paused":
            raise BusinessValidationError(f"当前状态不可恢复：{task.status}")
        if not self._runner.is_running(task_id):
            raise BusinessValidationError("任务执行进程已丢失，请重新创建评测任务")
        task.status = "running"
        await self._session.commit()
        await self._session.refresh(task)
        return _read(task)

    async def cancel(self, task_id: str) -> EvaluationTaskRead:
        task = await self._require(task_id)
        if task.status in ("completed", "cancelled"):
            raise BusinessValidationError(f"当前状态不可取消：{task.status}")
        task.status = "cancelled"
        task.completed_at = datetime.now(UTC)
        results = await self._repo.list_results(task_id)
        for result in results:
            if result.status in ("pending", "running"):
                result.status = "skipped"
                result.error_message = "评测任务已取消"
        await self._session.commit()
        self._runner.cancel(task_id)
        await self._session.refresh(task)
        return _read(task)

    async def delete(self, task_id: str) -> None:
        task = await self._require(task_id)
        if self._runner.is_running(task_id):
            raise BusinessValidationError("任务正在执行，请先取消")
        await self._repo.delete_results(task_id)
        await self._session.delete(task)
        await self._session.commit()

    async def results(self, task_id: str):
        await self._require(task_id)
        return await self._repo.list_results(task_id)

    async def result(self, task_id: str, result_id: str):
        await self._require(task_id)
        result = await self._repo.get_result(task_id, result_id)
        if result is None:
            raise NotFoundError(f"评测结果不存在：{result_id}")
        return result

    async def report(self, task_id: str) -> dict:
        return self._report_payload(await self._require(task_id))

    async def export_report(self, task_id: str) -> tuple[str, str, str]:
        """把报告与逐用例结果渲染为可下载的 Markdown。"""
        task = await self._require(task_id)
        report = self._report_payload(task)
        results = await self._repo.list_results(task_id)
        content = render_markdown_report(_read(task), report, results)
        return content, "text/markdown; charset=utf-8", f"{task.task_id}-report.md"

    @staticmethod
    def _report_payload(task: EvaluationTask) -> dict:
        if task.report is None:
            if task.status == "completed":
                raise BusinessValidationError("评测已完成，但报告尚未生成")
            raise BusinessValidationError("评测尚未完成，报告不可用")
        return task.report

    async def dashboard(self) -> DashboardSummary:
        recent = await self._repo.list_recent_summaries(8)
        latest = await self._repo.latest_completed()
        return DashboardSummary(
            dataset_count=len(await self._datasets.list_datasets()),
            task_count=await self._repo.count_all(),
            completed_count=await self._repo.count_completed(),
            running_count=await self._repo.count_running(),
            total_cases_evaluated=await self._repo.total_evaluated_cases(),
            latest_task=_summary(latest) if latest is not None else None,
            recent_tasks=[_summary(task) for task in recent],
        )

    async def comparison(self, task_ids: list[str]) -> ComparisonResponse:
        unique_ids = list(dict.fromkeys(task_ids))
        if len(unique_ids) < 2:
            return ComparisonResponse(
                comparable=False,
                reasons=["至少选择两个已完成的评测任务"],
                dimensions=_DIMENSION_ORDER,
            )
        tasks = await self._repo.list_completed_by_ids(unique_ids)
        found = {task.task_id for task in tasks}
        missing = [task_id for task_id in unique_ids if task_id not in found]
        if missing:
            return ComparisonResponse(
                comparable=False,
                reasons=[f"以下任务不存在或未完成：{', '.join(missing)}"],
                dimensions=_DIMENSION_ORDER,
            )
        ordered = sorted(tasks, key=lambda task: unique_ids.index(task.task_id))
        first = ordered[0]
        reasons: list[str] = []
        warnings: list[str] = []
        if any(task.dataset_id != first.dataset_id for task in ordered):
            reasons.append("参与对比的任务使用了不同数据集，结果不可比")
        if any(task.dimension_weights != first.dimension_weights for task in ordered):
            reasons.append("参与对比的任务使用了不同维度权重，评分标准不一致")
        if any(task.metric_weights != first.metric_weights for task in ordered):
            reasons.append("参与对比的任务使用了不同指标权重，评分标准不一致")
        if any(task.metric_config != first.metric_config for task in ordered):
            reasons.append("参与对比的任务使用了不同指标配置，评分标准不一致")
        reports = [task.report or {} for task in ordered]
        for key, label in (
            ("dataset_fingerprint", "实际用例快照"),
            ("scoring_fingerprint", "评分配置"),
            ("scoring_version", "评分版本"),
        ):
            values = [report.get(key) for report in reports]
            if not all(values):
                reasons.append(f"历史报告缺少{label}指纹或版本，请重新评测后再比较")
            elif len(set(values)) > 1:
                reasons.append(f"参与对比的任务使用了不同{label}，结果不可比")
        if any(task.pass_threshold != first.pass_threshold for task in ordered):
            warnings.append("任务的及格阈值不同，通过判定不可直接比较")
        if any(
            task.enable_llm_judge != first.enable_llm_judge or task.judge_model != first.judge_model
            for task in ordered
        ):
            warnings.append("任务的评审模型配置不同，语义评分标准可能存在差异")

        dataset = await self._datasets.get(first.dataset_id)
        runs = []
        for task in ordered:
            report = task.report or {}
            dimensions = report.get("dimensions") or {}
            runs.append(
                ComparisonRun(
                    task_id=task.task_id,
                    name=task.name,
                    agent_kind=task.agent_kind,
                    agent_version=task.agent_version,
                    agent_model=task.agent_model,
                    overall_score=task.overall_score,
                    pass_rate=task.pass_rate,
                    dimension_scores={
                        key: (dimensions.get(key) or {}).get("score") for key in _DIMENSION_ORDER
                    },
                    performance=PerformanceSummary.model_validate(report.get("performance") or {}),
                    completed_at=task.completed_at,
                )
            )
        best = max(
            (run for run in runs if run.overall_score is not None),
            key=lambda run: run.overall_score or 0,
            default=None,
        )
        return ComparisonResponse(
            comparable=not reasons,
            reasons=reasons,
            warnings=warnings,
            dataset_id=first.dataset_id,
            dataset_name=dataset.name if dataset is not None else None,
            dimensions=_DIMENSION_ORDER,
            runs=runs,
            best_run_id=best.task_id if best is not None and not reasons else None,
        )

    async def trend(
        self,
        *,
        dataset_id: str | None = None,
        agent_kind: str | None = None,
        agent_version: str | None = None,
        limit: int = 20,
    ) -> list[TrendPoint]:
        tasks = await self._repo.list_trend(
            dataset_id=dataset_id,
            agent_kind=agent_kind,
            agent_version=agent_version,
            limit=limit,
        )
        # Repository 取最近 N 条（倒序）；趋势图按时间正序展示。
        tasks = list(reversed(tasks))
        points: list[TrendPoint] = []
        for task in tasks:
            performance = (task.report or {}).get("performance") or {}
            points.append(
                TrendPoint(
                    task_id=task.task_id,
                    name=task.name,
                    agent_kind=task.agent_kind,
                    agent_version=task.agent_version,
                    agent_model=task.agent_model,
                    overall_score=task.overall_score,
                    pass_rate=task.pass_rate,
                    avg_duration_ms=performance.get("avg_duration_ms"),
                    p95_duration_ms=performance.get("p95_duration_ms"),
                    total_tokens=int(performance.get("total_tokens") or 0),
                    total_cost=performance.get("total_cost"),
                    completed_at=task.completed_at,
                )
            )
        return points

    def agent_catalog(self) -> list[AgentCatalogItem]:
        return [
            AgentCatalogItem(
                kind=AgentKind.REACT.value,
                label=AGENT_LABELS[AgentKind.REACT.value],
                description="单 Agent ReAct 循环，自主选择只读工具；不产出结构化计划。",
                default_tools=list(DEFAULT_TOOL_NAMES),
                supports_planning=False,
                config_fields=[
                    AgentConfigField(
                        key="system_prompt",
                        label="系统提示词",
                        description="留空时使用 AgentTrace 内置诊断提示词。",
                        type="text",
                        max_length=8000,
                    )
                ],
            ),
            AgentCatalogItem(
                kind=AgentKind.PLANNING.value,
                label=AGENT_LABELS[AgentKind.PLANNING.value],
                description="意图分析 → 计划生成 → 按步骤执行 → 有限重规划。",
                default_tools=list(DEFAULT_TOOL_NAMES),
                supports_planning=True,
                config_fields=[
                    AgentConfigField(
                        key="max_replan",
                        label="最大重规划次数",
                        description="执行步骤失败后，PlanningAgent 最多重新生成计划的次数。",
                        type="integer",
                        default=3,
                        minimum=0,
                        maximum=5,
                    )
                ],
            ),
            AgentCatalogItem(
                kind=AgentKind.MULTI_AGENT.value,
                label=AGENT_LABELS[AgentKind.MULTI_AGENT.value],
                description="Supervisor 调度 trace/error/cost 专业 Agent 并行分析后汇总。",
                default_tools=list(DEFAULT_TOOL_NAMES),
                supports_planning=True,
                config_fields=[
                    AgentConfigField(
                        key="pipeline",
                        label="使用完整诊断流程",
                        description=(
                            "启用 DiagnosisService，包括 RAG、Memory、Reflection 与有限重分析。"
                        ),
                        type="boolean",
                        default=False,
                    ),
                    AgentConfigField(
                        key="reflect",
                        label="证据复核",
                        description="在分析后检查结论是否有证据支持。",
                        type="boolean",
                        default=True,
                        visible_when={"pipeline": True},
                    ),
                    AgentConfigField(
                        key="use_retrieval",
                        label="检索知识与历史记忆",
                        description="诊断开始时检索项目知识库和历史记忆。",
                        type="boolean",
                        default=True,
                        visible_when={"pipeline": True},
                    ),
                    AgentConfigField(
                        key="max_reanalyses",
                        label="最大重分析次数",
                        description="根据 Reflection 反馈重新取证和分析的次数。",
                        type="integer",
                        default=1,
                        minimum=0,
                        maximum=3,
                        visible_when={"pipeline": True},
                    ),
                ],
            ),
        ]

    async def _require(self, task_id: str) -> EvaluationTask:
        task = await self._repo.get(task_id)
        if task is None:
            raise NotFoundError(f"评测任务不存在：{task_id}")
        return task
