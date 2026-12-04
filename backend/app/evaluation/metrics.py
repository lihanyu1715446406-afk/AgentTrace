"""Rule-based Evaluator：七维确定性指标、适用性判定与聚合。

核心约束：没有证据的指标返回 ``score=None, applicable=False``，绝不当作 0 分。
维度内只对 applicable 指标做加权平均；任务级维度再按用户权重重新归一化。
"""

from __future__ import annotations

import math
import re
import unicodedata
from statistics import mean
from typing import Any

from ..core.config import get_settings
from ..schemas.evaluation_center import (
    DIMENSION_LABELS,
    EvaluationDimension,
    ExecutionEvidence,
    JudgeVerdict,
    MetricScore,
)

METRIC_LABELS: dict[str, str] = {
    "execution_success": "执行成功",
    "task_type_accuracy": "任务类型准确率",
    "fact_coverage": "关键事实覆盖率",
    "answer_correctness": "答案正确性",
    "answer_completeness": "答案完整度",
    "tool_selection": "工具选择准确率",
    "tool_precision": "工具调用精确率",
    "tool_recall": "工具调用召回率",
    "tool_arguments": "工具参数正确率",
    "tool_execution": "工具执行成功率",
    "plan_presence": "计划产出",
    "plan_adherence": "计划遵循率",
    "plan_coverage": "计划覆盖期望步骤",
    "plan_reasonableness": "计划合理性",
    "replan_success": "重规划成功率",
    "rag_recall": "Recall@K",
    "rag_precision": "Precision@K",
    "rag_context": "上下文相关性",
    "rag_faithfulness": "答案忠实度",
    "memory_recall": "记忆召回率",
    "memory_accuracy": "记忆准确率",
    "memory_update": "记忆更新正确率",
    "avg_latency": "平均响应时间",
    "p95_latency": "P95 响应时间",
    "token_usage": "Token 消耗",
    "cost_per_case": "单次任务成本",
    "error_rate": "错误率",
    "timeout_rate": "超时率",
    "retry_success": "重试成功率",
    "recovery_rate": "异常恢复率",
}

# 维度内指标权重（用户配置的是维度权重；这里定义维度内部的结构）
DIMENSION_METRIC_WEIGHTS: dict[str, dict[str, float]] = {
    EvaluationDimension.TASK_COMPLETION.value: {
        "execution_success": 1.0,
        "task_type_accuracy": 1.0,
        "fact_coverage": 1.0,
        "answer_correctness": 2.0,
        "answer_completeness": 1.0,
    },
    EvaluationDimension.TOOL_CALLING.value: {
        "tool_selection": 2.0,
        "tool_precision": 1.0,
        "tool_recall": 1.0,
        "tool_arguments": 1.0,
        "tool_execution": 1.0,
    },
    EvaluationDimension.PLANNING.value: {
        "plan_presence": 1.0,
        "plan_adherence": 2.0,
        "plan_coverage": 1.0,
        "plan_reasonableness": 2.0,
        "replan_success": 1.0,
    },
    EvaluationDimension.RAG.value: {
        "rag_recall": 2.0,
        "rag_precision": 1.0,
        "rag_context": 1.0,
        "rag_faithfulness": 2.0,
    },
    EvaluationDimension.MEMORY.value: {
        "memory_recall": 2.0,
        "memory_accuracy": 1.0,
        "memory_update": 1.0,
    },
    EvaluationDimension.PERFORMANCE_COST.value: {
        "avg_latency": 1.0,
        "p95_latency": 1.0,
        "token_usage": 1.0,
        "cost_per_case": 1.0,
    },
    EvaluationDimension.RELIABILITY.value: {
        "error_rate": 2.0,
        "timeout_rate": 2.0,
        "retry_success": 1.0,
        "recovery_rate": 1.0,
    },
}

CASE_DIMENSIONS = [
    EvaluationDimension.TASK_COMPLETION.value,
    EvaluationDimension.TOOL_CALLING.value,
    EvaluationDimension.PLANNING.value,
    EvaluationDimension.RAG.value,
    EvaluationDimension.MEMORY.value,
]


def _metric(
    key: str,
    dimension: str,
    score: float | None,
    *,
    weight: float | None = None,
    reason: str | None = None,
    evidence: dict | None = None,
) -> MetricScore:
    return MetricScore(
        key=key,
        label=METRIC_LABELS.get(key, key),
        dimension=dimension,
        score=None if score is None else round(max(0.0, min(100.0, score)), 2),
        applicable=score is not None,
        weight=weight
        if weight is not None
        else DIMENSION_METRIC_WEIGHTS.get(dimension, {}).get(key, 1.0),
        reason=reason,
        evidence=evidence,
    )


def _na(key: str, dimension: str, reason: str) -> MetricScore:
    return _metric(key, dimension, None, reason=reason)


def _ratio(numerator: float, denominator: float) -> float | None:
    return None if denominator <= 0 else numerator / denominator


# 标点/空白统一去掉后再匹配，避免「20 秒」「20秒」「20,000」这类写法差异造成假阴性。
_PUNCTUATION = re.compile(r"[\s，。；：、！？,.;:!?“”\"'`（）()\[\]【】{}<>《》]+")
_ASCII_TOKEN = re.compile(r"[a-z0-9_\-./]+")


def _normalize_text(text: str) -> str:
    """NFKC 归一 + 小写 + 去标点空白，用于事实锚点匹配。"""
    return _PUNCTUATION.sub("", unicodedata.normalize("NFKC", text).lower())


def _fact_alternatives(fact: str) -> list[str]:
    """``"超时|timeout"`` → ``["超时", "timeout"]``，支持同义写法。"""
    return [part.strip() for part in fact.split("|") if part.strip()]


_CLAUSE_BOUNDARY = re.compile(r"[，。；！？,;!?\n]")
_CHINESE_NEGATION = re.compile(
    r"(?:没有|并未|并无|未|无|不存在|不是|并非|排除|未见)"
    r"(?:(?:发生|出现|发现|检测到|观察到|确认|任何|明显|发生过)){0,3}$"
)
_ENGLISH_NEGATION = re.compile(
    r"\b(?:no|not|without|never|neither)"
    r"(?:\s+(?:a|an|any|evidence|of|have|has|had|observed|detected|caused|by)){0,5}\s*$"
)


def _strip_numeric_grouping(text: str) -> str:
    return re.sub(r"(?<=\d)[,，](?=\d{3}(?:\D|$))", "", text)


def _fact_covered(fact: str, answer: str) -> bool:
    """匹配事实锚点并排除紧邻的常见否定；复杂语义仍交给 LLM Judge。"""
    answer = _strip_numeric_grouping(unicodedata.normalize("NFKC", answer).lower())
    for alternative in _fact_alternatives(fact):
        alternative = _strip_numeric_grouping(unicodedata.normalize("NFKC", alternative).lower())
        normalized_fact = _normalize_text(alternative)
        if not normalized_fact:
            continue
        for clause in _CLAUSE_BOUNDARY.split(answer):
            if _ASCII_TOKEN.fullmatch(normalized_fact):
                # 保留英文单词间空格，不能把 "upstream timeout" 拼成一个标识符。
                text = clause
                words = alternative.split()
                needle = r"\s+".join(re.escape(word) for word in words)
                pattern = rf"(?<![a-z0-9_\-]){needle}(?![a-z0-9_\-])"
            else:
                text = _normalize_text(clause)
                pattern = re.escape(normalized_fact)
            for match in re.finditer(pattern, text):
                prefix = text[: match.start()]
                if not _CHINESE_NEGATION.search(prefix) and not _ENGLISH_NEGATION.search(prefix):
                    return True
    return False


def _missing_facts(expected_facts: list[str], answer: str) -> list[str]:
    return [fact for fact in expected_facts if not _fact_covered(fact, answer)]


def _case_value(case: Any, name: str, default: Any = None) -> Any:
    if isinstance(case, dict):
        return case.get(name, default)
    return getattr(case, name, default)


_JUDGE_FIELDS = {
    "answer_correctness": "correctness",
    "answer_completeness": "completeness",
    "plan_reasonableness": "plan_reasonableness",
    "rag_context": "context_relevance",
    "rag_faithfulness": "answer_faithfulness",
}


def _judge_metric(
    *,
    key: str,
    judgment: Any,
    dimension: str,
    judge: JudgeVerdict | None,
    judge_error: str | None,
    min_confidence: float,
) -> MetricScore:
    if judge is None:
        return _na(
            key,
            dimension,
            judge_error or "未启用 LLM 评审，无法进行语义评分",
        )
    if judgment is None:
        judge_field = _JUDGE_FIELDS.get(key, key)
        reason = (
            judge.not_applicable_reasons.get(judge_field)
            or judge.not_applicable_reasons.get(key)
            or "评审模型判定该维度无证据"
        )
        return _na(key, dimension, reason)
    if judgment.confidence < min_confidence:
        return _na(
            key,
            dimension,
            f"评审置信度 {judgment.confidence:.2f} 低于阈值 {min_confidence:.2f}",
        )
    return _metric(
        key,
        dimension,
        judgment.score,
        evidence={
            "reason": judgment.reason,
            "confidence": judgment.confidence,
            "judge_evidence": judgment.evidence,
        },
    )


def _args_match(actual: dict, required: dict) -> bool:
    for key, expected in required.items():
        if key not in actual:
            return False
        if expected not in (None, "", "*") and actual.get(key) != expected:
            return False
    return True


def compute_case_metrics(
    *,
    case: Any,
    evidence: ExecutionEvidence,
    judge: JudgeVerdict | None,
    judge_error: str | None,
    judge_min_confidence: float,
    agent_kind: str,
) -> tuple[dict[str, MetricScore], bool, list[str]]:
    """计算单条用例的五维指标、是否通过、失败原因。"""
    metrics: dict[str, MetricScore] = {}
    failures: list[str] = []
    execution_ok = evidence.error is None and not evidence.timed_out

    metrics["execution_success"] = _metric(
        "execution_success",
        EvaluationDimension.TASK_COMPLETION.value,
        100.0 if execution_ok else 0.0,
        evidence={"error": evidence.error, "timed_out": evidence.timed_out},
    )
    if evidence.error:
        failures.append(f"执行失败：{evidence.error}")
    if evidence.timed_out:
        failures.append("执行超时")

    # ---- Task Completion ----
    expected_task_type = _case_value(case, "expected_task_type")
    if expected_task_type is None:
        metrics["task_type_accuracy"] = _na(
            "task_type_accuracy",
            EvaluationDimension.TASK_COMPLETION.value,
            "用例未定义期望任务类型",
        )
    elif agent_kind == "react":
        metrics["task_type_accuracy"] = _na(
            "task_type_accuracy",
            EvaluationDimension.TASK_COMPLETION.value,
            "ReAct Agent 不产出任务类型，无法比较",
        )
    else:
        matched = evidence.task_type == expected_task_type
        metrics["task_type_accuracy"] = _metric(
            "task_type_accuracy",
            EvaluationDimension.TASK_COMPLETION.value,
            100.0 if matched else 0.0,
            evidence={"expected": expected_task_type, "actual": evidence.task_type},
        )
        if not matched:
            failures.append(
                f"任务类型不匹配：期望 {expected_task_type}，实际 {evidence.task_type or '空'}"
            )

    expected_facts = [str(f) for f in (_case_value(case, "expected_facts") or [])]
    if not expected_facts:
        metrics["fact_coverage"] = _na(
            "fact_coverage",
            EvaluationDimension.TASK_COMPLETION.value,
            "用例未定义关键事实",
        )
    else:
        missing = _missing_facts(expected_facts, evidence.answer)
        covered = len(expected_facts) - len(missing)
        # 评审模型能识别同义改写；只要它给出了可信的 fact_coverage，就优先采用，
        # 避免「意思对了但没出现原词」被判 0 分。
        judge_facts = judge.fact_coverage if judge is not None else None
        if judge_facts is not None and judge_facts.confidence >= judge_min_confidence:
            score = judge_facts.score
            covered = round(score / 100 * len(expected_facts))
            missing = list(judge.missing_facts) if judge is not None else missing
            metrics["fact_coverage"] = _metric(
                "fact_coverage",
                EvaluationDimension.TASK_COMPLETION.value,
                score,
                evidence={
                    "mode": "llm_judge",
                    "covered": covered,
                    "total": len(expected_facts),
                    "missing": missing,
                    "reason": judge_facts.reason,
                },
            )
        else:
            metrics["fact_coverage"] = _metric(
                "fact_coverage",
                EvaluationDimension.TASK_COMPLETION.value,
                100.0 * covered / len(expected_facts),
                evidence={
                    "mode": "deterministic",
                    "covered": covered,
                    "total": len(expected_facts),
                    "missing": missing,
                },
            )
        if missing:
            failures.append("关键事实未覆盖：" + "、".join(missing))

    metrics["answer_correctness"] = _judge_metric(
        key="answer_correctness",
        judgment=judge.correctness if judge else None,
        dimension=EvaluationDimension.TASK_COMPLETION.value,
        judge=judge,
        judge_error=judge_error,
        min_confidence=judge_min_confidence,
    )
    metrics["answer_completeness"] = _judge_metric(
        key="answer_completeness",
        judgment=judge.completeness if judge else None,
        dimension=EvaluationDimension.TASK_COMPLETION.value,
        judge=judge,
        judge_error=judge_error,
        min_confidence=judge_min_confidence,
    )

    # ---- Tool Calling ----
    actual_calls = evidence.tool_calls
    expected_tools = [str(t) for t in (_case_value(case, "expected_tool_names") or [])]
    if not expected_tools and not actual_calls:
        for key, reason in (
            ("tool_selection", "用例未定义期望工具，本次也未调用工具"),
            ("tool_precision", "本次执行未调用工具"),
            ("tool_recall", "用例未定义期望工具"),
            ("tool_arguments", "用例未定义期望工具参数"),
            ("tool_execution", "本次执行未调用工具"),
        ):
            metrics[key] = _na(key, EvaluationDimension.TOOL_CALLING.value, reason)
    else:
        actual_names = [call.tool_name for call in actual_calls]
        if not expected_tools:
            # 闲聊/拒绝类用例期望「不调用工具」；此时多调工具属于投机，必须扣分。
            extra = sorted(set(actual_names))
            for key, reason in (
                ("tool_selection", "用例期望不调用工具，但实际调用了：" + "、".join(extra)),
                ("tool_precision", "用例期望不调用工具，但实际调用了：" + "、".join(extra)),
            ):
                metrics[key] = _metric(
                    key,
                    EvaluationDimension.TOOL_CALLING.value,
                    0.0,
                    reason=reason,
                    evidence={"expected": [], "actual": extra},
                )
            metrics["tool_recall"] = _na(
                "tool_recall",
                EvaluationDimension.TOOL_CALLING.value,
                "用例未定义期望工具，召回率分母为 0",
            )
            failures.append("多余工具调用：" + "、".join(extra))
        else:
            expected_set, actual_set = set(expected_tools), set(actual_names)
            true_positive = len(expected_set & actual_set)
            precision = true_positive / len(actual_set) if actual_set else 0.0
            recall = true_positive / len(expected_set) if expected_set else 0.0
            f1 = 2 * precision * recall / (precision + recall) if precision + recall > 0 else 0.0
            metrics["tool_selection"] = _metric(
                "tool_selection",
                EvaluationDimension.TOOL_CALLING.value,
                100.0 * f1,
                evidence={
                    "expected": sorted(expected_set),
                    "actual": sorted(actual_set),
                    "precision": round(precision, 4),
                    "recall": round(recall, 4),
                },
            )
            metrics["tool_precision"] = _metric(
                "tool_precision",
                EvaluationDimension.TOOL_CALLING.value,
                100.0 * precision,
                evidence={
                    "matched": true_positive,
                    "actual": len(actual_set),
                    "unexpected": sorted(actual_set - expected_set),
                },
            )
            metrics["tool_recall"] = _metric(
                "tool_recall",
                EvaluationDimension.TOOL_CALLING.value,
                100.0 * recall,
                evidence={
                    "matched": true_positive,
                    "expected": len(expected_set),
                    "missing": sorted(expected_set - actual_set),
                },
            )
            missing_tools = sorted(expected_set - actual_set)
            if missing_tools:
                failures.append("期望工具未调用：" + "、".join(missing_tools))
            unexpected_tools = sorted(actual_set - expected_set)
            if unexpected_tools:
                failures.append("多余工具调用：" + "、".join(unexpected_tools))

        expected_tool_args = _case_value(case, "expected_tool_args") or []
        if not expected_tool_args:
            metrics["tool_arguments"] = _na(
                "tool_arguments",
                EvaluationDimension.TOOL_CALLING.value,
                "用例未定义期望工具参数",
            )
        else:
            matched = 0
            for expected in expected_tool_args:
                name = expected.get("tool_name") if isinstance(expected, dict) else None
                required = expected.get("required_args", {}) if isinstance(expected, dict) else {}
                if any(
                    call.tool_name == name and _args_match(call.args, required)
                    for call in actual_calls
                ):
                    matched += 1
            metrics["tool_arguments"] = _metric(
                "tool_arguments",
                EvaluationDimension.TOOL_CALLING.value,
                100.0 * matched / len(expected_tool_args),
                evidence={"matched": matched, "total": len(expected_tool_args)},
            )

        if not actual_calls:
            metrics["tool_execution"] = _na(
                "tool_execution",
                EvaluationDimension.TOOL_CALLING.value,
                "本次执行未调用工具",
            )
        else:
            ok_calls = sum(1 for call in actual_calls if call.ok)
            metrics["tool_execution"] = _metric(
                "tool_execution",
                EvaluationDimension.TOOL_CALLING.value,
                100.0 * ok_calls / len(actual_calls),
                evidence={"ok": ok_calls, "total": len(actual_calls)},
            )
            failed_tools = [call.tool_name for call in actual_calls if not call.ok]
            if failed_tools:
                failures.append("工具执行失败：" + "、".join(sorted(set(failed_tools))))

    # ---- Planning ----
    plan_steps = evidence.plan_steps
    expected_plan = [str(s) for s in (_case_value(case, "expected_plan_steps") or [])]
    if agent_kind == "react" and not plan_steps:
        # ReAct 不暴露结构化计划；不能因为数据集写了期望计划就把它判 0。
        for key, reason in (
            ("plan_presence", "ReAct Agent 不产出结构化计划，规划维度不适用"),
            ("plan_adherence", "ReAct Agent 不产出结构化计划，规划维度不适用"),
            ("plan_coverage", "ReAct Agent 不产出结构化计划，规划维度不适用"),
            ("plan_reasonableness", "ReAct Agent 不产出结构化计划，规划维度不适用"),
            ("replan_success", "ReAct Agent 不产出结构化计划，规划维度不适用"),
        ):
            metrics[key] = _na(key, EvaluationDimension.PLANNING.value, reason)
    elif not plan_steps and not expected_plan:
        for key, reason in (
            ("plan_presence", "本次未产出计划，用例也未定义期望计划"),
            ("plan_adherence", "本次未产出计划"),
            ("plan_coverage", "用例未定义期望计划"),
            ("plan_reasonableness", "本次未产出计划，无法评审"),
            ("replan_success", "本次未发生重规划"),
        ):
            metrics[key] = _na(key, EvaluationDimension.PLANNING.value, reason)
    else:
        metrics["plan_presence"] = _metric(
            "plan_presence",
            EvaluationDimension.PLANNING.value,
            100.0 if plan_steps else 0.0,
            evidence={"plan_steps": len(plan_steps)},
        )
        if plan_steps:
            executed = len(evidence.executed_steps)
            metrics["plan_adherence"] = _metric(
                "plan_adherence",
                EvaluationDimension.PLANNING.value,
                100.0 * min(executed / len(plan_steps), 1.0),
                evidence={"planned": len(plan_steps), "executed": executed},
            )
        elif expected_plan:
            metrics["plan_adherence"] = _metric(
                "plan_adherence",
                EvaluationDimension.PLANNING.value,
                0.0,
                evidence={"planned": 0, "executed": len(evidence.executed_steps)},
            )
        else:
            metrics["plan_adherence"] = _na(
                "plan_adherence", EvaluationDimension.PLANNING.value, "本次未产出计划"
            )

        if expected_plan:
            plan_text = " ".join(
                " ".join(str(step.get(key, "")) for key in ("description", "tool_name", "role"))
                for step in plan_steps
            ).lower()
            matched = sum(1 for expected in expected_plan if expected.lower() in plan_text)
            metrics["plan_coverage"] = _metric(
                "plan_coverage",
                EvaluationDimension.PLANNING.value,
                100.0 * matched / len(expected_plan),
                evidence={"matched": matched, "total": len(expected_plan)},
            )
        else:
            metrics["plan_coverage"] = _na(
                "plan_coverage",
                EvaluationDimension.PLANNING.value,
                "用例未定义期望计划步骤",
            )

        metrics["plan_reasonableness"] = _judge_metric(
            key="plan_reasonableness",
            judgment=judge.plan_reasonableness if judge else None,
            dimension=EvaluationDimension.PLANNING.value,
            judge=judge,
            judge_error=judge_error,
            min_confidence=judge_min_confidence,
        )
        if evidence.replan_count > 0:
            metrics["replan_success"] = _metric(
                "replan_success",
                EvaluationDimension.PLANNING.value,
                100.0 if execution_ok else 0.0,
                evidence={
                    "replan_count": evidence.replan_count,
                    "final_execution_ok": execution_ok,
                },
            )
        else:
            metrics["replan_success"] = _na(
                "replan_success",
                EvaluationDimension.PLANNING.value,
                "本次未发生重规划",
            )

    # ---- RAG ----
    knowledge_hits = evidence.knowledge_hits
    expected_docs = {str(d) for d in (_case_value(case, "expected_document_ids") or [])}
    expected_sources = {str(s) for s in (_case_value(case, "expected_sources") or [])}
    # 文档 ID 与来源是不同命名空间，同一片段可以同时满足两种期望。
    expected_identifiers = {f"document:{doc}" for doc in expected_docs} | {
        f"source:{source}" for source in expected_sources
    }
    if expected_identifiers:
        matched_ids: set[str] = set()
        for hit in knowledge_hits:
            doc_id = str(hit.get("document_id") or "")
            source = str(hit.get("source") or "")
            if doc_id in expected_docs:
                matched_ids.add(f"document:{doc_id}")
            if source in expected_sources:
                matched_ids.add(f"source:{source}")
        metrics["rag_recall"] = _metric(
            "rag_recall",
            EvaluationDimension.RAG.value,
            100.0 * len(matched_ids) / len(expected_identifiers),
            evidence={
                "expected": sorted(expected_identifiers),
                "matched": sorted(matched_ids),
                "k": len(knowledge_hits),
            },
        )
        if knowledge_hits:
            relevant_hits = sum(
                1
                for hit in knowledge_hits
                if str(hit.get("document_id") or "") in expected_docs
                or str(hit.get("source") or "") in expected_sources
            )
            metrics["rag_precision"] = _metric(
                "rag_precision",
                EvaluationDimension.RAG.value,
                100.0 * relevant_hits / len(knowledge_hits),
                evidence={"relevant": relevant_hits, "retrieved": len(knowledge_hits)},
            )
        else:
            metrics["rag_precision"] = _na(
                "rag_precision",
                EvaluationDimension.RAG.value,
                "没有检索结果，Precision 的分母为 0",
            )
    else:
        metrics["rag_recall"] = _na(
            "rag_recall",
            EvaluationDimension.RAG.value,
            "用例未定义期望文档/来源",
        )
        metrics["rag_precision"] = _na(
            "rag_precision",
            EvaluationDimension.RAG.value,
            "用例未定义期望文档/来源",
        )

    if knowledge_hits:
        metrics["rag_context"] = _judge_metric(
            key="rag_context",
            judgment=judge.context_relevance if judge else None,
            dimension=EvaluationDimension.RAG.value,
            judge=judge,
            judge_error=judge_error,
            min_confidence=judge_min_confidence,
        )
        metrics["rag_faithfulness"] = _judge_metric(
            key="rag_faithfulness",
            judgment=judge.answer_faithfulness if judge else None,
            dimension=EvaluationDimension.RAG.value,
            judge=judge,
            judge_error=judge_error,
            min_confidence=judge_min_confidence,
        )
    else:
        metrics["rag_context"] = _na(
            "rag_context",
            EvaluationDimension.RAG.value,
            "本次执行没有知识检索结果",
        )
        metrics["rag_faithfulness"] = _na(
            "rag_faithfulness",
            EvaluationDimension.RAG.value,
            "本次执行没有知识检索结果",
        )

    # ---- Memory ----
    memory_hits = evidence.memory_hits
    expected_keywords = [str(k) for k in (_case_value(case, "expected_memory_keywords") or [])]
    if not expected_keywords:
        metrics["memory_recall"] = _na(
            "memory_recall",
            EvaluationDimension.MEMORY.value,
            "用例未定义期望记忆关键词",
        )
        metrics["memory_accuracy"] = _na(
            "memory_accuracy",
            EvaluationDimension.MEMORY.value,
            "用例未定义期望记忆关键词",
        )
    else:
        contents = " ".join(str(hit.get("content") or "") for hit in memory_hits).lower()
        found = sum(1 for keyword in expected_keywords if keyword.lower() in contents)
        metrics["memory_recall"] = _metric(
            "memory_recall",
            EvaluationDimension.MEMORY.value,
            100.0 * found / len(expected_keywords),
            evidence={"found": found, "total": len(expected_keywords)},
        )
        if memory_hits:
            relevant_hits = sum(
                1
                for hit in memory_hits
                if any(
                    keyword.lower() in str(hit.get("content") or "").lower()
                    for keyword in expected_keywords
                )
            )
            metrics["memory_accuracy"] = _metric(
                "memory_accuracy",
                EvaluationDimension.MEMORY.value,
                100.0 * relevant_hits / len(memory_hits),
                evidence={"relevant": relevant_hits, "retrieved": len(memory_hits)},
            )
        else:
            metrics["memory_accuracy"] = _na(
                "memory_accuracy",
                EvaluationDimension.MEMORY.value,
                "没有记忆检索结果",
            )
    metrics["memory_update"] = _na(
        "memory_update",
        EvaluationDimension.MEMORY.value,
        "本次执行未发生记忆更新操作",
    )

    # ---- 通过硬门槛 ----
    # 只保留「执行成功 / 意图正确 / 有答案 / 评审未明确判失败」四个硬门槛；
    # 工具、事实、维度得分交给综合分与分项阈值判断，避免一个细节全盘 fail。
    judge_pass = judge.overall_pass if judge is not None else None
    task_type_ok = True
    if expected_task_type is not None and agent_kind != "react":
        task_type_ok = evidence.task_type == expected_task_type
    answer_ok = bool(evidence.answer.strip()) or judge_pass is True
    gate_ok = execution_ok and task_type_ok and answer_ok and (judge_pass is not False)
    if judge is not None and judge_pass is False:
        failures.extend(judge.failure_reasons)
    if not answer_ok:
        failures.append("最终答案为空")

    deduped: list[str] = []
    for reason in failures:
        if reason and reason not in deduped:
            deduped.append(reason)
    return metrics, gate_ok, deduped


def score_dimension(
    dimension: str,
    metrics: dict[str, MetricScore],
    *,
    metric_weights: dict[str, float] | None = None,
    threshold: float = 60.0,
) -> Any:
    """按 applicable 指标加权平均得到维度得分；无适用指标则 N/A。"""
    from ..schemas.evaluation_center import DimensionScore

    applicable = {key: metric for key, metric in metrics.items() if metric.score is not None}
    if not applicable:
        reason = next(
            (metric.reason for metric in metrics.values() if metric.reason),
            "该维度没有可用证据",
        )
        return DimensionScore(
            key=dimension,
            label=DIMENSION_LABELS.get(dimension, dimension),
            score=None,
            applicable=False,
            passed=None,
            reason=reason,
            metrics=metrics,
        )
    weights = metric_weights or {}
    weighted_sum = 0.0
    weight_total = 0.0
    for key, metric in applicable.items():
        weight = weights.get(key, metric.weight)
        weighted_sum += (metric.score or 0.0) * weight
        weight_total += weight
    score = weighted_sum / weight_total if weight_total else None
    if score is None:
        return DimensionScore(
            key=dimension,
            label=DIMENSION_LABELS.get(dimension, dimension),
            score=None,
            applicable=False,
            reason="维度内指标权重均为 0",
            metrics=metrics,
        )
    return DimensionScore(
        key=dimension,
        label=DIMENSION_LABELS.get(dimension, dimension),
        score=round(score, 2),
        applicable=True,
        passed=score >= threshold,
        reason=None,
        metrics=metrics,
    )


def score_case_dimensions(
    metrics: dict[str, MetricScore],
    *,
    metric_weights: dict[str, float] | None = None,
    threshold: float = 60.0,
) -> dict:
    return {
        dimension: score_dimension(
            dimension,
            {key: metric for key, metric in metrics.items() if metric.dimension == dimension},
            metric_weights=metric_weights,
            threshold=threshold,
        )
        for dimension in CASE_DIMENSIONS
    }


def compute_case_overall(
    dimensions: dict,
    *,
    dimension_weights: dict[str, float] | None = None,
) -> float | None:
    """单条用例综合分：仅使用有证据的 case 维度，并按剩余权重重新归一化。"""
    applicable = {
        key: dimension
        for key, dimension in dimensions.items()
        if getattr(dimension, "score", None) is not None
    }
    if not applicable:
        return None
    weights = dimension_weights or {}
    weighted_sum = 0.0
    weight_total = 0.0
    for key, dimension in applicable.items():
        weight = float(weights.get(key, 1.0))
        weighted_sum += float(dimension.score or 0.0) * weight
        weight_total += weight
    if weight_total <= 0:
        return None
    return round(weighted_sum / weight_total, 2)


def aggregate_case_metrics(
    results: list[dict], dimension: str, *, threshold: float = 60.0
) -> dict[str, MetricScore]:
    """把多条用例的同名指标聚合：只对 applicable 的用例求均值，并记录 N/A 数量。"""
    by_key: dict[str, list[dict]] = {}
    for result in results:
        metrics = result.get("metrics") or {}
        for key, metric in metrics.items():
            if metric.get("dimension") != dimension:
                continue
            by_key.setdefault(key, []).append(metric)

    aggregated: dict[str, MetricScore] = {}
    for key, items in by_key.items():
        scores = [
            float(item["score"])
            for item in items
            if item.get("score") is not None and item.get("applicable", True)
        ]
        reasons = [
            item.get("reason") for item in items if item.get("score") is None and item.get("reason")
        ]
        if scores:
            aggregated[key] = _metric(
                key,
                dimension,
                mean(scores),
                weight=items[0].get("weight", 1.0),
                evidence={
                    "cases_with_evidence": len(scores),
                    "cases_total": len(items),
                },
            )
        else:
            aggregated[key] = _na(
                key,
                dimension,
                str(reasons[0]) if reasons else "所有用例均无该指标证据",
            )
    return aggregated


def _config_value(config: dict | None, key: str, default: float) -> float:
    if not config:
        return default
    value = config.get(key)
    try:
        return float(value) if value is not None else default
    except (TypeError, ValueError):
        return default


def _lower_better_score(value: float, target: float, maximum: float) -> float:
    if value <= target:
        return 100.0
    if value >= maximum or maximum <= target:
        return 0.0
    return 100.0 * (maximum - value) / (maximum - target)


def percentile(values: list[float], p: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    k = (len(ordered) - 1) * p
    floor, ceil = math.floor(k), math.ceil(k)
    if floor == ceil:
        return ordered[int(k)]
    return ordered[floor] * (ceil - k) + ordered[ceil] * (k - floor)


def compute_performance_metrics(
    results: list[dict], metric_config: dict | None = None
) -> dict[str, MetricScore]:
    """任务级性能与成本指标；没有数据时 N/A。"""
    settings = get_settings()
    cfg = metric_config or {}
    durations = [
        float(r["duration_ms"])
        for r in results
        if r.get("duration_ms") is not None and r.get("status") in ("completed", "failed")
    ]
    latency_target = _config_value(cfg, "latency_target_ms", settings.evaluation_latency_target_ms)
    latency_max = _config_value(cfg, "latency_max_ms", settings.evaluation_latency_max_ms)
    p95_target = _config_value(cfg, "p95_target_ms", settings.evaluation_p95_target_ms)
    p95_max = _config_value(cfg, "p95_max_ms", settings.evaluation_p95_max_ms)

    metrics: dict[str, MetricScore] = {}
    if durations:
        avg_ms = mean(durations)
        p95_ms = percentile(durations, 0.95) or avg_ms
        metrics["avg_latency"] = _metric(
            "avg_latency",
            EvaluationDimension.PERFORMANCE_COST.value,
            _lower_better_score(avg_ms, latency_target, latency_max),
            evidence={
                "avg_ms": round(avg_ms, 1),
                "target_ms": latency_target,
                "max_ms": latency_max,
            },
        )
        metrics["p95_latency"] = _metric(
            "p95_latency",
            EvaluationDimension.PERFORMANCE_COST.value,
            _lower_better_score(p95_ms, p95_target, p95_max),
            evidence={"p95_ms": round(p95_ms, 1), "target_ms": p95_target, "max_ms": p95_max},
        )
    else:
        metrics["avg_latency"] = _na(
            "avg_latency", EvaluationDimension.PERFORMANCE_COST.value, "没有可用的执行耗时"
        )
        metrics["p95_latency"] = _na(
            "p95_latency", EvaluationDimension.PERFORMANCE_COST.value, "没有可用的执行耗时"
        )

    total_tokens = sum(int((r.get("usage") or {}).get("total_tokens", 0) or 0) for r in results)
    total_cost = sum(float((r.get("usage") or {}).get("total_cost", 0) or 0) for r in results)
    token_target = _config_value(cfg, "tokens_target", settings.evaluation_tokens_target)
    token_max = _config_value(cfg, "tokens_max", settings.evaluation_tokens_max)
    cost_target = _config_value(cfg, "cost_target", settings.evaluation_cost_target)
    cost_max = _config_value(cfg, "cost_max", settings.evaluation_cost_max)
    completed = max(len(results), 1)
    tokens_per_case = total_tokens / completed
    cost_per_case = total_cost / completed

    if total_tokens > 0:
        metrics["token_usage"] = _metric(
            "token_usage",
            EvaluationDimension.PERFORMANCE_COST.value,
            _lower_better_score(tokens_per_case, token_target, token_max),
            evidence={
                "tokens_per_case": round(tokens_per_case, 1),
                "target": token_target,
                "max": token_max,
            },
        )
    else:
        metrics["token_usage"] = _na(
            "token_usage", EvaluationDimension.PERFORMANCE_COST.value, "没有采集到 token 用量"
        )
    if total_cost > 0:
        metrics["cost_per_case"] = _metric(
            "cost_per_case",
            EvaluationDimension.PERFORMANCE_COST.value,
            _lower_better_score(cost_per_case, cost_target, cost_max),
            evidence={
                "cost_per_case": round(cost_per_case, 8),
                "target": cost_target,
                "max": cost_max,
            },
        )
    else:
        metrics["cost_per_case"] = _na(
            "cost_per_case", EvaluationDimension.PERFORMANCE_COST.value, "没有采集到成本数据"
        )
    return metrics


def compute_reliability_metrics(results: list[dict]) -> dict[str, MetricScore]:
    """任务级稳定性指标；错误/超时是真实失败，不是缺失数据。"""
    total = len(results)
    if total == 0:
        reason = "没有用例结果"
        return {
            key: _na(key, EvaluationDimension.RELIABILITY.value, reason)
            for key in ("error_rate", "timeout_rate", "retry_success", "recovery_rate")
        }

    error_cases = sum(1 for r in results if r.get("status") == "failed")
    timeout_cases = sum(1 for r in results if r.get("status") == "timeout")
    metrics = {
        "error_rate": _metric(
            "error_rate",
            EvaluationDimension.RELIABILITY.value,
            100.0 * (1 - error_cases / total),
            evidence={"error_cases": error_cases, "total": total},
        ),
        "timeout_rate": _metric(
            "timeout_rate",
            EvaluationDimension.RELIABILITY.value,
            100.0 * (1 - timeout_cases / total),
            evidence={"timeout_cases": timeout_cases, "total": total},
        ),
    }

    attempts = [
        attempt
        for result in results
        for attempt in ((result.get("usage") or {}).get("attempts") or [])
    ]
    retry_attempts = [a for a in attempts if int(a.get("attempt", 1)) > 1]
    if retry_attempts:
        retry_successes = sum(1 for a in retry_attempts if a.get("status") == "success")
        metrics["retry_success"] = _metric(
            "retry_success",
            EvaluationDimension.RELIABILITY.value,
            100.0 * retry_successes / len(retry_attempts),
            evidence={"success": retry_successes, "retries": len(retry_attempts)},
        )
    else:
        metrics["retry_success"] = _na(
            "retry_success", EvaluationDimension.RELIABILITY.value, "本次评测未发生重试"
        )

    recovered_cases = 0
    cases_with_failure = 0
    for result in results:
        case_attempts = (result.get("usage") or {}).get("attempts") or []
        had_failure = any(a.get("status") != "success" for a in case_attempts)
        if had_failure:
            cases_with_failure += 1
            if result.get("status") == "completed":
                recovered_cases += 1
    if cases_with_failure:
        metrics["recovery_rate"] = _metric(
            "recovery_rate",
            EvaluationDimension.RELIABILITY.value,
            100.0 * recovered_cases / cases_with_failure,
            evidence={"recovered": recovered_cases, "cases_with_failure": cases_with_failure},
        )
    else:
        metrics["recovery_rate"] = _na(
            "recovery_rate", EvaluationDimension.RELIABILITY.value, "本次评测未发生执行失败"
        )
    return metrics
