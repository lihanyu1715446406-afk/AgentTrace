"""评测执行取证：LLM 回调 + 工具包装，采集真实 token/耗时/输入输出。

这些证据同时用于：
1. 规则指标（工具选择、参数、执行成功率、耗时、成本）；
2. LLM-as-a-Judge 的上下文；
3. 为每条用例生成可回放的 Trace/Span/TokenUsage。
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.tools import BaseTool

from ..core.config import get_settings


def _now() -> datetime:
    return datetime.now(UTC)


def _truncate(value: Any, limit: int = 4000) -> str:
    text = value if isinstance(value, str) else str(value)
    return text if len(text) <= limit else text[:limit] + f"\n…（截断，共 {len(text)} 字符）"


@dataclass
class LLMCallRecord:
    """一次 LLM 调用的取证记录。"""

    model_name: str
    prompt: str
    output: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    cost: float | None = None
    started_at: datetime = field(default_factory=_now)
    ended_at: datetime = field(default_factory=_now)
    duration_ms: int = 0
    error: str | None = None


@dataclass
class ToolCallRecord:
    """一次工具调用的取证记录。"""

    tool_name: str
    args: dict
    output: str | None = None
    output_raw: Any = None
    ok: bool = True
    error: str | None = None
    started_at: datetime = field(default_factory=_now)
    ended_at: datetime = field(default_factory=_now)
    duration_ms: int = 0


class UsageCollector(BaseCallbackHandler):
    """LangChain 回调：按 run_id 采集 LLM 调用的 token、耗时与输入输出。"""

    def __init__(self, *, default_model: str = "") -> None:
        super().__init__()
        self.default_model = default_model
        self.llm_calls: list[LLMCallRecord] = []
        self.tool_calls: list[ToolCallRecord] = []
        self._llm_starts: dict[Any, tuple[datetime, str, str]] = {}

    def reset(self) -> None:
        self.llm_calls.clear()
        self.tool_calls.clear()
        self._llm_starts.clear()

    # ---- LLM ----
    def on_llm_start(self, serialized, prompts, **kwargs) -> None:
        run_id = kwargs.get("run_id")
        if run_id is None or run_id in self._llm_starts:
            return
        model = self._extract_model_name(serialized) or self.default_model or "llm"
        prompt = "\n".join(str(p) for p in prompts)
        self._llm_starts[run_id] = (_now(), model, prompt)

    def on_chat_model_start(self, serialized, messages, **kwargs) -> None:
        run_id = kwargs.get("run_id")
        if run_id is None or run_id in self._llm_starts:
            return
        model = self._extract_model_name(serialized) or self.default_model or "llm"
        prompt = "\n".join(
            str(getattr(message, "content", message)) for batch in messages for message in batch
        )
        self._llm_starts[run_id] = (_now(), model, prompt)

    def on_llm_end(self, response, **kwargs) -> None:
        entry = self._llm_starts.pop(kwargs.get("run_id"), None)
        if entry is None:
            return
        started, model, prompt = entry
        ended = _now()
        usage = self._extract_token_usage(response)
        prompt_tokens = int(usage.get("prompt_tokens", 0) or 0)
        completion_tokens = int(usage.get("completion_tokens", 0) or 0)
        total_tokens = int(usage.get("total_tokens", prompt_tokens + completion_tokens) or 0)
        self.llm_calls.append(
            LLMCallRecord(
                model_name=str(usage.get("model_name") or model),
                prompt=_truncate(prompt),
                output=_truncate(" | ".join(self._extract_texts(response))),
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                cost=self._estimate_cost(prompt_tokens, completion_tokens),
                started_at=started,
                ended_at=ended,
                duration_ms=int((ended - started).total_seconds() * 1000),
            )
        )

    def on_llm_error(self, error, **kwargs) -> None:
        entry = self._llm_starts.pop(kwargs.get("run_id"), None)
        if entry is None:
            return
        started, model, prompt = entry
        ended = _now()
        self.llm_calls.append(
            LLMCallRecord(
                model_name=model,
                prompt=_truncate(prompt),
                output="",
                started_at=started,
                ended_at=ended,
                duration_ms=int((ended - started).total_seconds() * 1000),
                error=_truncate(str(error)),
            )
        )

    # ---- 工具 ----
    async def run_tool_async(self, inner: BaseTool, kwargs: dict) -> Any:
        started = _now()
        t0 = time.perf_counter()
        try:
            output = await inner.ainvoke(kwargs)
        except Exception as exc:
            ended = _now()
            self.tool_calls.append(
                ToolCallRecord(
                    tool_name=inner.name,
                    args=dict(kwargs),
                    ok=False,
                    error=_truncate(str(exc)),
                    started_at=started,
                    ended_at=ended,
                    duration_ms=int((time.perf_counter() - t0) * 1000),
                )
            )
            raise
        ended = _now()
        self.tool_calls.append(
            ToolCallRecord(
                tool_name=inner.name,
                args=dict(kwargs),
                output=_truncate(output),
                output_raw=output,
                started_at=started,
                ended_at=ended,
                duration_ms=int((time.perf_counter() - t0) * 1000),
            )
        )
        return output

    def run_tool_sync(self, inner: BaseTool, kwargs: dict) -> Any:
        started = _now()
        t0 = time.perf_counter()
        try:
            output = inner.invoke(kwargs)
        except Exception as exc:
            ended = _now()
            self.tool_calls.append(
                ToolCallRecord(
                    tool_name=inner.name,
                    args=dict(kwargs),
                    ok=False,
                    error=_truncate(str(exc)),
                    started_at=started,
                    ended_at=ended,
                    duration_ms=int((time.perf_counter() - t0) * 1000),
                )
            )
            raise
        ended = _now()
        self.tool_calls.append(
            ToolCallRecord(
                tool_name=inner.name,
                args=dict(kwargs),
                output=_truncate(output),
                output_raw=output,
                started_at=started,
                ended_at=ended,
                duration_ms=int((time.perf_counter() - t0) * 1000),
            )
        )
        return output

    # ---- 汇总 ----
    def usage_summary(self) -> dict:
        prompt_tokens = sum(c.prompt_tokens for c in self.llm_calls)
        completion_tokens = sum(c.completion_tokens for c in self.llm_calls)
        total_tokens = sum(c.total_tokens for c in self.llm_calls)
        costs = [c.cost for c in self.llm_calls if c.cost is not None]
        return {
            "model_name": self.llm_calls[-1].model_name if self.llm_calls else self.default_model,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": total_tokens,
            "cost": round(sum(costs), 8) if costs else None,
            "llm_calls": len(self.llm_calls),
            "tool_calls": len(self.tool_calls),
        }

    def _estimate_cost(self, prompt_tokens: int, completion_tokens: int) -> float | None:
        if prompt_tokens == 0 and completion_tokens == 0:
            return None
        settings = get_settings()
        value = (
            prompt_tokens / 1_000_000 * settings.evaluation_input_price_per_mtok
            + completion_tokens / 1_000_000 * settings.evaluation_output_price_per_mtok
        )
        return round(value, 8)

    @staticmethod
    def _extract_model_name(serialized) -> str | None:
        if not isinstance(serialized, dict):
            return None
        kwargs = serialized.get("kwargs") or {}
        return kwargs.get("model") or kwargs.get("model_name")

    @staticmethod
    def _extract_token_usage(response) -> dict:
        llm_output = getattr(response, "llm_output", None) or {}
        if isinstance(llm_output, dict):
            usage = llm_output.get("token_usage") or llm_output.get("usage")
            if isinstance(usage, dict):
                return usage
            model_name = llm_output.get("model_name")
        else:
            model_name = None
        for gen_list in getattr(response, "generations", None) or []:
            for gen in gen_list:
                message = getattr(gen, "message", None)
                usage_metadata = getattr(message, "usage_metadata", None)
                if isinstance(usage_metadata, dict):
                    return {
                        "prompt_tokens": usage_metadata.get("input_tokens", 0),
                        "completion_tokens": usage_metadata.get("output_tokens", 0),
                        "total_tokens": usage_metadata.get("total_tokens", 0),
                        "model_name": model_name
                        or getattr(message, "response_metadata", {}).get("model_name"),
                    }
                info = getattr(gen, "generation_info", None) or {}
                usage = info.get("token_usage") if isinstance(info, dict) else None
                if isinstance(usage, dict):
                    return usage
        return {}

    @staticmethod
    def _extract_texts(response) -> list[str]:
        texts: list[str] = []
        for gen_list in getattr(response, "generations", None) or []:
            for gen in gen_list:
                text = getattr(gen, "text", None)
                if text:
                    texts.append(str(text))
                else:
                    message = getattr(gen, "message", None)
                    content = getattr(message, "content", None)
                    if content:
                        texts.append(str(content))
        return texts


class InstrumentedTool(BaseTool):
    """包装现有只读工具，记录每次调用的参数、输出、耗时与异常。

    对 Agent 而言 name/description/args_schema 与原工具一致，工具选择行为不变；
    对评测器而言每次调用都是可审计的真实证据。
    """

    inner: BaseTool
    collector: UsageCollector

    def _run(self, *args: Any, **kwargs: Any) -> Any:
        return self.collector.run_tool_sync(self.inner, kwargs)

    async def _arun(self, **kwargs: Any) -> Any:
        return await self.collector.run_tool_async(self.inner, kwargs)


def instrument_tool(tool: BaseTool, collector: UsageCollector) -> BaseTool:
    """构建带取证的工具包装。"""
    return InstrumentedTool(
        name=tool.name,
        description=tool.description,
        args_schema=tool.args_schema,
        inner=tool,
        collector=collector,
    )
