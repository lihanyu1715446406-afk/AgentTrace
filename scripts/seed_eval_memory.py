"""为 Evaluation Center 的 Memory 维度写入真实记忆记录。

用法（项目根目录，需 Qdrant + SILICONFLOW_API_KEY）：
    uv run python scripts/seed_eval_memory.py
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.app.core.database import async_session_factory  # noqa: E402
from backend.app.memory.manager import MemoryManager  # noqa: E402
from backend.app.repositories import ProjectRepository  # noqa: E402
from backend.app.schemas.memory import MemoryType  # noqa: E402

_MEMORIES = [
    (
        "支付回调诊断：trace tr-demo-002 因上游超时失败，根因是下游服务响应缓慢；"
        "建议检查下游监控、超时阈值与重试/熔断策略。"
    ),
    ("登录链路诊断：trace tr-demo-001 执行成功，token 用量 200，预估成本约 0.0001 USD。"),
]


async def _run() -> None:
    async with async_session_factory() as session:
        project_id = await ProjectRepository(session).resolve("demo-project")
    if project_id is None:
        raise SystemExit("未找到 demo-project，请先运行 scripts/seed_demo_data.py")

    # 评测使用关键词召回（确定性、不依赖 embedding 服务）；生产 MemoryManager
    # 仍支持语义检索与去重。
    manager = MemoryManager(async_session_factory)
    for content in _MEMORIES:
        result = await manager.record(
            project_id,
            MemoryType.EPISODIC,
            content,
            metadata={"source": "eval_seed"},
        )
        state = "新建" if result.created else "去重命中"
        print(f"{state}：{result.memory_id} · {content[:32]}…")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    asyncio.run(_run())


if __name__ == "__main__":
    main()
