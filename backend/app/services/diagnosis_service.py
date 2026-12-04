"""统一诊断流程：项目约束、检索增强、预算、证据反思与有限重分析。"""

from __future__ import annotations

import json
import uuid

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.tools import BaseTool
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ..agents.multi_agent.orchestrator import MultiAgentOrchestrator
from ..core.config import get_settings
from ..core.execution import BudgetExceeded, execution_scope
from ..memory.manager import MemoryManager
from ..reflection.reflective_agent import ReflectiveDiagnoser
from ..reflection.reflector import Reflector
from ..schemas.diagnostics import DiagnoseRequest
from ..schemas.memory import MemoryType
from ..schemas.multi_agent import SupervisorResult
from ..schemas.reflection import EvidenceStatus
from ..tools.runtime import prepare_tools


class DiagnosisService:
    def __init__(
        self,
        llm: BaseChatModel,
        tools: list[BaseTool],
        session_factory: async_sessionmaker[AsyncSession],
        *,
        reflector: Reflector | None = None,
    ) -> None:
        self._llm = llm
        self._tools = tools
        self._factory = session_factory
        self._reflector = reflector or Reflector(llm=llm)

    async def diagnose(self, request: DiagnoseRequest, project_id: uuid.UUID) -> SupervisorResult:
        warnings: list[str] = []
        context: dict = {"project_id": str(project_id)}
        async with execution_scope() as budget:
            reflection = None
            result = None
            rounds = min(request.max_reanalyses, get_settings().max_reflection_rounds)
            for iteration in range(rounds + 1):
                # 每轮重新取数，当前轮内的并行角色共享缓存。
                tools = prepare_tools(
                    self._tools, session_factory=self._factory, project_id=project_id
                )
                if request.use_retrieval:
                    for name, args in (
                        ("knowledge_search", {"query": request.query, "top_k": 4}),
                        ("memory_search", {"project_id": str(project_id), "query": request.query}),
                    ):
                        tool = next((t for t in tools if t.name == name), None)
                        if tool is None:
                            warnings.append(f"{name} 未配置，本轮未使用该类参考资料")
                            continue
                        try:
                            context[name] = json.loads(str(await tool.ainvoke(args)))
                            if not context[name].get("hits"):
                                warnings.append(f"{name} 未召回相关资料，不能据此推断历史根因")
                        except BudgetExceeded:
                            raise
                        except Exception:
                            context.pop(name, None)
                            warnings.append(f"{name} 暂不可用，本轮仅使用可获得的证据")
                try:
                    next_result = await MultiAgentOrchestrator(self._llm, tools).arun(
                        request.query, context=dict(context)
                    )
                except BudgetExceeded:
                    if result is None:
                        raise
                    warnings.append("重分析预算已耗尽，保留上一轮报告，请人工核实未解决的结论")
                    break
                result = next_result
                if not request.reflect or not result.analysis_results:
                    break
                try:
                    reflection = await self._reflector.reflect(result, iteration=iteration)
                except BudgetExceeded:
                    reflection = None
                    warnings.append("证据复核预算已耗尽，报告尚未完成复核")
                    break
                except Exception:
                    warnings.append("证据复核未完成，请结合原始证据核实报告")
                    reflection = None
                    break
                if not reflection.needs_reanalysis or iteration == rounds:
                    break
                context["reflection_feedback"] = ReflectiveDiagnoser._build_feedback(reflection)
            assert result is not None
            verified = False
            if reflection is not None:
                verified = (
                    bool(reflection.claims)
                    and all(c.status == EvidenceStatus.SUPPORTED for c in reflection.claims)
                    and not reflection.consistency_issues
                    and not any(a.error for a in result.analysis_results)
                    and not any(
                        a.data.get("prompt_evidence_truncated") or a.data.get("truncated")
                        for a in result.analysis_results
                    )
                )
                result.reflection = {**reflection.model_dump(mode="json"), "verified": verified}
                if not verified:
                    warnings.append("报告仍有未获证据支持的内容，相关结论需要人工核实")
            if request.save_verified_memory:
                if verified:
                    content = "\n".join(
                        f"[{a.role}] {a.summary}\n"
                        + "\n".join(a.findings)
                        + "\n证据："
                        + ", ".join(a.evidence_ids)
                        for a in result.analysis_results
                    )
                    try:
                        saved = await MemoryManager(self._factory).record(
                            project_id,
                            MemoryType.EPISODIC,
                            content,
                            metadata={
                                "verification": "model_evidence_review",
                                "evidence_ids": sorted(
                                    {e for a in result.analysis_results for e in a.evidence_ids}
                                ),
                            },
                        )
                        assert result.reflection is not None
                        result.reflection["saved_memory_id"] = saved.memory_id
                    except Exception:
                        warnings.append("诊断已完成，但历史记忆保存失败，请稍后重试")
                else:
                    warnings.append("报告未通过完整证据复核，本次未保存为历史记忆")
            result.warnings = list(dict.fromkeys(warnings))
            result.usage = {"model_calls": budget.calls, "tokens": budget.tokens}
            return result
