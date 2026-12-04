"""LLM 接入：DeepSeek（OpenAI 兼容）工厂，以及独立的评审模型工厂。"""

from __future__ import annotations

from collections.abc import Sequence

from langchain_core.callbacks import BaseCallbackHandler
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from .config import get_settings
from .exceptions import LLMError
from .execution import budget_callback
from .http import build_http_clients


def _build_chat_openai(
    *,
    model: str,
    api_key: str,
    base_url: str,
    temperature: float,
    callbacks: Sequence[BaseCallbackHandler] | None = None,
) -> ChatOpenAI:
    if not api_key:
        raise LLMError("未检测到 LLM API Key。请通过环境变量或 .env 注入密钥（禁止硬编码）。")
    http_client, http_async_client = build_http_clients()
    return ChatOpenAI(
        model=model,
        api_key=SecretStr(api_key),
        base_url=base_url,
        temperature=temperature,
        http_client=http_client,
        http_async_client=http_async_client,
        callbacks=[budget_callback, *(callbacks or [])],
        timeout=get_settings().model_timeout_seconds,
        max_retries=get_settings().model_max_retries,
        max_completion_tokens=get_settings().model_max_output_tokens,
    )


def get_llm(
    *,
    model: str | None = None,
    temperature: float = 0,
    callbacks: Sequence[BaseCallbackHandler] | None = None,
) -> ChatOpenAI:
    """构建被测 Agent 使用的 DeepSeek 客户端。

    - 默认 ``deepseek-chat``（支持 function calling）；``deepseek-reasoner`` 不支持工具调用。
    - 评测任务可覆盖 ``model``（用于版本/模型对比），并通过 ``callbacks`` 采集 token。
    - 密钥只从配置（环境变量 / .env）读取，不在此硬编码。
    """
    settings = get_settings()
    return _build_chat_openai(
        model=model or settings.deepseek_model,
        api_key=settings.deepseek_api_key,
        base_url=settings.deepseek_base_url,
        temperature=temperature,
        callbacks=callbacks,
    )


def get_judge_llm(
    *,
    model: str | None = None,
    callbacks: Sequence[BaseCallbackHandler] | None = None,
) -> ChatOpenAI:
    """构建 LLM-as-a-Judge 客户端：独立实例/模型，与被测 Agent 解耦。

    ``EVALUATION_JUDGE_API_KEY`` / ``EVALUATION_JUDGE_BASE_URL`` 为空时回落到
    DeepSeek 配置，方便本地单供应商环境；评审调用仍使用独立模型与独立回调，
    成本/失败不会污染被测 Agent 的 trace。
    """
    settings = get_settings()
    return _build_chat_openai(
        model=model or settings.evaluation_judge_model,
        api_key=settings.evaluation_judge_api_key or settings.deepseek_api_key,
        base_url=settings.evaluation_judge_base_url or settings.deepseek_base_url,
        temperature=0,
        callbacks=callbacks,
    )
