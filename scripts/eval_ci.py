"""CI / 本地评测门禁：跑标准评测集，输出 JSON + Markdown，并按分数/通过率退出。

示例（项目根目录，需先启动 PostgreSQL、Qdrant 并写入演示数据）：
    uv run python scripts/seed_demo_data.py
    uv run python scripts/ingest_knowledge.py
    uv run python scripts/seed_eval_memory.py
    uv run python scripts/eval_ci.py --agent planning --tags smoke --min-pass-rate 0.6

只重跑上一份报告里失败的用例：
    uv run python scripts/eval_ci.py --rerun-failed artifacts/evaluation/eval-report.json

退出码：0 = 达标；1 = 分数/通过率未达标；2 = 任务执行失败或报告缺失。
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.app.core.database import async_session_factory  # noqa: E402
from backend.app.evaluation.ci_filters import select_cases  # noqa: E402
from backend.app.evaluation.runner import EvaluationRunner  # noqa: E402
from backend.app.repositories import ProjectRepository  # noqa: E402
from backend.app.schemas.evaluation_center import (  # noqa: E402
    DEFAULT_DIMENSION_WEIGHTS,
    KNOWN_TOOL_NAMES,
    EvaluationCaseCreate,
    EvaluationCaseResultRead,
    EvaluationDatasetCreate,
    EvaluationTaskCreate,
)
from backend.app.services.evaluation_dataset_service import (  # noqa: E402
    EvaluationDatasetService,
)
from backend.app.services.evaluation_task_service import EvaluationTaskService  # noqa: E402


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="AgentTrace 评测 CI 门禁")
    parser.add_argument("--project", default="demo-project", help="项目名或 UUID")
    parser.add_argument(
        "--agent",
        default="planning",
        choices=("planning", "react", "multi_agent"),
        help="被测 Agent 类型",
    )
    parser.add_argument("--agent-version", default="ci", help="被测 Agent 版本标签")
    parser.add_argument("--agent-model", default=None, help="被测模型（默认取环境配置）")
    parser.add_argument("--judge-model", default=None, help="评审模型（默认取环境配置）")
    parser.add_argument("--tags", default="", help="逗号分隔的标签过滤，例如 smoke,rag")
    parser.add_argument("--limit", type=int, default=0, help="最多跑多少条（0 = 不限制）")
    parser.add_argument("--threshold", type=float, default=60.0, help="综合分及格线")
    parser.add_argument(
        "--min-pass-rate",
        type=float,
        default=0.0,
        help="最低通过率（0~1），默认不额外卡通过率",
    )
    parser.add_argument("--no-judge", action="store_true", help="关闭 LLM-as-a-Judge")
    parser.add_argument(
        "--rerun-failed",
        default="",
        help="读取上一份 eval-report.json，只重跑未通过的用例",
    )
    parser.add_argument("--case-timeout", type=int, default=120, help="单用例超时秒数")
    parser.add_argument("--max-retries", type=int, default=0, help="单用例最大重试次数")
    parser.add_argument(
        "--output-dir",
        default="artifacts/evaluation",
        help="JSON / Markdown 报告输出目录",
    )
    return parser.parse_args()


async def _resolve_project(name_or_id: str):
    async with async_session_factory() as session:
        return await ProjectRepository(session).resolve(name_or_id)


async def _prepare_dataset(args: argparse.Namespace, cases: list[dict[str, Any]], note: str) -> str:
    """全量用标准集；筛选/回放时建一个临时数据集，保证 runner 只跑选中的用例。"""
    async with async_session_factory() as session:
        service = EvaluationDatasetService(session)
        if note == "full":
            dataset = await service.seed_standard()
            return dataset.dataset_id
        stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
        dataset = await service.create(
            EvaluationDatasetCreate(
                name=f"ci-{note}-{stamp}"[:255],
                description=f"CI 临时数据集：{note}",
            )
        )
        for raw in cases:
            await service.add_case(dataset.dataset_id, EvaluationCaseCreate(**raw))
        return dataset.dataset_id


async def _run(args: argparse.Namespace) -> int:
    project_id = await _resolve_project(args.project)
    if project_id is None:
        print(f"未找到项目：{args.project}（请先运行 scripts/seed_demo_data.py）")
        return 2

    cases, note = select_cases(
        rerun_failed=args.rerun_failed,
        tags=args.tags,
        limit=args.limit,
    )
    if not cases:
        print("筛选后没有可用用例，请检查 --tags / --rerun-failed。")
        return 2
    dataset_id = await _prepare_dataset(args, cases, note)

    body = EvaluationTaskCreate(
        name=f"ci-{args.agent}-{note}"[:255],
        project_id=project_id,
        dataset_id=dataset_id,
        agent_kind=args.agent,
        agent_version=args.agent_version,
        agent_model=args.agent_model,
        tool_names=list(KNOWN_TOOL_NAMES),
        dimension_weights=dict(DEFAULT_DIMENSION_WEIGHTS),
        pass_threshold=args.threshold,
        enable_llm_judge=not args.no_judge,
        judge_model=args.judge_model,
        judge_min_confidence=0.5,
        case_timeout_seconds=args.case_timeout,
        max_retries=args.max_retries,
    )

    runner = EvaluationRunner()
    async with async_session_factory() as session:
        task = await EvaluationTaskService(session, runner).create(body)

    print(
        f"开始评测：task={task.task_id} agent={args.agent} dataset={dataset_id} "
        f"cases={len(cases)} filter={note}"
    )
    await runner.run_task(task.task_id)

    async with async_session_factory() as session:
        service = EvaluationTaskService(session, runner)
        stored = await service.get(task.task_id)
        results = [
            EvaluationCaseResultRead.model_validate(item)
            for item in await service.results(task.task_id)
        ]
        try:
            markdown, _, _ = await service.export_report(task.task_id)
        except Exception as exc:  # 报告不可用时仍输出诊断信息
            print(f"任务未生成报告：{exc}")
            return 2

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "eval-report.json"
    md_path = output_dir / "eval-report.md"
    payload = {
        "task": stored.model_dump(mode="json"),
        "report": stored.report,
        "cases": [item.model_dump(mode="json") for item in results],
    }
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(markdown, encoding="utf-8")

    report = stored.report or {}
    overall = stored.overall_score
    pass_rate = stored.pass_rate
    failed_cases = [
        item for item in results if item.passed is not True or item.status != "completed"
    ]

    print("-" * 72)
    print(f"综合分：{overall}（阈值 {args.threshold}）")
    print(f"通过率：{pass_rate}（最低要求 {args.min_pass_rate}）")
    print(f"用例均分：{report.get('average_case_score')} ± {report.get('score_std')}")
    for scenario, summary in (report.get("scenario_breakdown") or {}).items():
        print(
            f"  [{scenario}] {summary.get('passed')}/{summary.get('total')} "
            f"pass_rate={summary.get('pass_rate')} avg={summary.get('average_score')}"
        )
    if failed_cases:
        print(f"未通过用例 {len(failed_cases)} 条：")
        for item in failed_cases:
            reasons = "；".join(item.failure_reasons[:3]) or item.error_message or "-"
            print(f"  - {item.case_id} score={item.overall_score} status={item.status} {reasons}")
    else:
        print("未通过用例：无")
    print(f"报告：{json_path} / {md_path}")

    problems: list[str] = []
    if overall is None or overall < args.threshold:
        problems.append(f"综合分 {overall} < {args.threshold}")
    if args.min_pass_rate > 0 and (pass_rate or 0) < args.min_pass_rate:
        problems.append(f"通过率 {pass_rate} < {args.min_pass_rate}")
    if problems:
        print("门禁失败：" + "；".join(problems))
        return 1
    print("门禁通过。")
    return 0


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = _parse_args()
    raise SystemExit(asyncio.run(_run(args)))


if __name__ == "__main__":
    main()
