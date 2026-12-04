"""异步评测执行器：顺序跑用例、更新进度、写 Trace、聚合报告。

设计取舍：
- 进程内 asyncio 后台任务（现有栈没有 Celery/Redis），不阻塞 API 请求；
- 用例顺序执行，便于进度、限流与成本控制；
- 暂停在用例之间生效，取消可立即取消 asyncio.Task；
- 服务重启时由 ``reconcile_interrupted_tasks`` 把未完成任务标记为中断，避免状态悬空。
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from datetime import UTC, datetime
from typing import Any, Protocol

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ..core.database import async_session_factory
from ..core.llm import get_judge_llm
from ..models import EvaluationCaseResult, EvaluationTask
from ..repositories.evaluation_dataset_repository import EvaluationDatasetRepository
from ..repositories.evaluation_task_repository import EvaluationTaskRepository
from ..schemas.evaluation_center import (
    EvaluationCaseRead,
    EvaluationCaseResultRead,
    EvaluationCaseStatus,
    EvaluationTaskRead,
    ExecutionEvidence,
    JudgeVerdict,
    RecommendationResult,
)
from .agent_factory import build_task_runtime, run_agent
from .instrumentation import UsageCollector
from .judge import generate_recommendations, judge_case
from .metrics import (
    compute_case_metrics,
    compute_case_overall,
    score_case_dimensions,
)
from .report import (
    build_report,
    report_summary_for_llm,
    rule_based_recommendations,
)
from .trace_writer import write_evaluation_trace

logger = logging.getLogger(__name__)


class CaseExecutor(Protocol):
    """执行一条用例 + 评审 + 建议的抽象，便于测试注入假执行器。"""

    warnings: list[str]

    def reset(self) -> None: ...

    async def execute(self, case: EvaluationCaseRead) -> ExecutionEvidence: ...

    async def judge(
        self, case: EvaluationCaseRead, evidence: ExecutionEvidence
    ) -> tuple[JudgeVerdict | None, str | None]: ...

    def agent_usage(self) -> dict: ...

    def judge_usage(self) -> dict: ...

    def trace_parts(self) -> tuple[list, list]: ...

    async def recommend(self, summary: dict) -> tuple[list[str], str | None]: ...

    def recommendation_usage(self) -> dict: ...

    async def close(self) -> None: ...


class LLMCaseExecutor:
    """真实执行器：复用现有 Agent、独立评审模型、回调取证。"""

    def __init__(
        self,
        task: EvaluationTaskRead,
        session_factory: async_sessionmaker[AsyncSession],
    ) -> None:
        self.task = task
        self.collector = UsageCollector(default_model=task.agent_model)
        self.runtime = build_task_runtime(
            task, session_factory=session_factory, collector=self.collector
        )
        self.warnings = list(self.runtime.warnings)
        self.judge_collector = UsageCollector(default_model=task.judge_model)
        self.judge_llm = None
        if task.enable_llm_judge:
            try:
                self.judge_llm = get_judge_llm(
                    model=task.judge_model, callbacks=[self.judge_collector]
                )
            except Exception as exc:
                self.warnings.append(f"评审模型不可用，语义指标将标记为 N/A：{exc}")
        self.recommend_collector = UsageCollector(default_model=task.judge_model)
        self.recommend_llm = None
        try:
            self.recommend_llm = get_judge_llm(
                model=task.judge_model, callbacks=[self.recommend_collector]
            )
        except Exception as exc:
            self.warnings.append(f"报告建议模型不可用，将回退到规则建议：{exc}")

    def reset(self) -> None:
        self.collector.reset()
        self.judge_collector.reset()

    async def execute(self, case: EvaluationCaseRead) -> ExecutionEvidence:
        return await run_agent(self.runtime, agent_kind=self.task.agent_kind, query=case.query)

    async def judge(
        self, case: EvaluationCaseRead, evidence: ExecutionEvidence
    ) -> tuple[JudgeVerdict | None, str | None]:
        if self.judge_llm is None:
            return None, "未启用 LLM 评审或评审模型不可用"
        if evidence.error and not evidence.answer:
            return None, "用例执行失败且没有答案，跳过语义评审"
        return await judge_case(self.judge_llm, case=case, evidence=evidence)

    def agent_usage(self) -> dict:
        return self.collector.usage_summary()

    def judge_usage(self) -> dict:
        return self.judge_collector.usage_summary()

    def trace_parts(self) -> tuple[list, list]:
        return self.collector.llm_calls, self.collector.tool_calls

    async def recommend(self, summary: dict) -> tuple[list[str], str | None]:
        if self.recommend_llm is None:
            return [], "未启用建议模型"
        return await generate_recommendations(self.recommend_llm, summary=summary)

    def recommendation_usage(self) -> dict:
        return self.recommend_collector.usage_summary()

    async def close(self) -> None:
        await self.runtime.close()


class EvaluationRunner:
    """评测任务后台执行器（单进程）。"""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession] = async_session_factory,
        *,
        executor_factory: Any | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._executor_factory = executor_factory or (
            lambda task: LLMCaseExecutor(task, session_factory)
        )
        self._jobs: dict[str, asyncio.Task] = {}

    # ---- 生命周期 ----
    def start(self, task_id: str) -> None:
        existing = self._jobs.get(task_id)
        if existing is not None and not existing.done():
            return
        job = asyncio.create_task(self.run_task(task_id), name=f"evaluation:{task_id}")
        self._jobs[task_id] = job
        job.add_done_callback(lambda _: self._jobs.pop(task_id, None))

    def cancel(self, task_id: str) -> None:
        job = self._jobs.get(task_id)
        if job is not None and not job.done():
            job.cancel()

    def is_running(self, task_id: str) -> bool:
        job = self._jobs.get(task_id)
        return job is not None and not job.done()

    async def run_task(self, task_id: str) -> None:
        task = await self._load_task(task_id)
        if task is None:
            return
        dataset_name, cases = await self._load_dataset(task)
        if not cases:
            await self._mark_failed(task_id, "数据集没有启用的测试用例")
            return
        executor: CaseExecutor | None = None
        try:
            task.status = "running"
            task.total_cases = len(cases)
            task.progress = 0.0
            task.completed_cases = 0
            task.passed_cases = 0
            task.failed_cases = 0
            task.error_cases = 0
            task.timeout_cases = 0
            task.started_at = datetime.now(UTC)
            await self._save_task(task)
            await self._prepare_results(task_id, cases)

            executor = self._executor_factory(_task_read(task))
            processed = 0
            passed = 0
            quality_failed = 0
            errors = 0
            timeouts = 0
            for case in cases:
                action = await self._wait_for_control(task_id)
                if action != "continue":
                    await self._mark_cancelled(task_id, case.case_id)
                    return
                result = await self._run_case(task, case, executor)
                processed += 1
                if result.passed is True:
                    passed += 1
                elif result.status == EvaluationCaseStatus.COMPLETED.value:
                    quality_failed += 1
                elif result.status == EvaluationCaseStatus.TIMEOUT.value:
                    timeouts += 1
                else:
                    errors += 1
                await self._update_progress(
                    task_id,
                    processed=processed,
                    total=len(cases),
                    passed=passed,
                    quality_failed=quality_failed,
                    errors=errors,
                    timeouts=timeouts,
                )

            await self._finalize(
                task_id,
                dataset_name=dataset_name,
                executor=executor,
            )
        except asyncio.CancelledError:
            await self._mark_cancelled(task_id)
            raise
        except Exception as exc:
            logger.exception("评测任务执行失败 task_id=%s", task_id)
            await self._mark_failed(task_id, str(exc))
        finally:
            if executor is not None:
                try:
                    await executor.close()
                except Exception:
                    logger.exception("关闭评测执行器失败 task_id=%s", task_id)

    # ---- 单用例 ----
    async def _run_case(
        self,
        task: EvaluationTask,
        case: EvaluationCaseRead,
        executor: CaseExecutor,
    ) -> EvaluationCaseResultRead:
        result_id = f"evr-{uuid.uuid4().hex[:20]}"
        started_at = datetime.now(UTC)
        started_perf = time.perf_counter()
        attempts: list[dict] = []
        evidence: ExecutionEvidence | None = None
        last_error: str | None = None
        last_timeout = False
        trace_error: str | None = None

        await self._set_result_running(task.task_id, case.case_id, started_at)
        for attempt in range(1, task.max_retries + 2):
            executor.reset()
            attempt_start = time.perf_counter()
            try:
                evidence = await asyncio.wait_for(
                    executor.execute(case), timeout=task.case_timeout_seconds
                )
                attempts.append(
                    {
                        "attempt": attempt,
                        "status": "success",
                        "duration_ms": int((time.perf_counter() - attempt_start) * 1000),
                        "usage": executor.agent_usage(),
                    }
                )
                last_error = None
                last_timeout = False
                break
            except TimeoutError:
                last_error = f"用例执行超时（{task.case_timeout_seconds}s）"
                last_timeout = True
                attempts.append(
                    {
                        "attempt": attempt,
                        "status": "timeout",
                        "error": last_error,
                        "duration_ms": int((time.perf_counter() - attempt_start) * 1000),
                        "usage": executor.agent_usage(),
                    }
                )
            except Exception as exc:
                last_error = str(exc)
                last_timeout = False
                attempts.append(
                    {
                        "attempt": attempt,
                        "status": "error",
                        "error": last_error,
                        "duration_ms": int((time.perf_counter() - attempt_start) * 1000),
                        "usage": executor.agent_usage(),
                    }
                )
                logger.warning(
                    "用例执行失败 task_id=%s case_id=%s attempt=%s: %s",
                    task.task_id,
                    case.case_id,
                    attempt,
                    exc,
                )

        duration_ms = int((time.perf_counter() - started_perf) * 1000)
        if evidence is None:
            evidence = ExecutionEvidence(
                answer="",
                error=last_error,
                timed_out=last_timeout,
                duration_ms=duration_ms,
            )
        if evidence.duration_ms is None:
            evidence.duration_ms = duration_ms
        execution_ok = evidence.error is None and not evidence.timed_out
        # Trace 只覆盖 Agent 执行区间；评审/建议是独立模型调用，不计入 Agent 证据时长。
        execution_ended_at = datetime.now(UTC)

        judge: JudgeVerdict | None = None
        judge_error: str | None = None
        if execution_ok:
            judge, judge_error = await executor.judge(case, evidence)
        else:
            judge_error = "用例执行失败，未进行语义评审"

        metrics, gate_ok, failure_reasons = compute_case_metrics(
            case=case,
            evidence=evidence,
            judge=judge,
            judge_error=judge_error,
            judge_min_confidence=task.judge_min_confidence,
            agent_kind=task.agent_kind,
        )
        threshold = float(task.pass_threshold or 60.0)
        dimensions = score_case_dimensions(
            metrics,
            metric_weights=dict(task.metric_weights or {}),
            threshold=threshold,
        )
        overall_score = compute_case_overall(
            dimensions, dimension_weights=dict(task.dimension_weights or {})
        )

        # 通过率按「综合分 + 硬门槛」判定，而不是所有维度/事实全 AND：
        # 单个细节缺失只扣分并记录到失败维度，不会让整条用例直接 fail。
        failed_dimensions = [
            key
            for key, dimension in dimensions.items()
            if dimension.applicable and dimension.score is not None and dimension.score < threshold
        ]
        if failed_dimensions:
            failure_reasons.extend(
                f"维度未达标：{dimensions[key].label} {dimensions[key].score:.1f} < {threshold:.0f}"
                for key in failed_dimensions
            )
        if overall_score is None:
            failure_reasons.append("证据不足，无法计算综合分")
        passed = bool(
            gate_ok and execution_ok and overall_score is not None and overall_score >= threshold
        )
        failure_reasons = list(dict.fromkeys(failure_reasons))

        agent_usage = _sum_usage([attempt.get("usage") or {} for attempt in attempts])
        judge_usage = executor.judge_usage()
        total_tokens = int(agent_usage.get("total_tokens", 0) or 0) + int(
            judge_usage.get("total_tokens", 0) or 0
        )
        costs = [
            float(value)
            for value in (agent_usage.get("cost"), judge_usage.get("cost"))
            if value is not None
        ]
        usage = {
            "agent": agent_usage,
            "judge": judge_usage,
            "total_tokens": total_tokens,
            "total_cost": round(sum(costs), 8) if costs else None,
            "attempts": attempts,
        }

        status = (
            EvaluationCaseStatus.COMPLETED.value
            if execution_ok
            else (
                EvaluationCaseStatus.TIMEOUT.value
                if last_timeout
                else EvaluationCaseStatus.FAILED.value
            )
        )
        llm_calls, tool_calls = executor.trace_parts()
        if execution_ok or llm_calls or tool_calls:
            trace_id = await write_evaluation_trace(
                self._session_factory,
                project_id=task.project_id,
                task_id=task.task_id,
                case_id=case.case_id,
                case_query=case.query,
                answer=evidence.answer,
                agent_kind=task.agent_kind,
                agent_version=task.agent_version,
                status="success" if execution_ok else "failed",
                llm_calls=llm_calls,
                tool_calls=tool_calls,
                started_at=started_at,
                ended_at=execution_ended_at,
                error=evidence.error,
                extra_metadata={"overall_score": overall_score},
            )
            if trace_id is None:
                trace_error = "Trace 写入失败"
                usage["trace_error"] = trace_error
                failure_reasons = [*failure_reasons, trace_error]
        else:
            trace_id = None

        result = EvaluationCaseResultRead(
            result_id=result_id,
            task_id=task.task_id,
            case_id=case.case_id,
            trace_id=trace_id,
            status=status,
            input_snapshot=case.model_dump(mode="json"),
            actual_output=evidence.answer,
            actual_task_type=evidence.task_type,
            tool_calls=[call.model_dump(mode="json") for call in evidence.tool_calls],
            plan=evidence.plan_steps,
            executed_steps=evidence.executed_steps,
            replan_count=evidence.replan_count,
            knowledge_hits=evidence.knowledge_hits,
            memory_hits=evidence.memory_hits,
            dimensions={
                key: dimension.model_dump(mode="json") for key, dimension in dimensions.items()
            },
            metrics={key: metric.model_dump(mode="json") for key, metric in metrics.items()},
            overall_score=overall_score,
            passed=passed,
            failure_reasons=failure_reasons,
            judge={
                "verdict": judge.model_dump(mode="json") if judge else None,
                "error": judge_error,
            },
            usage=usage,
            duration_ms=duration_ms,
            retry_count=max(len(attempts) - 1, 0),
            error_message=None if execution_ok else last_error,
            started_at=started_at,
            completed_at=datetime.now(UTC),
            created_at=datetime.now(UTC),
        )
        await self._save_result(result)
        return result

    # ---- 报告 ----
    async def _finalize(
        self,
        task_id: str,
        *,
        dataset_name: str,
        executor: CaseExecutor,
    ) -> None:
        task = await self._load_task(task_id)
        if task is None:
            return
        results = await self._load_results(task_id)
        report = build_report(
            task=task,
            dataset_name=dataset_name,
            results=results,
            tool_warnings=executor.warnings,
        )
        recommendation_usage_before = executor.recommendation_usage()
        items, llm_error = await executor.recommend(report_summary_for_llm(report))
        recommendation_usage_after = executor.recommendation_usage()
        if items:
            report.recommendations = RecommendationResult(source="llm", items=items)
        else:
            report.recommendations = RecommendationResult(
                source="rule",
                items=rule_based_recommendations(report),
                error=llm_error,
            )
        extra_tokens = int(recommendation_usage_after.get("total_tokens", 0) or 0) - int(
            recommendation_usage_before.get("total_tokens", 0) or 0
        )
        extra_cost = float(recommendation_usage_after.get("cost") or 0) - float(
            recommendation_usage_before.get("cost") or 0
        )
        if extra_tokens:
            report.performance.judge_tokens += extra_tokens
            report.performance.total_tokens += extra_tokens
        if extra_cost:
            report.performance.judge_cost = round(
                (report.performance.judge_cost or 0) + extra_cost, 8
            )
            report.performance.total_cost = round(
                (report.performance.total_cost or 0) + extra_cost, 8
            )
        if extra_tokens or extra_cost:
            case_count = report.performance.case_count or 1
            report.performance.tokens_per_case = round(
                report.performance.total_tokens / case_count, 1
            )
            if report.performance.total_cost:
                report.performance.cost_per_case = round(
                    report.performance.total_cost / case_count, 8
                )

        task.status = "completed"
        task.progress = 100.0
        task.overall_score = report.overall_score
        task.pass_rate = report.pass_rate
        task.report = report.model_dump(mode="json")
        task.completed_at = datetime.now(UTC)
        task.error_message = (
            "评测已完成，但证据不足，无法计算综合分" if report.insufficient_evidence else None
        )
        await self._save_task(task)

    # ---- 持久化 / 状态 ----
    async def _load_task(self, task_id: str) -> EvaluationTask | None:
        async with self._session_factory() as session:
            return await EvaluationTaskRepository(session).get(task_id)

    async def _load_dataset(self, task: EvaluationTask) -> tuple[str, list[EvaluationCaseRead]]:
        async with self._session_factory() as session:
            repo = EvaluationDatasetRepository(session)
            dataset = await repo.get(task.dataset_id)
            if dataset is None:
                return task.dataset_id, []
            cases = await repo.list_cases(task.dataset_id, enabled_only=True)
            return dataset.name, [EvaluationCaseRead.model_validate(case) for case in cases]

    async def _prepare_results(self, task_id: str, cases: list[EvaluationCaseRead]) -> None:
        async with self._session_factory() as session:
            repo = EvaluationTaskRepository(session)
            existing = await repo.list_results(task_id)
            existing_ids = {item.case_id for item in existing}
            rows = [
                EvaluationCaseResult(
                    result_id=f"evr-{uuid.uuid4().hex[:20]}",
                    task_id=task_id,
                    case_id=case.case_id,
                    status="pending",
                    input_snapshot=case.model_dump(mode="json"),
                )
                for case in cases
                if case.case_id not in existing_ids
            ]
            if rows:
                await repo.add_results(rows)
            await session.commit()

    async def _set_result_running(self, task_id: str, case_id: str, started_at: datetime) -> None:
        async with self._session_factory() as session:
            repo = EvaluationTaskRepository(session)
            result = await repo.get_result_by_case(task_id, case_id)
            if result is not None:
                result.status = "running"
                result.started_at = started_at
            await session.commit()

    async def _save_result(self, payload: EvaluationCaseResultRead) -> None:
        async with self._session_factory() as session:
            repo = EvaluationTaskRepository(session)
            result = await repo.get_result_by_case(payload.task_id, payload.case_id)
            if result is None:
                result = EvaluationCaseResult(
                    result_id=payload.result_id,
                    task_id=payload.task_id,
                    case_id=payload.case_id,
                )
                session.add(result)
            for field, value in payload.model_dump().items():
                if field == "created_at":
                    continue
                if hasattr(result, field):
                    setattr(result, field, value)
            await session.commit()

    async def _update_progress(
        self,
        task_id: str,
        *,
        processed: int,
        total: int,
        passed: int,
        quality_failed: int,
        errors: int,
        timeouts: int,
    ) -> None:
        async with self._session_factory() as session:
            repo = EvaluationTaskRepository(session)
            task = await repo.get(task_id)
            if task is None:
                return
            task.completed_cases = processed
            task.total_cases = total
            task.passed_cases = passed
            task.failed_cases = quality_failed
            task.error_cases = errors
            task.timeout_cases = timeouts
            task.progress = round(100.0 * processed / total, 2) if total else 0.0
            await session.commit()

    async def _save_task(self, task: EvaluationTask) -> None:
        async with self._session_factory() as session:
            await session.merge(task)
            await session.commit()

    async def _wait_for_control(self, task_id: str) -> str:
        while True:
            task = await self._load_task(task_id)
            if task is None:
                return "abort"
            if task.status == "cancelled":
                return "cancelled"
            if task.status == "paused":
                await asyncio.sleep(1.0)
                continue
            if task.status in ("running", "queued"):
                return "continue"
            return "abort"

    async def _mark_failed(self, task_id: str, message: str) -> None:
        async with self._session_factory() as session:
            repo = EvaluationTaskRepository(session)
            task = await repo.get(task_id)
            if task is not None:
                task.status = "failed"
                task.error_message = message
                task.completed_at = datetime.now(UTC)
            await session.commit()

    async def _mark_cancelled(self, task_id: str, current_case_id: str | None = None) -> None:
        async with self._session_factory() as session:
            repo = EvaluationTaskRepository(session)
            task = await repo.get(task_id)
            if task is not None and task.status not in ("completed", "failed"):
                task.status = "cancelled"
                task.completed_at = datetime.now(UTC)
            results = await repo.list_results(task_id)
            for result in results:
                if result.status in ("pending", "running") and (
                    current_case_id is None or result.case_id == current_case_id
                ):
                    result.status = "skipped"
                    result.error_message = "评测任务已取消"
            await session.commit()

    async def _load_results(self, task_id: str) -> list[EvaluationCaseResult]:
        async with self._session_factory() as session:
            return await EvaluationTaskRepository(session).list_results(task_id)


def _sum_usage(usages: list[dict[str, Any]]) -> dict:
    """汇总一次用例多次尝试的 Agent 用量（失败重试也要计入成本）。"""
    prompt_tokens = sum(int(u.get("prompt_tokens", 0) or 0) for u in usages)
    completion_tokens = sum(int(u.get("completion_tokens", 0) or 0) for u in usages)
    total_tokens = sum(int(u.get("total_tokens", 0) or 0) for u in usages)
    costs: list[float] = []
    for usage in usages:
        cost = usage.get("cost")
        if cost is not None:
            costs.append(float(cost))
    return {
        "model_name": next(
            (u.get("model_name") for u in reversed(usages) if u.get("model_name")), ""
        ),
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": total_tokens,
        "cost": round(sum(costs), 8) if costs else None,
        "llm_calls": sum(int(u.get("llm_calls", 0) or 0) for u in usages),
        "tool_calls": sum(int(u.get("tool_calls", 0) or 0) for u in usages),
    }


def _task_read(task: EvaluationTask) -> EvaluationTaskRead:
    return EvaluationTaskRead.model_validate(task)


async def reconcile_interrupted_tasks(
    session_factory: async_sessionmaker[AsyncSession] = async_session_factory,
) -> None:
    """服务启动时把上次进程遗留的未完成任务标记为中断，避免永远显示运行中。"""
    async with session_factory() as session:
        repo = EvaluationTaskRepository(session)
        tasks = await repo.list_tasks(status="running", limit=1000)
        tasks += await repo.list_tasks(status="queued", limit=1000)
        tasks += await repo.list_tasks(status="paused", limit=1000)
        for task in tasks:
            task.status = "failed"
            task.error_message = "服务重启，评测任务中断"
            task.completed_at = datetime.now(UTC)
            results = await repo.list_results(task.task_id)
            for result in results:
                if result.status in ("pending", "running"):
                    result.status = "skipped"
                    result.error_message = "服务重启，任务中断"
        await session.commit()
