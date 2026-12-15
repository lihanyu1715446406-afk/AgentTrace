"""评测报告聚合：七维得分、综合分、通过率、失败原因、性能与建议。"""

from __future__ import annotations

from datetime import UTC, datetime
from statistics import mean, pstdev
from typing import Literal

from ..schemas.evaluation_center import (
    DIMENSION_LABELS,
    EvaluationDimension,
    EvaluationReport,
    FailureReason,
    PerformanceSummary,
    RecommendationResult,
    ScenarioSummary,
)
from .comparability import SCORING_VERSION, dataset_fingerprint, scoring_fingerprint
from .metrics import (
    CASE_DIMENSIONS,
    aggregate_case_metrics,
    compute_performance_metrics,
    compute_reliability_metrics,
    percentile,
    score_dimension,
)


def _result_payload(result) -> dict:
    snapshot = result.input_snapshot or {}
    return {
        "result_id": result.result_id,
        "case_id": result.case_id,
        "scenario_type": snapshot.get("scenario_type") or "normal",
        "status": result.status,
        "passed": result.passed,
        "overall_score": result.overall_score,
        "duration_ms": result.duration_ms,
        "usage": result.usage or {},
        "metrics": result.metrics or {},
        "dimensions": result.dimensions or {},
        "failure_reasons": result.failure_reasons or [],
        "error_message": result.error_message,
    }


def _failure_category(
    reason: str,
) -> Literal["execution", "timeout", "tool", "planning", "retrieval", "memory", "quality", "other"]:
    text = reason.lower()
    if "超时" in reason or "timeout" in text:
        return "timeout"
    if any(token in reason for token in ("执行失败", "服务重启", "任务已取消")):
        return "execution"
    if any(token in reason for token in ("工具", "tool_")):
        return "tool"
    if any(token in reason for token in ("计划", "规划", "重规划")):
        return "planning"
    if any(token in reason for token in ("检索", "RAG", "知识库", "来源")):
        return "retrieval"
    if "记忆" in reason or "memory_" in text:
        return "memory"
    if any(token in reason for token in ("事实", "答案", "正确", "完整", "维度未达标")):
        return "quality"
    return "other"


def _performance_summary(results: list[dict]) -> PerformanceSummary:
    durations = [float(r["duration_ms"]) for r in results if r.get("duration_ms") is not None]
    agent_tokens = sum(
        int((r.get("usage") or {}).get("agent", {}).get("total_tokens", 0) or 0) for r in results
    )
    judge_tokens = sum(
        int((r.get("usage") or {}).get("judge", {}).get("total_tokens", 0) or 0) for r in results
    )
    agent_costs = [float((r.get("usage") or {}).get("agent", {}).get("cost") or 0) for r in results]
    judge_costs = [float((r.get("usage") or {}).get("judge", {}).get("cost") or 0) for r in results]
    total_tokens = agent_tokens + judge_tokens
    agent_cost = round(sum(agent_costs), 8)
    judge_cost = round(sum(judge_costs), 8)
    total_cost = round(agent_cost + judge_cost, 8)
    case_count = len(results)
    p95 = percentile(durations, 0.95)
    return PerformanceSummary(
        avg_duration_ms=round(mean(durations), 1) if durations else None,
        p95_duration_ms=round(p95, 1) if p95 is not None else None,
        total_tokens=total_tokens,
        agent_tokens=agent_tokens,
        judge_tokens=judge_tokens,
        total_cost=total_cost if total_cost > 0 else None,
        agent_cost=agent_cost if agent_cost > 0 else None,
        judge_cost=judge_cost if judge_cost > 0 else None,
        cost_per_case=round(total_cost / case_count, 8) if case_count and total_cost > 0 else None,
        tokens_per_case=round(total_tokens / case_count, 1) if case_count else None,
        case_count=case_count,
    )


def build_report(
    *,
    task,
    dataset_name: str,
    results: list,
    tool_warnings: list[str] | None = None,
    recommendations: RecommendationResult | None = None,
) -> EvaluationReport:
    """把逐用例结果聚合成可展示、可对比的评测报告。"""
    payloads = [_result_payload(result) for result in results]
    threshold = float(task.pass_threshold or 60.0)
    dimension_weights = dict(task.dimension_weights or {})
    metric_weights = dict(task.metric_weights or {})

    dimensions = {}
    for dimension in CASE_DIMENSIONS:
        aggregated = aggregate_case_metrics(payloads, dimension, threshold=threshold)
        scored = score_dimension(
            dimension,
            aggregated,
            metric_weights=metric_weights,
            threshold=threshold,
        )
        scored.weight = float(dimension_weights.get(dimension, 0.0))
        dimensions[dimension] = scored

    performance_metrics = compute_performance_metrics(
        payloads, getattr(task, "metric_config", None)
    )
    performance_dimension = score_dimension(
        EvaluationDimension.PERFORMANCE_COST.value,
        performance_metrics,
        metric_weights=metric_weights,
        threshold=threshold,
    )
    performance_dimension.weight = float(
        dimension_weights.get(EvaluationDimension.PERFORMANCE_COST.value, 0.0)
    )
    dimensions[EvaluationDimension.PERFORMANCE_COST.value] = performance_dimension

    reliability_metrics = compute_reliability_metrics(payloads)
    reliability_dimension = score_dimension(
        EvaluationDimension.RELIABILITY.value,
        reliability_metrics,
        metric_weights=metric_weights,
        threshold=threshold,
    )
    reliability_dimension.weight = float(
        dimension_weights.get(EvaluationDimension.RELIABILITY.value, 0.0)
    )
    dimensions[EvaluationDimension.RELIABILITY.value] = reliability_dimension

    applicable = {
        key: dimension
        for key, dimension in dimensions.items()
        if dimension.score is not None and dimension.weight > 0
    }
    weight_total = sum(dimension.weight for dimension in applicable.values())
    overall_score = (
        round(
            sum(float(dimension.score or 0) * dimension.weight for dimension in applicable.values())
            / weight_total,
            2,
        )
        if weight_total > 0
        else None
    )
    weights_used = {key: dimension.weight for key, dimension in applicable.items()}
    renormalized = len(applicable) < len(
        [key for key, weight in dimension_weights.items() if weight > 0]
    )

    counts = {
        "total": len(results),
        "completed": sum(1 for r in results if r.status == "completed"),
        "passed": sum(1 for r in results if r.passed is True),
        "quality_failed": sum(
            1 for r in results if r.status == "completed" and r.passed is not True
        ),
        "failed": sum(1 for r in results if r.status == "failed"),
        "timeout": sum(1 for r in results if r.status == "timeout"),
        "skipped": sum(1 for r in results if r.status == "skipped"),
        "error": sum(1 for r in results if r.status in ("failed", "timeout")),
    }
    total = counts["total"]
    pass_rate = round(counts["passed"] / total, 4) if total else None

    scores = [
        float(payload["overall_score"])
        for payload in payloads
        if payload.get("overall_score") is not None
    ]
    average_case_score = round(mean(scores), 2) if scores else None
    score_std = round(pstdev(scores), 2) if len(scores) > 1 else 0.0 if scores else None

    dimension_pass_rates: dict[str, float | None] = {}
    all_dimensions = [
        *CASE_DIMENSIONS,
        EvaluationDimension.PERFORMANCE_COST.value,
        EvaluationDimension.RELIABILITY.value,
    ]
    for dimension in all_dimensions:
        dimension_items: list[dict] = [
            payload["dimensions"][dimension]
            for payload in payloads
            if (payload["dimensions"].get(dimension) or {}).get("applicable")
        ]
        if dimension_items:
            passed_count = sum(1 for item in dimension_items if item.get("passed") is True)
            dimension_pass_rates[dimension] = round(passed_count / len(dimension_items), 4)
        else:
            dimension_pass_rates[dimension] = None

    scenario_groups: dict[str, list[dict]] = {}
    for payload in payloads:
        scenario_groups.setdefault(payload["scenario_type"], []).append(payload)
    scenario_breakdown: dict[str, ScenarioSummary] = {}
    for scenario, items in sorted(scenario_groups.items()):
        scenario_scores = [
            float(item["overall_score"]) for item in items if item.get("overall_score") is not None
        ]
        scenario_passed = sum(1 for item in items if item.get("passed") is True)
        scenario_breakdown[scenario] = ScenarioSummary(
            total=len(items),
            passed=scenario_passed,
            pass_rate=round(scenario_passed / len(items), 4) if items else None,
            average_score=round(mean(scenario_scores), 2) if scenario_scores else None,
        )

    reason_counts: dict[str, int] = {}
    for result in results:
        for reason in result.failure_reasons or []:
            reason_counts[str(reason)] = reason_counts.get(str(reason), 0) + 1
    failure_reasons = [
        FailureReason(reason=reason, count=count, category=_failure_category(reason))
        for reason, count in sorted(reason_counts.items(), key=lambda item: item[1], reverse=True)[
            :8
        ]
    ]

    weakest = None
    for key, dimension in applicable.items():
        if weakest is None or (dimension.score or 0) < (applicable[weakest].score or 0):
            weakest = key

    report = EvaluationReport(
        task_id=task.task_id,
        dataset_id=task.dataset_id,
        dataset_name=dataset_name,
        agent_kind=task.agent_kind,
        agent_version=task.agent_version,
        agent_model=task.agent_model,
        dataset_fingerprint=dataset_fingerprint(
            [result.input_snapshot or {} for result in results]
        ),
        scoring_fingerprint=scoring_fingerprint(task),
        scoring_version=SCORING_VERSION,
        overall_score=overall_score,
        pass_threshold=threshold,
        passed=overall_score >= threshold if overall_score is not None else None,
        pass_rate=pass_rate,
        average_case_score=average_case_score,
        score_std=score_std,
        counts=counts,
        dimensions=dimensions,
        dimension_pass_rates=dimension_pass_rates,
        scenario_breakdown=scenario_breakdown,
        weakest_dimension=weakest,
        failure_reasons=failure_reasons,
        performance=_performance_summary(payloads),
        recommendations=recommendations or RecommendationResult(source="rule", items=[]),
        weights_used=weights_used,
        renormalized=renormalized,
        insufficient_evidence=overall_score is None,
        generated_at=datetime.now(UTC),
    )
    if tool_warnings:
        report.recommendations.error = (
            ((report.recommendations.error or "") + "；" if report.recommendations.error else "")
            + "工具警告："
            + "；".join(tool_warnings)
        )
    return report


def rule_based_recommendations(report: EvaluationReport) -> list[str]:
    """评审模型不可用时的确定性建议；明确 source=rule，不冒充 AI 评分。"""
    weakest = report.weakest_dimension
    tips = {
        EvaluationDimension.TASK_COMPLETION.value: (
            "任务完成能力偏弱：补充期望事实/黄金答案校验，"
            "优化最终汇总 Prompt，并让 Agent 在作答前自检关键事实。"
        ),
        EvaluationDimension.TOOL_CALLING.value: (
            "工具调用偏弱：完善工具描述与参数 schema，增加调用前参数校验和失败重试，减少选错工具。"
        ),
        EvaluationDimension.PLANNING.value: (
            "规划能力偏弱：在计划生成后增加计划审查，记录重规划反馈并限制无效重试。"
        ),
        EvaluationDimension.RAG.value: (
            "RAG 偏弱：检查文档覆盖与 chunk 切分，"
            "提高 top_k 或引入重排，并约束答案只依据检索上下文。"
        ),
        EvaluationDimension.MEMORY.value: (
            "记忆能力偏弱：完善记忆写入/召回策略，在任务开始时主动检索历史经历并校验记忆相关性。"
        ),
        EvaluationDimension.PERFORMANCE_COST.value: (
            "性能与成本偏高：压缩 Prompt、减少不必要的工具轮次，考虑缓存或更小模型。"
        ),
        EvaluationDimension.RELIABILITY.value: (
            "稳定性不足：为 LLM/工具调用增加超时、重试与降级路径，并记录每次重试结果。"
        ),
    }
    items: list[str] = []
    if weakest and weakest in tips:
        items.append(tips[weakest])
    if report.failure_reasons:
        top = report.failure_reasons[0]
        items.append(f"优先处理最高频失败原因：{top.reason}（出现 {top.count} 次）。")
    if report.pass_rate is not None and report.pass_rate < 1:
        items.append(
            f"当前任务通过率为 {report.pass_rate:.1%}，"
            "建议先补齐失败用例的证据与期望定义，再迭代 Agent。"
        )
    for dimension, score in sorted(
        ((key, dim.score) for key, dim in report.dimensions.items() if dim.score is not None),
        key=lambda item: item[1] or 0,
    ):
        if dimension != weakest and score is not None and score < 60:
            items.append(
                f"{DIMENSION_LABELS.get(dimension, dimension)}得分 {score:.1f}，"
                "也建议纳入下一轮优化。"
            )
            break
    if not items:
        items.append("本次评测未发现明显短板；建议保持同一数据集与评分标准，继续跟踪版本迭代趋势。")
    return items[:5]


def report_summary_for_llm(report: EvaluationReport) -> dict:
    """给评审模型的报告摘要，避免发送逐用例大对象。"""
    return {
        "overall_score": report.overall_score,
        "pass_rate": report.pass_rate,
        "average_case_score": report.average_case_score,
        "score_std": report.score_std,
        "scenario_breakdown": {
            key: value.model_dump() for key, value in report.scenario_breakdown.items()
        },
        "dimension_pass_rates": report.dimension_pass_rates,
        "weakest_dimension": report.weakest_dimension,
        "dimensions": {
            key: {
                "label": dim.label,
                "score": dim.score,
                "applicable": dim.applicable,
                "reason": dim.reason,
                "metrics": {
                    metric_key: {"score": metric.score, "reason": metric.reason}
                    for metric_key, metric in dim.metrics.items()
                },
            }
            for key, dim in report.dimensions.items()
        },
        "failure_reasons": [
            {"reason": item.reason, "count": item.count, "category": item.category}
            for item in report.failure_reasons
        ],
        "performance": report.performance.model_dump(),
    }
