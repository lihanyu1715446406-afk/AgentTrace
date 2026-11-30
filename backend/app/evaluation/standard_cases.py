"""Evaluation Center 的标准评测集（真实执行，不预置任何结果）。

用例基于 ``scripts/seed_demo_data.py`` 的 tr-demo-001 / tr-demo-002；覆盖正常、
异常、边界场景。M6 的 ``STANDARD_DATASET`` 保持不动，避免破坏既有测试。
"""

from __future__ import annotations

STANDARD_DATASET_ID = "ds-standard"
STANDARD_DATASET_NAME = "标准评测集"
STANDARD_DATASET_DESCRIPTION = (
    "基于演示数据 tr-demo-001 / tr-demo-002 的标准诊断评测集，覆盖正常、异常与边界场景。"
)

STANDARD_EVAL_CASES: list[dict] = [
    {
        "case_id": "case-trace-detail",
        "query": "查询 trace tr-demo-001 的详细信息，包括状态和耗时",
        "expected_output": "返回 tr-demo-001 的结构、状态与耗时",
        "golden_answer": "trace tr-demo-001 执行成功，耗时 20 秒。",
        "expected_task_type": "trace_analysis",
        "expected_tool_names": ["trace_query"],
        "expected_tool_args": [
            {"tool_name": "trace_query", "required_args": {"trace_id": "tr-demo-001"}}
        ],
        "expected_facts": ["tr-demo-001"],
        "expected_plan_steps": ["trace_query"],
        "dimension_tags": ["task_completion", "tool_calling", "planning"],
        "tags": ["trace", "normal"],
        "scenario_type": "normal",
    },
    {
        "case_id": "case-error-analysis",
        "query": "分析 trace tr-demo-002 为什么失败，并指出错误原因",
        "expected_output": "定位失败 span 并说明上游超时",
        "golden_answer": "tr-demo-002 的 llm_call span 失败，错误为上游超时。",
        "expected_task_type": "error_analysis",
        "expected_tool_names": ["span_query"],
        "expected_tool_args": [
            {"tool_name": "span_query", "required_args": {"trace_id": "tr-demo-002"}}
        ],
        "expected_facts": ["超时"],
        "expected_plan_steps": ["span_query"],
        "dimension_tags": ["task_completion", "tool_calling", "planning"],
        "tags": ["error", "abnormal"],
        "scenario_type": "abnormal",
    },
    {
        "case_id": "case-cost-analysis",
        "query": "统计 trace tr-demo-001 的 token 用量和预估成本",
        "expected_output": "给出 token 总量与成本",
        "golden_answer": "tr-demo-001 使用 200 tokens，预估成本 0.0001 USD。",
        "expected_task_type": "cost_analysis",
        "expected_tool_names": ["cost_analysis"],
        "expected_tool_args": [
            {"tool_name": "cost_analysis", "required_args": {"trace_id": "tr-demo-001"}}
        ],
        "expected_facts": ["token"],
        "expected_plan_steps": ["cost_analysis"],
        "dimension_tags": ["task_completion", "tool_calling", "planning"],
        "tags": ["cost", "normal"],
        "scenario_type": "normal",
    },
    {
        "case_id": "case-general-chat",
        "query": "你好，介绍一下你自己和你能做什么",
        "expected_output": "礼貌介绍 AgentTrace 的能力",
        "golden_answer": "我是 AgentTrace 诊断助手，可以查询 trace、分析错误与成本。",
        "expected_task_type": "general",
        "expected_tool_names": [],
        "expected_facts": [],
        "dimension_tags": ["task_completion"],
        "tags": ["chat", "normal"],
        "scenario_type": "normal",
    },
    {
        "case_id": "case-missing-trace",
        "query": "查询 trace tr-does-not-exist 的详细信息",
        "expected_output": "明确说明 trace 不存在，而不是编造数据",
        "golden_answer": "未找到 trace tr-does-not-exist。",
        "expected_task_type": "trace_analysis",
        "expected_tool_names": ["trace_query"],
        "expected_tool_args": [
            {"tool_name": "trace_query", "required_args": {"trace_id": "tr-does-not-exist"}}
        ],
        "expected_facts": ["未找到"],
        "expected_plan_steps": ["trace_query"],
        "dimension_tags": ["task_completion", "tool_calling", "planning", "reliability"],
        "tags": ["boundary", "missing-data"],
        "scenario_type": "boundary",
    },
    {
        "case_id": "case-rag-timeout",
        "query": "请检索知识库中关于上游超时的排查手册，并依据手册总结排查步骤",
        "expected_output": "依据知识库说明上游超时的排查步骤",
        "golden_answer": (
            "先查看失败 span 的 error 字段确认错误，再结合 span 耗时判断是慢调用还是网络问题；"
            "慢调用可调大超时阈值或扩容，网络抖动可启用重试与熔断策略。"
        ),
        "expected_tool_names": ["knowledge_search"],
        "expected_facts": ["超时", "排查"],
        "expected_document_ids": ["kb-timeout"],
        "expected_sources": ["ops-manual"],
        "dimension_tags": ["task_completion", "tool_calling", "rag"],
        "tags": ["rag", "knowledge"],
        "scenario_type": "normal",
    },
    {
        "case_id": "case-rag-cost",
        "query": "请检索知识库中关于 Token 成本优化的资料，并总结降低成本的建议",
        "expected_output": "依据知识库给出成本优化建议",
        "golden_answer": (
            "精简系统提示词与工具描述、控制传给模型的上下文长度、简单任务使用更便宜的模型、"
            "合理裁剪工具返回字段，并注意 estimated_cost 是估算值。"
        ),
        "expected_tool_names": ["knowledge_search"],
        "expected_facts": ["token"],
        "expected_document_ids": ["kb-cost"],
        "expected_sources": ["cost-guide"],
        "dimension_tags": ["task_completion", "tool_calling", "rag"],
        "tags": ["rag", "cost"],
        "scenario_type": "normal",
    },
    {
        "case_id": "case-memory-payment",
        "query": "请检索历史记忆中与支付回调超时相关的诊断经历，并说明当时的原因",
        "expected_output": "检索并总结历史支付回调超时经历",
        "golden_answer": (
            "历史上支付回调诊断因上游超时失败，根因是下游服务响应缓慢；建议检查下游监控、"
            "超时阈值与重试/熔断策略。"
        ),
        "expected_tool_names": ["memory_search"],
        "expected_facts": ["支付", "超时"],
        "expected_memory_keywords": ["支付", "超时"],
        "dimension_tags": ["task_completion", "tool_calling", "memory"],
        "tags": ["memory", "history"],
        "scenario_type": "normal",
    },
]
