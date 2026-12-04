"""请求级执行预算。嵌套 Agent 共享计数，独立请求互相隔离。"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler

from .config import get_settings


class BudgetExceeded(RuntimeError):
    """诊断预算已耗尽，必须停止执行，不能转成可重试的工具错误。"""


@dataclass
class ExecutionBudget:
    max_calls: int
    max_tokens: int
    output_tokens: int
    calls: int = 0
    tokens: int = 0
    reserved: int = 0
    reservations: dict[str, int] = field(default_factory=dict)

    def start(self, run_id: str, messages: Any) -> None:
        if run_id in self.reservations:
            return
        # UTF-8 字节数作为保守估算，另预留输出和消息/工具协议开销。
        reserve = len(str(messages).encode("utf-8")) + self.output_tokens + 2048
        if self.calls >= self.max_calls or self.tokens + self.reserved + reserve > self.max_tokens:
            raise BudgetExceeded("诊断模型调用或 Token 预算已耗尽")
        self.calls += 1
        self.reserved += reserve
        self.reservations[run_id] = reserve

    def finish(self, run_id: str, response: Any = None) -> None:
        if run_id not in self.reservations:
            return
        reserve = self.reservations.pop(run_id, 0)
        self.reserved -= reserve
        usage = (getattr(response, "llm_output", None) or {}).get("token_usage") or {}
        total = int(usage.get("total_tokens", 0) or 0)
        if not total:
            for group in getattr(response, "generations", []) or []:
                for generation in group:
                    metadata = getattr(getattr(generation, "message", None), "usage_metadata", None)
                    total += int((metadata or {}).get("total_tokens", 0) or 0)
        # 缺少 usage 时保留估算，不能把失败或不报告 Token 的调用当成免费。
        self.tokens += total or reserve


current_budget: ContextVar[ExecutionBudget | None] = ContextVar("diagnosis_budget", default=None)


class BudgetCallback(BaseCallbackHandler):
    raise_error = True
    run_inline = True

    def on_chat_model_start(self, serialized, messages, *, run_id, **kwargs):
        if budget := current_budget.get():
            budget.start(str(run_id), messages)

    def on_llm_end(self, response, *, run_id, **kwargs):
        if budget := current_budget.get():
            budget.finish(str(run_id), response)

    def on_llm_error(self, error, *, run_id, **kwargs):
        if budget := current_budget.get():
            budget.finish(str(run_id))


budget_callback = BudgetCallback()


@asynccontextmanager
async def execution_scope():
    existing = current_budget.get()
    if existing is not None:
        yield existing
        return
    settings = get_settings()
    budget = ExecutionBudget(
        settings.max_model_calls, settings.max_diagnosis_tokens, settings.model_max_output_tokens
    )
    token = current_budget.set(budget)
    try:
        async with asyncio.timeout(settings.max_execution_seconds):
            yield budget
    finally:
        current_budget.reset(token)
