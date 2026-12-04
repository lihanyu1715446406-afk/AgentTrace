"""只读工具的请求级缓存与项目范围约束。缓存只存活于一次诊断。"""

from __future__ import annotations

import asyncio
import json
import uuid

from langchain_core.tools import BaseTool, StructuredTool
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ..repositories import ProjectRepository, SpanRepository, TraceRepository


def prepare_tools(
    tools: list[BaseTool],
    *,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    project_id: uuid.UUID | None = None,
) -> list[BaseTool]:
    """并行角色共享相同参数的取数结果；失败不缓存，重新诊断可再次取数。"""
    cache: dict[str, str] = {}
    locks: dict[str, asyncio.Lock] = {}

    def wrap(inner: BaseTool) -> BaseTool:
        async def invoke(**kwargs):
            args = dict(kwargs)
            if project_id is not None and session_factory is None:
                raise ValueError("项目范围校验需要数据库会话工厂")
            if project_id is not None and session_factory is not None:
                async with session_factory() as session:
                    supplied = args.get("project_id")
                    if supplied:
                        resolved = await ProjectRepository(session).resolve(supplied)
                        if resolved != project_id:
                            raise ValueError("工具参数超出当前项目范围")
                    if "project_id" in inner.args:
                        args["project_id"] = str(project_id)
                        # 成本工具优先 project_id；指定 trace 时不能误变成项目聚合。
                        if args.get("trace_id") and inner.name != "memory_search":
                            args["project_id"] = None
                    trace_id = args.get("trace_id")
                    if args.get("span_id"):
                        span = await SpanRepository(session).get_by_span_id(args["span_id"])
                        if span is None:
                            raise ValueError("执行记录不存在")
                        trace_id = span.trace_id
                    if trace_id:
                        trace = await TraceRepository(session).get_by_trace_id(trace_id)
                        if trace is None or trace.project_id != project_id:
                            raise ValueError("执行记录不存在于当前项目")
            if isinstance(inner.args_schema, type):
                args = inner.args_schema.model_validate(args).model_dump()
            key = inner.name + json.dumps(args, sort_keys=True, ensure_ascii=False)
            async with locks.setdefault(key, asyncio.Lock()):
                if key not in cache:
                    result = str(await inner.ainvoke(args))
                    try:
                        payload = json.loads(result)
                    except ValueError:
                        return result
                    if isinstance(payload, dict) and "error" in payload:
                        return result
                    cache[key] = result
                return cache[key]

        return StructuredTool.from_function(
            name=inner.name,
            description=inner.description,
            args_schema=inner.args_schema,
            coroutine=invoke,
        )

    return [wrap(tool) for tool in tools]
