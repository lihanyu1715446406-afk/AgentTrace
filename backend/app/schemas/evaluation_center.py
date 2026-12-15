"""Evaluation Center 的 API / 领域数据模型。

与 M6 的 ``schemas/evaluation.py``（内存标准集 + 简单 Evaluator）分开：这里面向
持久化数据集、异步评测任务、七维评分、LLM 评审、报告与版本对比。
"""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, model_validator


class EvaluationDimension(StrEnum):
    """七维能力模型。"""

    TASK_COMPLETION = "task_completion"
    TOOL_CALLING = "tool_calling"
    PLANNING = "planning"
    RAG = "rag"
    MEMORY = "memory"
    PERFORMANCE_COST = "performance_cost"
    RELIABILITY = "reliability"


DIMENSION_LABELS: dict[str, str] = {
    EvaluationDimension.TASK_COMPLETION.value: "任务完成能力",
    EvaluationDimension.TOOL_CALLING.value: "工具调用",
    EvaluationDimension.PLANNING.value: "规划推理",
    EvaluationDimension.RAG.value: "RAG",
    EvaluationDimension.MEMORY.value: "记忆",
    EvaluationDimension.PERFORMANCE_COST.value: "性能与成本",
    EvaluationDimension.RELIABILITY.value: "稳定性",
}

DEFAULT_DIMENSION_WEIGHTS: dict[str, float] = {
    EvaluationDimension.TASK_COMPLETION.value: 25.0,
    EvaluationDimension.TOOL_CALLING.value: 20.0,
    EvaluationDimension.PLANNING.value: 15.0,
    EvaluationDimension.RAG.value: 10.0,
    EvaluationDimension.MEMORY.value: 10.0,
    EvaluationDimension.PERFORMANCE_COST.value: 10.0,
    EvaluationDimension.RELIABILITY.value: 10.0,
}


class AgentKind(StrEnum):
    """可被评测的 Agent 类型。"""

    REACT = "react"
    PLANNING = "planning"
    MULTI_AGENT = "multi_agent"


AGENT_LABELS: dict[str, str] = {
    AgentKind.REACT.value: "ReAct Agent",
    AgentKind.PLANNING.value: "Planning Agent",
    AgentKind.MULTI_AGENT.value: "Multi-Agent Orchestrator",
}

DEFAULT_TOOL_NAMES = ["trace_query", "span_query", "cost_analysis"]
KNOWN_TOOL_NAMES = [
    *DEFAULT_TOOL_NAMES,
    "knowledge_search",
    "memory_search",
]


class ScenarioType(StrEnum):
    """用例场景类型。"""

    NORMAL = "normal"
    ABNORMAL = "abnormal"
    BOUNDARY = "boundary"


SCENARIO_LABELS: dict[str, str] = {
    ScenarioType.NORMAL.value: "正常场景",
    ScenarioType.ABNORMAL.value: "异常场景",
    ScenarioType.BOUNDARY.value: "边界场景",
}


class EvaluationTaskStatus(StrEnum):
    PENDING = "pending"
    QUEUED = "queued"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


TASK_STATUS_LABELS: dict[str, str] = {
    EvaluationTaskStatus.PENDING.value: "待启动",
    EvaluationTaskStatus.QUEUED.value: "排队中",
    EvaluationTaskStatus.RUNNING.value: "运行中",
    EvaluationTaskStatus.PAUSED.value: "已暂停",
    EvaluationTaskStatus.COMPLETED.value: "已完成",
    EvaluationTaskStatus.FAILED.value: "失败",
    EvaluationTaskStatus.CANCELLED.value: "已取消",
}


class EvaluationCaseStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    TIMEOUT = "timeout"
    SKIPPED = "skipped"


class ExpectedToolCall(BaseModel):
    """期望的工具调用：工具名 + 必须出现的参数键。"""

    tool_name: str
    required_args: dict[str, Any] = Field(default_factory=dict)


class EvaluationDatasetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None


class EvaluationDatasetUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None


class EvaluationDatasetRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    dataset_id: str
    name: str
    description: str | None = None
    case_count: int = 0
    created_at: datetime
    updated_at: datetime


class EvaluationCaseCreate(BaseModel):
    case_id: str | None = Field(default=None, max_length=64)
    query: str = Field(min_length=1)
    expected_output: str | None = None
    golden_answer: str | None = None
    expected_task_type: str | None = None
    expected_tool_names: list[str] = Field(default_factory=list)
    expected_tool_args: list[ExpectedToolCall] = Field(default_factory=list)
    expected_facts: list[str] = Field(default_factory=list)
    expected_plan_steps: list[str] = Field(default_factory=list)
    expected_document_ids: list[str] = Field(default_factory=list)
    expected_sources: list[str] = Field(default_factory=list)
    expected_memory_keywords: list[str] = Field(default_factory=list)
    dimension_tags: list[EvaluationDimension] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    scenario_type: ScenarioType = ScenarioType.NORMAL
    metadata: dict | None = None
    enabled: bool = True


class EvaluationCaseUpdate(BaseModel):
    query: str | None = Field(default=None, min_length=1)
    expected_output: str | None = None
    golden_answer: str | None = None
    expected_task_type: str | None = None
    expected_tool_names: list[str] | None = None
    expected_tool_args: list[ExpectedToolCall] | None = None
    expected_facts: list[str] | None = None
    expected_plan_steps: list[str] | None = None
    expected_document_ids: list[str] | None = None
    expected_sources: list[str] | None = None
    expected_memory_keywords: list[str] | None = None
    dimension_tags: list[EvaluationDimension] | None = None
    tags: list[str] | None = None
    scenario_type: ScenarioType | None = None
    metadata: dict | None = None
    enabled: bool | None = None


class EvaluationCaseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    case_id: str
    dataset_id: str
    query: str
    expected_output: str | None = None
    golden_answer: str | None = None
    expected_task_type: str | None = None
    expected_tool_names: list[str] = Field(default_factory=list)
    expected_tool_args: list[dict] = Field(default_factory=list)
    expected_facts: list[str] = Field(default_factory=list)
    expected_plan_steps: list[str] = Field(default_factory=list)
    expected_document_ids: list[str] = Field(default_factory=list)
    expected_sources: list[str] = Field(default_factory=list)
    expected_memory_keywords: list[str] = Field(default_factory=list)
    dimension_tags: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    scenario_type: str
    metadata: dict | None = Field(
        default=None,
        validation_alias=AliasChoices("metadata_", "metadata"),
    )
    enabled: bool
    created_at: datetime
    updated_at: datetime


class EvaluationDatasetDetail(BaseModel):
    dataset: EvaluationDatasetRead
    cases: list[EvaluationCaseRead] = Field(default_factory=list)


class _StrictAgentConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class ReactAgentConfig(_StrictAgentConfig):
    system_prompt: str | None = Field(default=None, max_length=8000)


class PlanningAgentConfig(_StrictAgentConfig):
    max_replan: int = Field(default=3, ge=0, le=5)


class MultiAgentConfig(_StrictAgentConfig):
    pipeline: bool = False
    reflect: bool = True
    use_retrieval: bool = True
    max_reanalyses: int = Field(default=1, ge=0, le=3)


def normalize_agent_config(agent_kind: AgentKind, config: dict[str, Any]) -> dict[str, Any]:
    """Validate and freeze the supported runtime options for the selected Agent."""
    schemas = {
        AgentKind.REACT: ReactAgentConfig,
        AgentKind.PLANNING: PlanningAgentConfig,
        AgentKind.MULTI_AGENT: MultiAgentConfig,
    }
    parsed = schemas[agent_kind](**config)
    return parsed.model_dump(exclude_none=True)


class EvaluationTaskCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    project_id: uuid.UUID
    dataset_id: str
    agent_kind: AgentKind = AgentKind.MULTI_AGENT
    agent_version: str = Field(default="v1", max_length=64)
    agent_model: str | None = Field(default=None, max_length=128)
    agent_config: dict = Field(default_factory=dict)
    tool_names: list[str] = Field(default_factory=lambda: list(DEFAULT_TOOL_NAMES))
    dimension_weights: dict[str, float] = Field(
        default_factory=lambda: dict(DEFAULT_DIMENSION_WEIGHTS)
    )
    metric_weights: dict[str, float] = Field(default_factory=dict)
    metric_config: dict = Field(default_factory=dict)
    pass_threshold: float = Field(default=60.0, ge=0, le=100)
    enable_llm_judge: bool = True
    judge_model: str | None = Field(default=None, max_length=128)
    judge_min_confidence: float = Field(default=0.5, ge=0, le=1)
    case_timeout_seconds: int = Field(default=120, ge=5, le=1800)
    max_retries: int = Field(default=0, ge=0, le=3)

    @model_validator(mode="after")
    def _validate_task_config(self) -> EvaluationTaskCreate:
        unknown_dimensions = set(self.dimension_weights) - set(DIMENSION_LABELS)
        if unknown_dimensions:
            raise ValueError(f"未知评测维度：{sorted(unknown_dimensions)}")
        total = sum(self.dimension_weights.values())
        if abs(total - 100.0) > 0.01:
            raise ValueError(f"维度权重总和必须为 100，当前为 {total}")
        unknown_tools = set(self.tool_names) - set(KNOWN_TOOL_NAMES)
        if unknown_tools:
            raise ValueError(f"未知工具：{sorted(unknown_tools)}")
        self.agent_config = normalize_agent_config(self.agent_kind, self.agent_config)
        return self


class EvaluationTaskRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    task_id: str
    project_id: uuid.UUID
    name: str
    dataset_id: str
    agent_kind: str
    agent_version: str
    agent_model: str
    agent_config: dict = Field(default_factory=dict)
    tool_names: list[str] = Field(default_factory=list)
    dimension_weights: dict[str, float] = Field(default_factory=dict)
    metric_weights: dict[str, float] = Field(default_factory=dict)
    metric_config: dict = Field(default_factory=dict)
    pass_threshold: float
    enable_llm_judge: bool
    judge_model: str
    judge_min_confidence: float
    case_timeout_seconds: int
    max_retries: int
    status: str
    progress: float
    total_cases: int
    completed_cases: int
    passed_cases: int
    failed_cases: int
    error_cases: int
    timeout_cases: int
    overall_score: float | None = None
    pass_rate: float | None = None
    report: dict | None = None
    error_message: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None
    updated_at: datetime


class EvaluationTaskSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    task_id: str
    name: str
    dataset_id: str
    agent_kind: str
    agent_version: str
    agent_model: str
    status: str
    progress: float
    total_cases: int
    completed_cases: int
    passed_cases: int
    failed_cases: int
    error_cases: int
    timeout_cases: int
    overall_score: float | None = None
    pass_rate: float | None = None
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None


class MetricScore(BaseModel):
    """单个指标得分；score=None 表示不适用/证据不足，绝不当作 0。"""

    key: str
    label: str
    dimension: str
    score: float | None = None
    applicable: bool = True
    weight: float = 1.0
    reason: str | None = None
    evidence: dict | None = None


class DimensionScore(BaseModel):
    """七维中的一维；applicable=False 时不参与综合评分。"""

    key: str
    label: str
    score: float | None = None
    weight: float = 0.0
    applicable: bool = True
    passed: bool | None = None
    reason: str | None = None
    metrics: dict[str, MetricScore] = Field(default_factory=dict)


class JudgeScore(BaseModel):
    score: float = Field(ge=0, le=100)
    confidence: float = Field(ge=0, le=1)
    reason: str = ""
    evidence: str = ""


class JudgeVerdict(BaseModel):
    """独立评审模型的结构化输出。没有证据的字段必须为 null。"""

    correctness: JudgeScore | None = None
    completeness: JudgeScore | None = None
    fact_coverage: JudgeScore | None = None
    missing_facts: list[str] = Field(default_factory=list)
    plan_reasonableness: JudgeScore | None = None
    context_relevance: JudgeScore | None = None
    answer_faithfulness: JudgeScore | None = None
    overall_pass: bool | None = None
    failure_reasons: list[str] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)
    not_applicable_reasons: dict[str, str] = Field(default_factory=dict)


class ToolCallEvidence(BaseModel):
    tool_name: str
    args: dict = Field(default_factory=dict)
    output: str | None = None
    ok: bool = True
    error: str | None = None
    duration_ms: int | None = None
    started_at: datetime | None = None


class TokenUsageEvidence(BaseModel):
    model_name: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    cost: float | None = None


class ExecutionEvidence(BaseModel):
    """一次 Agent 执行的标准化证据，供规则指标和评审模型共同使用。"""

    answer: str = ""
    task_type: str | None = None
    tool_calls: list[ToolCallEvidence] = Field(default_factory=list)
    plan_steps: list[dict] = Field(default_factory=list)
    executed_steps: list[dict] = Field(default_factory=list)
    replan_count: int = 0
    knowledge_hits: list[dict] = Field(default_factory=list)
    memory_hits: list[dict] = Field(default_factory=list)
    usage: dict = Field(default_factory=dict)
    duration_ms: int | None = None
    error: str | None = None
    timed_out: bool = False
    raw: dict = Field(default_factory=dict)


class EvaluationCaseResultRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    result_id: str
    task_id: str
    case_id: str
    trace_id: str | None = None
    status: str
    input_snapshot: dict = Field(default_factory=dict)
    actual_output: str = ""
    actual_task_type: str | None = None
    tool_calls: list[dict] = Field(default_factory=list)
    plan: list[dict] = Field(default_factory=list)
    executed_steps: list[dict] = Field(default_factory=list)
    replan_count: int = 0
    knowledge_hits: list[dict] = Field(default_factory=list)
    memory_hits: list[dict] = Field(default_factory=list)
    dimensions: dict = Field(default_factory=dict)
    metrics: dict = Field(default_factory=dict)
    overall_score: float | None = None
    passed: bool | None = None
    failure_reasons: list[str] = Field(default_factory=list)
    judge: dict | None = None
    usage: dict = Field(default_factory=dict)
    duration_ms: int | None = None
    retry_count: int = 0
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime


class FailureReason(BaseModel):
    reason: str
    count: int
    category: Literal[
        "execution", "timeout", "tool", "planning", "retrieval", "memory", "quality", "other"
    ] = "other"


class RecommendationResult(BaseModel):
    source: Literal["llm", "rule"] = "rule"
    items: list[str] = Field(default_factory=list)
    error: str | None = None


class PerformanceSummary(BaseModel):
    avg_duration_ms: float | None = None
    p95_duration_ms: float | None = None
    total_tokens: int = 0
    agent_tokens: int = 0
    judge_tokens: int = 0
    total_cost: float | None = None
    agent_cost: float | None = None
    judge_cost: float | None = None
    cost_per_case: float | None = None
    tokens_per_case: float | None = None
    case_count: int = 0


class ScenarioSummary(BaseModel):
    """按场景分层的统计，用于检查正常/异常/边界样本是否被某类问题拖垮。"""

    total: int = 0
    passed: int = 0
    pass_rate: float | None = None
    average_score: float | None = None


class EvaluationReport(BaseModel):
    task_id: str
    dataset_id: str
    dataset_name: str
    agent_kind: str
    agent_version: str
    agent_model: str
    dataset_fingerprint: str | None = None
    scoring_fingerprint: str | None = None
    scoring_version: str | None = None
    overall_score: float | None = None
    pass_threshold: float = 60.0
    passed: bool | None = None
    pass_rate: float | None = None
    average_case_score: float | None = None
    score_std: float | None = None
    counts: dict[str, int] = Field(default_factory=dict)
    dimensions: dict[str, DimensionScore] = Field(default_factory=dict)
    dimension_pass_rates: dict[str, float | None] = Field(default_factory=dict)
    scenario_breakdown: dict[str, ScenarioSummary] = Field(default_factory=dict)
    weakest_dimension: str | None = None
    failure_reasons: list[FailureReason] = Field(default_factory=list)
    performance: PerformanceSummary = Field(default_factory=PerformanceSummary)
    recommendations: RecommendationResult = Field(default_factory=RecommendationResult)
    weights_used: dict[str, float] = Field(default_factory=dict)
    renormalized: bool = False
    insufficient_evidence: bool = False
    generated_at: datetime


class ComparisonRun(BaseModel):
    task_id: str
    name: str
    agent_kind: str
    agent_version: str
    agent_model: str
    overall_score: float | None = None
    pass_rate: float | None = None
    dimension_scores: dict[str, float | None] = Field(default_factory=dict)
    performance: PerformanceSummary = Field(default_factory=PerformanceSummary)
    completed_at: datetime | None = None


class ComparisonResponse(BaseModel):
    comparable: bool
    reasons: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    dataset_id: str | None = None
    dataset_name: str | None = None
    dimensions: list[str] = Field(default_factory=list)
    runs: list[ComparisonRun] = Field(default_factory=list)
    best_run_id: str | None = None


class TrendPoint(BaseModel):
    task_id: str
    name: str
    agent_kind: str
    agent_version: str
    agent_model: str
    overall_score: float | None = None
    pass_rate: float | None = None
    avg_duration_ms: float | None = None
    p95_duration_ms: float | None = None
    total_tokens: int = 0
    total_cost: float | None = None
    completed_at: datetime | None = None


class DashboardSummary(BaseModel):
    dataset_count: int = 0
    task_count: int = 0
    completed_count: int = 0
    running_count: int = 0
    total_cases_evaluated: int = 0
    latest_task: EvaluationTaskSummary | None = None
    recent_tasks: list[EvaluationTaskSummary] = Field(default_factory=list)


class DatasetImportRequest(BaseModel):
    format: Literal["json", "csv"] = "json"
    content: str
    mode: Literal["upsert", "append"] = "upsert"


class DatasetImportResult(BaseModel):
    created: int = 0
    updated: int = 0
    skipped: int = 0
    errors: list[str] = Field(default_factory=list)
    dataset: EvaluationDatasetRead


class AgentConfigField(BaseModel):
    key: str
    label: str
    description: str
    type: Literal["text", "integer", "boolean"]
    default: str | int | bool | None = None
    minimum: int | None = None
    maximum: int | None = None
    max_length: int | None = None
    visible_when: dict[str, Any] | None = None


class AgentCatalogItem(BaseModel):
    kind: str
    label: str
    description: str
    default_tools: list[str] = Field(default_factory=list)
    supports_planning: bool = False
    config_fields: list[AgentConfigField] = Field(default_factory=list)


# ---- 兼容 M6 的旧接口，保留在原 schemas/evaluation.py 中；这里只做集中导出 ----

__all__ = [
    "AgentCatalogItem",
    "AgentKind",
    "AGENT_LABELS",
    "ComparisonResponse",
    "ComparisonRun",
    "DashboardSummary",
    "DatasetImportRequest",
    "DatasetImportResult",
    "DEFAULT_DIMENSION_WEIGHTS",
    "DEFAULT_TOOL_NAMES",
    "DIMENSION_LABELS",
    "DimensionScore",
    "EvaluationCaseCreate",
    "EvaluationCaseRead",
    "EvaluationCaseResultRead",
    "EvaluationCaseStatus",
    "EvaluationCaseUpdate",
    "EvaluationDatasetCreate",
    "EvaluationDatasetDetail",
    "EvaluationDatasetRead",
    "EvaluationDatasetUpdate",
    "EvaluationDimension",
    "EvaluationReport",
    "EvaluationTaskCreate",
    "EvaluationTaskRead",
    "EvaluationTaskStatus",
    "EvaluationTaskSummary",
    "ExecutionEvidence",
    "ExpectedToolCall",
    "FailureReason",
    "JudgeScore",
    "JudgeVerdict",
    "KNOWN_TOOL_NAMES",
    "MetricScore",
    "PerformanceSummary",
    "RecommendationResult",
    "SCENARIO_LABELS",
    "ScenarioSummary",
    "ScenarioType",
    "TASK_STATUS_LABELS",
    "TokenUsageEvidence",
    "ToolCallEvidence",
    "TrendPoint",
]
