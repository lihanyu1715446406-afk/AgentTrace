"""基于 LangGraph 的单 Agent（ReAct + Tool Calling）。"""

from __future__ import annotations

import asyncio
from typing import Any, cast

from langchain.agents import create_agent
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.tools import BaseTool

from ..core.config import get_settings
from ..core.execution import execution_scope
from ..schemas import AgentResult, ToolCallRecord

_SYSTEM_PROMPT = """你是 AgentTrace 的 AI Agent 诊断助手。你的任务是依据真实工具数据回答问题。

工具使用规则：
- 分析失败、错误、异常、超时：优先调用 span_query(trace_id=...) 查看该 trace 的全部
  span，重点检查 status 与 error 字段；需要 trace 基本信息时再调用 trace_query。
- 查询 trace 详情或项目 trace 列表：trace_query。
- 统计 token 用量与成本：cost_analysis。
- 检索运维手册/最佳实践：knowledge_search。
- 检索历史诊断经历：memory_search。
- 当问题要求判断根因或处理建议，而 span 只显示表面错误（如「上游超时」）时，
  可调用 knowledge_search 或 memory_search 补充依据；证据不足时用「可能 / 需要进一步
  确认」表述，不要武断否定某个方向。

调用纪律：
- 只调用解决问题所必需的工具；同一信息已经拿到就不要重复查询，也不要为了“更全面”
  叠加无关工具。
- 用户没有提供 trace_id 时，先说明需要 trace_id，或先列出最近 trace，不要编造 ID。
- 回答必须基于工具返回的数据；没有数据就明确说未找到，不要猜测。

身份：如果被问“你是谁”，回答“我是 AgentTrace 的 AI Agent 诊断助手”。"""


class DiagnoseAgent:
    """M1 的单 Agent：接收自然语言提问，自主选择只读工具取真实数据并作答。"""

    def __init__(
        self,
        llm: BaseChatModel,
        tools: list[BaseTool],
        *,
        system_prompt: str | None = None,
    ) -> None:
        self._llm = llm
        self._tools = tools
        self._agent = create_agent(
            self._llm,
            self._tools,
            system_prompt=system_prompt or _SYSTEM_PROMPT,
        )

    def run(self, query: str) -> AgentResult:
        """同步执行一次诊断。"""
        return asyncio.run(self.arun(query))

    async def arun(self, query: str) -> AgentResult:
        """异步执行一次诊断。"""
        async with execution_scope():
            state = await self._agent.ainvoke(
                cast(Any, {"messages": [("user", query)]}),
                config={"recursion_limit": get_settings().max_model_calls * 2 + 2},
            )
        return self._build_result(query, state["messages"])

    @staticmethod
    def _build_result(query: str, messages: list[BaseMessage]) -> AgentResult:
        # 1) 收集 ToolMessage 的输出，按 tool_call_id 建立索引。
        tool_outputs: dict[str, str] = {}
        for message in messages:
            if isinstance(message, ToolMessage):
                tool_outputs[message.tool_call_id] = str(message.content)

        # 2) 遍历 AIMessage 中的 tool_calls，生成工具调用记录。
        tool_calls: list[ToolCallRecord] = []
        for message in messages:
            if isinstance(message, AIMessage) and message.tool_calls:
                for call in message.tool_calls:
                    tool_calls.append(
                        ToolCallRecord(
                            tool_name=call["name"],
                            args=call["args"],
                            output=tool_outputs.get(call["id"] or "", ""),
                        )
                    )

        # 3) 取最后一条带正文的 AIMessage 作为最终回答。
        answer = ""
        for message in reversed(messages):
            if isinstance(message, AIMessage) and message.content:
                answer = str(message.content)
                break

        return AgentResult(query=query, answer=answer, tool_calls=tool_calls)
