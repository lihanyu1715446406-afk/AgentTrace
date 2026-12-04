"""任务规划器：根据意图生成结构化的分步执行计划。"""

from __future__ import annotations

import json
from typing import cast

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.tools import BaseTool

from ...core.config import get_settings
from ...schemas.planning import ExecutionPlan, Intent

_PLAN_PROMPT = """你是 AgentTrace 诊断平台的计划生成器。
请根据用户意图，生成一个由若干步骤组成的执行计划。

可用工具（全部只读，含真实参数 schema）：
{tools}

用户提问：{query}
任务类型：{task_type}
意图参数：{intent}
{context}

每步指定已注册 tool_name 和 tool_args，步骤按依赖顺序且 step_id 唯一。
参数可引用本计划先前成功步骤的 JSON 输出：{{"$ref":"1.traces.0.trace_id"}}。
不要引用未来步骤、失败步骤或其他轮计划。不要重复已经完成且仍有效的工作。
步骤数量不要超过 {max_steps}。
"""


class TaskPlanner:
    """用 LLM 结构化输出生成执行计划。"""

    def __init__(self, llm: BaseChatModel, tools: list[BaseTool] | None = None) -> None:
        self._llm = llm
        self._tools = tools or []

    async def plan(self, query: str, intent: Intent, *, context: str = "") -> ExecutionPlan:
        """根据意图生成 ``ExecutionPlan``；``context`` 用于重规划时携带失败原因。"""
        runnable = self._llm.with_structured_output(ExecutionPlan, method="function_calling")
        prompt = _PLAN_PROMPT.format(
            query=query,
            task_type=intent.task_type.value,
            intent=intent.model_dump(mode="json"),
            context=f"补充信息：{context}" if context else "",
            tools=json.dumps(
                [
                    {"name": t.name, "description": t.description, "args": t.args}
                    for t in self._tools
                ],
                ensure_ascii=False,
            ),
            max_steps=get_settings().max_plan_steps,
        )
        plan = cast(ExecutionPlan, await runnable.ainvoke(prompt))
        ids = [s.step_id for s in plan.steps]
        if len(ids) != len(set(ids)) or len(ids) > get_settings().max_plan_steps:
            raise ValueError("计划步骤重复或超过步骤上限")
        return plan
