"""LLM-as-a-Judge：独立评审模型对任务完成质量、规划、RAG 上下文做语义评分。

原则：
- 评审模型与被测 Agent 使用独立客户端/独立回调，失败不影响被测执行；
- 每个评分必须给 reason 与 confidence；
- 没有证据的维度返回 null（N/A），绝不把缺失数据当 0 分。
"""

from __future__ import annotations

import asyncio
import json
from typing import Any, cast

from langchain_core.language_models.chat_models import BaseChatModel
from pydantic import BaseModel, Field

from ..schemas.evaluation_center import ExecutionEvidence, JudgeScore, JudgeVerdict

_JUDGE_PROMPT = """你是 AgentTrace 的独立评测裁判（LLM-as-a-Judge）。请根据下面提供的
真实执行证据，评估被测 Agent 这一次任务的质量。

【测试用例】
{case}

【实际执行证据】
{evidence}

评分字段（每个维度都用「分数 + 置信度 + 理由」三个扁平字段）：
- correctness / correctness_confidence / correctness_reason
- completeness / completeness_confidence / completeness_reason
- fact_coverage / fact_coverage_confidence / fact_coverage_reason
- plan_reasonableness / plan_reasonableness_confidence / plan_reasonableness_reason
- context_relevance / context_relevance_confidence / context_relevance_reason
- answer_faithfulness / answer_faithfulness_confidence / answer_faithfulness_reason

硬性要求：
1. 分数为 0-100 的数字，置信度为 0-1 的数字，理由为一句话中文。
2. 如果某维度没有证据（例如没有答案、没有计划、没有检索结果），该分数必须返回 null，
   并在 not_applicable_reasons 里说明原因；绝对不要用 0 分代替“无证据”。
3. correctness/completeness 只在有实际答案时评分；fact_coverage 只在 expected_facts
   非空时评分，按「语义上覆盖了多少条期望事实」打分（允许同义改写），并把未覆盖的事实
   原样放进 missing_facts；plan_reasonableness 只在有计划时评分；
   context_relevance/answer_faithfulness 只在有知识检索结果时评分。
4. overall_pass 表示这次任务是否实际完成并满足要求；无法判断时返回 null。
5. failure_reasons 用简短中文列出失败原因；suggestions 给出可执行的改进建议。
6. 只依据提供的证据判断，不要编造数据。
"""

_RECOMMEND_PROMPT = """你是 AgentTrace 的评测报告顾问。根据下面这次评测的汇总结果，
给出 3~5 条可执行的 Agent 优化建议。建议要针对最薄弱维度和主要失败原因，具体、可落地，
不要泛泛而谈；不要编造评测中没有的数据。

评测汇总：
{summary}

请返回 items 列表（每条一句中文建议）。
"""


class RecommendationDraft(BaseModel):
    items: list[str] = Field(default_factory=list)


class _RawJudgeVerdict(BaseModel):
    """评审模型的结构化原始输出。

    刻意使用扁平字段（分数/置信度/理由各自独立），避免部分模型把嵌套
    ``JudgeScore`` 退化成裸数字导致整个 verdict 校验失败。再由代码转成
    内部 ``JudgeVerdict``。
    """

    correctness: float | None = None
    correctness_confidence: float | None = None
    correctness_reason: str = ""
    completeness: float | None = None
    completeness_confidence: float | None = None
    completeness_reason: str = ""
    fact_coverage: float | None = None
    fact_coverage_confidence: float | None = None
    fact_coverage_reason: str = ""
    missing_facts: list[str] = Field(default_factory=list)
    plan_reasonableness: float | None = None
    plan_reasonableness_confidence: float | None = None
    plan_reasonableness_reason: str = ""
    context_relevance: float | None = None
    context_relevance_confidence: float | None = None
    context_relevance_reason: str = ""
    answer_faithfulness: float | None = None
    answer_faithfulness_confidence: float | None = None
    answer_faithfulness_reason: str = ""
    overall_pass: bool | None = None
    failure_reasons: list[str] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)
    not_applicable_reasons: dict[str, str] = Field(default_factory=dict)


def _judge_score(
    score: float | None,
    confidence: float | None,
    reason: str,
) -> JudgeScore | None:
    if score is None:
        return None
    normalized_score = max(0.0, min(100.0, float(score)))
    raw_confidence = 0.8 if confidence is None else float(confidence)
    # 兼容少数模型把置信度写成 0-100 的情况
    if raw_confidence > 1:
        raw_confidence = raw_confidence / 100
    normalized_confidence = max(0.0, min(1.0, raw_confidence))
    return JudgeScore(
        score=normalized_score,
        confidence=normalized_confidence,
        reason=reason or "",
    )


def _to_verdict(raw: _RawJudgeVerdict) -> JudgeVerdict:
    return JudgeVerdict(
        correctness=_judge_score(
            raw.correctness, raw.correctness_confidence, raw.correctness_reason
        ),
        completeness=_judge_score(
            raw.completeness, raw.completeness_confidence, raw.completeness_reason
        ),
        fact_coverage=_judge_score(
            raw.fact_coverage, raw.fact_coverage_confidence, raw.fact_coverage_reason
        ),
        missing_facts=list(raw.missing_facts),
        plan_reasonableness=_judge_score(
            raw.plan_reasonableness,
            raw.plan_reasonableness_confidence,
            raw.plan_reasonableness_reason,
        ),
        context_relevance=_judge_score(
            raw.context_relevance,
            raw.context_relevance_confidence,
            raw.context_relevance_reason,
        ),
        answer_faithfulness=_judge_score(
            raw.answer_faithfulness,
            raw.answer_faithfulness_confidence,
            raw.answer_faithfulness_reason,
        ),
        overall_pass=raw.overall_pass,
        failure_reasons=list(raw.failure_reasons),
        suggestions=list(raw.suggestions),
        not_applicable_reasons=dict(raw.not_applicable_reasons),
    )


def _case_payload(case: Any) -> dict:
    """兼容 ORM 对象与 Pydantic 用例模型。"""

    def get(name: str, default: Any = None) -> Any:
        if isinstance(case, dict):
            return case.get(name, default)
        return getattr(case, name, default)

    return {
        "case_id": get("case_id"),
        "query": get("query"),
        "expected_output": get("expected_output"),
        "golden_answer": get("golden_answer"),
        "expected_task_type": get("expected_task_type"),
        "expected_tool_names": get("expected_tool_names") or [],
        # 数据集里的 "超时|timeout" 是给确定性匹配的同义写法；给评审模型看规范表述即可。
        "expected_facts": [str(f).split("|")[0] for f in (get("expected_facts") or [])],
        "expected_plan_steps": get("expected_plan_steps") or [],
        "expected_document_ids": get("expected_document_ids") or [],
        "expected_sources": get("expected_sources") or [],
        "expected_memory_keywords": get("expected_memory_keywords") or [],
        "scenario_type": get("scenario_type"),
    }


def _evidence_payload(evidence: ExecutionEvidence) -> dict:
    return {
        "answer": evidence.answer,
        "task_type": evidence.task_type,
        "tool_calls": [
            {
                "tool_name": call.tool_name,
                "args": call.args,
                "ok": call.ok,
                "error": call.error,
                "output": (call.output or "")[:1200],
            }
            for call in evidence.tool_calls[:20]
        ],
        "plan_steps": evidence.plan_steps,
        "executed_steps": evidence.executed_steps,
        "replan_count": evidence.replan_count,
        "knowledge_hits": [
            {
                "document_id": hit.get("document_id"),
                "source": hit.get("source"),
                "title": hit.get("title"),
                "text": (hit.get("text") or "")[:800],
                "score": hit.get("score"),
            }
            for hit in evidence.knowledge_hits[:8]
        ],
        "memory_hits": [
            {
                "memory_id": hit.get("memory_id"),
                "memory_type": hit.get("memory_type"),
                "content": (hit.get("content") or "")[:800],
            }
            for hit in evidence.memory_hits[:8]
        ],
        "execution_error": evidence.error,
        "timed_out": evidence.timed_out,
        "duration_ms": evidence.duration_ms,
    }


async def judge_case(
    judge_llm: BaseChatModel,
    *,
    case: Any,
    evidence: ExecutionEvidence,
    timeout_seconds: int = 60,
    max_attempts: int = 2,
) -> tuple[JudgeVerdict | None, str | None]:
    """调用独立评审模型；失败返回 (None, error)，由调用方标记 N/A。"""
    prompt = _JUDGE_PROMPT.format(
        case=json.dumps(_case_payload(case), ensure_ascii=False, default=str),
        evidence=json.dumps(_evidence_payload(evidence), ensure_ascii=False, default=str),
    )
    runnable = judge_llm.with_structured_output(_RawJudgeVerdict, method="function_calling")
    last_error: str | None = None
    for _ in range(max_attempts):
        try:
            raw = cast(
                _RawJudgeVerdict,
                await asyncio.wait_for(runnable.ainvoke(prompt), timeout=timeout_seconds),
            )
            return _to_verdict(raw), None
        except TimeoutError:
            last_error = f"评审模型超时（{timeout_seconds}s）"
        except Exception as exc:  # 评审失败不应影响规则指标
            last_error = str(exc)
    return None, last_error


async def generate_recommendations(
    judge_llm: BaseChatModel,
    *,
    summary: dict,
    timeout_seconds: int = 60,
) -> tuple[list[str], str | None]:
    """用评审模型生成 AI 优化建议；失败时由报告层回退到规则建议。"""
    prompt = _RECOMMEND_PROMPT.format(summary=json.dumps(summary, ensure_ascii=False, default=str))
    runnable = judge_llm.with_structured_output(RecommendationDraft, method="function_calling")
    try:
        draft = cast(
            RecommendationDraft,
            await asyncio.wait_for(runnable.ainvoke(prompt), timeout=timeout_seconds),
        )
        return list(draft.items), None
    except Exception as exc:
        return [], str(exc)
