"""API 依赖注入：SDK 鉴权、诊断接口的 LLM / 工具注入等。"""

from __future__ import annotations

import uuid

from fastapi import Depends, Header, HTTPException
from langchain_core.language_models.chat_models import BaseChatModel
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import get_settings
from ..core.database import async_session_factory, get_db
from ..core.embedding import get_embedding
from ..core.exceptions import AuthenticationError
from ..core.llm import get_llm
from ..evaluation.runner import EvaluationRunner
from ..memory.manager import MemoryManager
from ..rag.retriever import KnowledgeRetriever
from ..rag.vector_store import QdrantVectorStore
from ..services.ingest_service import IngestService
from ..tools.base import ToolRegistry
from ..tools.knowledge_tools import build_knowledge_search_tool
from ..tools.memory_tools import build_memory_search_tool


async def authenticate_project(
    project_id: uuid.UUID,
    x_api_key: str = Header(alias="X-API-Key"),
    db: AsyncSession = Depends(get_db),
) -> uuid.UUID:
    """校验 ``X-API-Key`` 与项目匹配，通过则返回 project_id，否则 401。"""
    try:
        await IngestService(db).authenticate(project_id=project_id, api_key=x_api_key)
    except AuthenticationError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    return project_id


def get_llm_dependency() -> BaseChatModel:
    """诊断接口的 LLM 依赖（测试用 ``dependency_overrides`` 替换为假模型）。"""
    return get_llm()


def get_diagnosis_session_factory():
    return async_session_factory


async def get_tools_dependency(factory=Depends(get_diagnosis_session_factory)):
    """诊断接口的工具依赖（测试可替换为指向隔离库的工具集合）。"""
    store = QdrantVectorStore.from_settings() if get_settings().siliconflow_api_key else None
    try:
        retriever = KnowledgeRetriever(
            get_embedding() if store else None, store, session_factory=factory
        )
        yield ToolRegistry(
            factory,
            knowledge_tool=build_knowledge_search_tool(retriever),
            memory_tool=build_memory_search_tool(MemoryManager(factory)),
        ).build_all()
    finally:
        if store:
            await store.close()


_evaluation_runner = EvaluationRunner()


def get_evaluation_runner() -> EvaluationRunner:
    """评测后台执行器单例；测试可覆盖为指向隔离库/假 Agent 的 runner。"""
    return _evaluation_runner
