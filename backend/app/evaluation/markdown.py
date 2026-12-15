"""把评测任务/报告/逐用例结果渲染为可下载的 Markdown 报告。"""

from __future__ import annotations

from typing import Any

from ..schemas.evaluation_center import EvaluationTaskRead


def _cell(value: Any) -> str:
    text = "-" if value is None else str(value)
    return text.replace("|", "\\|").replace("\n", " ").strip()


def _duration(value: Any) -> str:
    if value is None:
        return "-"
    try:
        ms = float(value)
    except (TypeError, ValueError):
        return str(value)
    if ms < 1000:
        return f"{ms:.0f}ms"
    return f"{ms / 1000:.2f}s"


def _cost(value: Any) -> str:
    if value is None:
        return "-"
    try:
        return f"${float(value):.6f}"
    except (TypeError, ValueError):
        return str(value)


def _score(value: Any) -> str:
    return "N/A" if value is None else f"{float(value):.2f}"


def render_markdown_report(
    task: EvaluationTaskRead,
    report: dict,
    results: list[Any],
) -> str:
    lines: list[str] = [
        f"# 评测报告：{task.name}",
        "",
        f"- 任务 ID：`{task.task_id}`",
        f"- 数据集：`{task.dataset_id}`",
        f"- Agent：`{task.agent_kind}`",
        f"- 版本：`{task.agent_version}`",
        f"- 被测模型：`{task.agent_model}`",
        f"- 评审模型：{task.judge_model if task.enable_llm_judge else '未启用'}",
        f"- 生成时间：{report.get('generated_at', '-')}",
        "",
        "## 总览",
        "",
        ("| 综合分 | 用例均分 | 分数标准差 | 实际通过率 | 及格阈值 | 是否达标 | 证据不足 |"),
        "|---|---|---|---|---|---|---|",
        (
            f"| {_score(report.get('overall_score'))} | "
            f"{_score(report.get('average_case_score'))} | "
            f"{_score(report.get('score_std'))} | "
            f"{_score((report.get('pass_rate') or 0) * 100)}% | "
            f"{_cell(report.get('pass_threshold'))} | "
            f"{'是' if report.get('passed') else '否'} | "
            f"{'是' if report.get('insufficient_evidence') else '否'} |"
        ),
        "",
        "## 七维得分",
        "",
        "| 维度 | 得分 | 权重 | 通过率 | 状态 | 说明 |",
        "|---|---|---|---|---|---|",
    ]
    dimensions = report.get("dimensions") or {}
    dimension_pass_rates = report.get("dimension_pass_rates") or {}
    for key, dimension in dimensions.items():
        pass_rate = dimension_pass_rates.get(key)
        lines.append(
            "| {label} | {score} | {weight} | {pass_rate} | {status} | {reason} |".format(
                label=_cell(dimension.get("label") or key),
                score=_score(dimension.get("score")),
                weight=_cell(dimension.get("weight")),
                pass_rate=("N/A" if pass_rate is None else f"{float(pass_rate) * 100:.1f}%"),
                status="参与" if dimension.get("applicable") else "N/A",
                reason=_cell(dimension.get("reason") or ""),
            )
        )

    lines.extend(
        [
            "",
            "## 用例统计",
            "",
            "| 总用例 | 已完成 | 通过 | 质量未通过 | 执行失败 | 超时 | 跳过 |",
            "|---|---|---|---|---|---|---|",
        ]
    )
    counts = report.get("counts") or {}
    lines.append(
        (
            "| {total} | {completed} | {passed} | {quality_failed} | "
            "{failed} | {timeout} | {skipped} |"
        ).format(
            total=_cell(counts.get("total")),
            completed=_cell(counts.get("completed")),
            passed=_cell(counts.get("passed")),
            quality_failed=_cell(counts.get("quality_failed")),
            failed=_cell(counts.get("failed")),
            timeout=_cell(counts.get("timeout")),
            skipped=_cell(counts.get("skipped")),
        )
    )

    scenario_breakdown = report.get("scenario_breakdown") or {}
    lines.extend(
        [
            "",
            "## 分层统计",
            "",
            "| 场景 | 样本数 | 通过 | 通过率 | 均分 |",
            "|---|---|---|---|---|",
        ]
    )
    if scenario_breakdown:
        for scenario, summary in scenario_breakdown.items():
            pass_rate = summary.get("pass_rate")
            lines.append(
                "| {scenario} | {total} | {passed} | {pass_rate} | {score} |".format(
                    scenario=_cell(scenario),
                    total=_cell(summary.get("total")),
                    passed=_cell(summary.get("passed")),
                    pass_rate=("N/A" if pass_rate is None else f"{float(pass_rate) * 100:.1f}%"),
                    score=_score(summary.get("average_score")),
                )
            )
    else:
        lines.append("| - | 0 | 0 | N/A | N/A |")

    performance = report.get("performance") or {}
    lines.extend(
        [
            "",
            "## 性能与成本",
            "",
            f"- 平均耗时：{_duration(performance.get('avg_duration_ms'))}",
            f"- P95 耗时：{_duration(performance.get('p95_duration_ms'))}",
            f"- Token：{_cell(performance.get('total_tokens'))}（Agent "
            f"{_cell(performance.get('agent_tokens'))} / 评审 "
            f"{_cell(performance.get('judge_tokens'))}）",
            f"- 总成本：{_cost(performance.get('total_cost'))}（Agent "
            f"{_cost(performance.get('agent_cost'))} / 评审 "
            f"{_cost(performance.get('judge_cost'))}）",
            f"- 单用例成本：{_cost(performance.get('cost_per_case'))}",
            "",
            "## 主要扣分原因",
            "",
        ]
    )
    failure_reasons = report.get("failure_reasons") or []
    if failure_reasons:
        for item in failure_reasons:
            category = item.get("category", "other")
            lines.append(f"- [{category}] {item.get('reason')}（{item.get('count')} 次）")
    else:
        lines.append("- 无")

    recommendations = report.get("recommendations") or {}
    lines.extend(
        [
            "",
            f"## 优化建议（{recommendations.get('source', 'rule')}）",
            "",
        ]
    )
    for item in recommendations.get("items") or []:
        lines.append(f"- {item}")
    if not recommendations.get("items"):
        lines.append("- 无")
    if recommendations.get("error"):
        lines.extend(["", f"> 建议生成说明：{recommendations['error']}"])

    lines.extend(
        [
            "",
            "## 逐用例结果",
            "",
            "| 用例 | 状态 | 得分 | 判定 | 耗时 | 重试 | Trace |",
            "|---|---|---|---|---|---|---|",
        ]
    )
    for result in results:
        lines.append(
            "| {case} | {status} | {score} | {passed} | {duration} | {retry} | {trace} |".format(
                case=_cell(result.case_id),
                status=_cell(result.status),
                score=_score(result.overall_score),
                passed="-" if result.passed is None else ("通过" if result.passed else "未通过"),
                duration=_duration(result.duration_ms),
                retry=_cell(result.retry_count),
                trace=_cell(result.trace_id),
            )
        )

    lines.extend(
        [
            "",
            "## 维度指标明细",
            "",
        ]
    )
    for key, dimension in dimensions.items():
        lines.extend(
            [
                f"### {dimension.get('label') or key}",
                "",
                "| 指标 | 得分 | 说明 |",
                "|---|---|---|",
            ]
        )
        for metric_key, metric in (dimension.get("metrics") or {}).items():
            lines.append(
                f"| {_cell(metric.get('label') or metric_key)} | "
                f"{_score(metric.get('score'))} | "
                f"{_cell(metric.get('reason') or '')} |"
            )
        lines.append("")

    lines.extend(
        [
            "---",
            "",
            "> 本报告由 AgentTrace Evaluation Center 生成。所有分数、Token、成本与 Trace "
            "均来自真实执行；N/A 表示证据不足，不参与综合分。",
            "",
        ]
    )
    return "\n".join(lines)
