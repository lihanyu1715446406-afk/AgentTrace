"""Evaluation Center 持久化模型：数据集、用例、评测任务、逐用例结果。

与 M6 的内存版 ``STANDARD_DATASET`` / ``Evaluator`` 解耦：这里是可管理、可追溯、
可版本对比的评测系统。评测执行产生的 Trace/Span/TokenUsage 仍写回既有
``traces`` / ``spans`` / ``token_usages`` 表，所以报告里的 Trace ID 能直接跳到
现有 Trace 详情页。
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, UUIDPrimaryKeyMixin


class EvaluationDataset(Base, UUIDPrimaryKeyMixin):
    """一个可复用的评测数据集。"""

    __tablename__ = "evaluation_datasets"

    dataset_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class EvaluationCase(Base, UUIDPrimaryKeyMixin):
    """数据集中的一条测试用例。

    字段覆盖任务书要求：输入、预期结果、评测维度、标签、场景类型；额外提供
    工具参数、计划步骤、RAG 文档、Memory 关键词等可选证据锚点，供确定性指标使用。
    """

    __tablename__ = "evaluation_cases"
    __table_args__ = (
        UniqueConstraint("dataset_id", "case_id", name="uq_evaluation_cases_dataset_case"),
    )

    case_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    dataset_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("evaluation_datasets.dataset_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    query: Mapped[str] = mapped_column(Text, nullable=False)
    expected_output: Mapped[str | None] = mapped_column(Text)
    golden_answer: Mapped[str | None] = mapped_column(Text)
    expected_task_type: Mapped[str | None] = mapped_column(String(64))
    expected_tool_names: Mapped[list[str]] = mapped_column(JSONB, default=list)
    expected_tool_args: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    expected_facts: Mapped[list[str]] = mapped_column(JSONB, default=list)
    expected_plan_steps: Mapped[list[str]] = mapped_column(JSONB, default=list)
    expected_document_ids: Mapped[list[str]] = mapped_column(JSONB, default=list)
    expected_sources: Mapped[list[str]] = mapped_column(JSONB, default=list)
    expected_memory_keywords: Mapped[list[str]] = mapped_column(JSONB, default=list)
    dimension_tags: Mapped[list[str]] = mapped_column(JSONB, default=list)
    tags: Mapped[list[str]] = mapped_column(JSONB, default=list)
    scenario_type: Mapped[str] = mapped_column(String(32), nullable=False, default="normal")
    metadata_: Mapped[dict | None] = mapped_column("metadata", JSONB)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class EvaluationTask(Base, UUIDPrimaryKeyMixin):
    """一次评测任务：绑定数据集、Agent 版本和评分配置。"""

    __tablename__ = "evaluation_tasks"

    task_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    dataset_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("evaluation_datasets.dataset_id"),
        nullable=False,
        index=True,
    )
    agent_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    agent_version: Mapped[str] = mapped_column(String(64), nullable=False, default="v1")
    agent_model: Mapped[str] = mapped_column(String(128), nullable=False)
    agent_config: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    tool_names: Mapped[list[str]] = mapped_column(JSONB, default=list)
    dimension_weights: Mapped[dict[str, float]] = mapped_column(JSONB, default=dict)
    metric_weights: Mapped[dict[str, float]] = mapped_column(JSONB, default=dict)
    metric_config: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    pass_threshold: Mapped[float] = mapped_column(Float, nullable=False, default=60.0)
    enable_llm_judge: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    judge_model: Mapped[str] = mapped_column(String(128), nullable=False)
    judge_min_confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    case_timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=120)
    max_retries: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending", index=True)
    progress: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    total_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completed_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    passed_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    timeout_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    overall_score: Mapped[float | None] = mapped_column(Float)
    pass_rate: Mapped[float | None] = mapped_column(Float)
    report: Mapped[dict | None] = mapped_column(JSONB)
    error_message: Mapped[str | None] = mapped_column(Text)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class EvaluationCaseResult(Base, UUIDPrimaryKeyMixin):
    """单条用例的真实执行结果、指标、评分理由与 Trace 证据。"""

    __tablename__ = "evaluation_case_results"
    __table_args__ = (
        UniqueConstraint("task_id", "case_id", name="uq_evaluation_results_task_case"),
    )

    result_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    task_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("evaluation_tasks.task_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    case_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    trace_id: Mapped[str | None] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    input_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    actual_output: Mapped[str] = mapped_column(Text, nullable=False, default="")
    actual_task_type: Mapped[str | None] = mapped_column(String(64))
    tool_calls: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    plan: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    executed_steps: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    replan_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    knowledge_hits: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    memory_hits: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    dimensions: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    overall_score: Mapped[float | None] = mapped_column(Float)
    passed: Mapped[bool | None] = mapped_column(Boolean)
    failure_reasons: Mapped[list[str]] = mapped_column(JSONB, default=list)
    judge: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    usage: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
