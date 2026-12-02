"""业务 Trace 与评测 Trace 的隔离条件。

评测 Runner 会把每条用例的 Trace 写回被测项目，便于在现有 Trace 详情页查看证据；
但这些 ``eval:*`` Trace 不应出现在业务查询、项目级成本聚合与 Overview 中，否则
「项目共有几条 Trace / 平均成本多少」这类用例会被评测自身污染。

约定：评测 Trace 的 ``metadata.source == "evaluation"``（见 ``evaluation/trace_writer.py``）。
用 ``IS DISTINCT FROM`` 而不是 ``!=``，保证没有 metadata 的业务 Trace 不会被 NULL 过滤掉。
"""

from __future__ import annotations

from sqlalchemy.sql.elements import ColumnElement

from ..models import Span, Trace

EVALUATION_SOURCE = "evaluation"


def business_trace_filter() -> ColumnElement[bool]:
    """只保留业务 Trace（排除评测产生的 Trace）。"""
    return Trace.metadata_["source"].astext.is_distinct_from(EVALUATION_SOURCE)


def business_span_filter() -> ColumnElement[bool]:
    """只保留业务 Span（评测 Span 的 metadata.source 同为 evaluation）。"""
    return Span.metadata_["source"].astext.is_distinct_from(EVALUATION_SOURCE)
