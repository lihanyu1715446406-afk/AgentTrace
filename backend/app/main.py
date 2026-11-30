"""FastAPI 应用入口。

从项目根目录启动：
    uv run python -m uvicorn backend.app.main:app --reload
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .api.routes import (
    diagnose,
    evaluation,
    health,
    ingest,
    knowledge,
    overview,
    projects,
    traces,
)
from .core.config import get_settings
from .core.database import async_session_factory
from .core.exceptions import (
    NotFoundError,
)
from .core.exceptions import (
    ValidationError as BusinessValidationError,
)
from .core.logging import configure_logging
from .evaluation.runner import reconcile_interrupted_tasks

settings = get_settings()
configure_logging(settings.log_level)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """启动时清理上次进程遗留的未完成评测任务。"""
    try:
        await reconcile_interrupted_tasks(async_session_factory)
    except Exception:
        logger.exception("评测任务状态复位失败（不影响 API 启动）")
    yield


app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)


@app.exception_handler(NotFoundError)
async def _handle_not_found(request: Request, exc: NotFoundError) -> JSONResponse:
    return JSONResponse(status_code=404, content={"detail": str(exc)})


@app.exception_handler(BusinessValidationError)
async def _handle_business_validation(
    request: Request, exc: BusinessValidationError
) -> JSONResponse:
    return JSONResponse(status_code=400, content={"detail": str(exc)})


app.include_router(health.router)
app.include_router(projects.router)
app.include_router(ingest.router)
app.include_router(traces.router)
app.include_router(overview.router)
app.include_router(diagnose.router)
app.include_router(knowledge.router)
app.include_router(evaluation.router)
