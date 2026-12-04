"""AI 诊断路由：触发 Multi-Agent 诊断（M8 REST API）。

诊断依赖真实 LLM（DeepSeek）与只读工具；两者均通过 ``dependencies`` 注入，
测试时可 ``app.dependency_overrides`` 替换为假模型与指向隔离库的工具。
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.tools import BaseTool

from ...core.execution import BudgetExceeded
from ...schemas import DiagnoseRequest, SupervisorResult
from ...services.diagnosis_service import DiagnosisService
from ..dependencies import (
    authenticate_project,
    get_diagnosis_session_factory,
    get_llm_dependency,
    get_tools_dependency,
)

router = APIRouter(prefix="/diagnose", tags=["diagnose"])


@router.post("", response_model=SupervisorResult)
async def diagnose(
    body: DiagnoseRequest,
    project_id: uuid.UUID = Depends(authenticate_project),
    llm: BaseChatModel = Depends(get_llm_dependency),
    tools: list[BaseTool] = Depends(get_tools_dependency),
    factory=Depends(get_diagnosis_session_factory),
) -> SupervisorResult:
    """执行一次 Multi-Agent 综合诊断并返回结构化结果。"""
    try:
        return await DiagnosisService(llm, tools, factory).diagnose(body, project_id)
    except BudgetExceeded as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    except TimeoutError as exc:
        raise HTTPException(status_code=504, detail="诊断超过总耗时限制，请缩小查询范围") from exc
