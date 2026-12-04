"""消融对照：默认只列运行计划；--execute 实际调用模型，输出逐条证据与统计。"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.app.core.config import get_settings  # noqa: E402
from backend.app.core.database import async_session_factory  # noqa: E402
from backend.app.core.llm import get_judge_llm  # noqa: E402
from backend.app.evaluation.ablation import (  # noqa: E402
    VARIANTS,
    implementation_fingerprint,
    paired_comparisons,
    schedule,
    source_fingerprint,
    summarize,
)
from backend.app.evaluation.agent_factory import build_task_runtime, run_agent  # noqa: E402
from backend.app.evaluation.ci_filters import select_cases  # noqa: E402
from backend.app.evaluation.comparability import SCORING_VERSION, dataset_fingerprint  # noqa: E402
from backend.app.evaluation.instrumentation import UsageCollector  # noqa: E402
from backend.app.evaluation.judge import judge_case  # noqa: E402
from backend.app.evaluation.metrics import compute_case_metrics  # noqa: E402
from backend.app.repositories import ProjectRepository  # noqa: E402
from backend.app.schemas.evaluation_center import KNOWN_TOOL_NAMES, ExecutionEvidence  # noqa: E402


async def main(args) -> int:
    cases, _ = select_cases(tags=args.tags, limit=args.limit)
    if not cases:
        raise ValueError("没有符合条件的测试用例")
    jobs = schedule([case["case_id"] for case in cases], args.repeats, args.seed)
    print(f"cases={len(cases)} variants={len(VARIANTS)} runs={len(jobs)}")
    if not args.execute:
        print("运行计划已生成；添加 --execute 执行真实模型评测。")
        return 0
    settings = get_settings()
    factory = async_session_factory
    async with factory() as session:
        project_id = await ProjectRepository(session).resolve(args.project)
    if project_id is None:
        raise ValueError("项目不存在，请先准备演示数据")
    start_hash = await source_fingerprint(factory, project_id)
    judge_collector = UsageCollector()
    judge_llm = None if args.no_judge else get_judge_llm(callbacks=[judge_collector])
    manifest = {
        "started_at": datetime.now(UTC).isoformat(),
        "seed": args.seed,
        "repeats": args.repeats,
        "dataset_fingerprint": dataset_fingerprint(cases),
        "source_fingerprint": start_hash,
        "model": settings.deepseek_model,
        "judge_model": settings.evaluation_judge_model if judge_llm else None,
        "scoring_version": SCORING_VERSION,
        "implementation_fingerprint": implementation_fingerprint(),
        "retrieval_model": settings.siliconflow_embedding_model,
        "budget": {
            key: getattr(settings, key)
            for key in (
                "max_model_calls",
                "max_diagnosis_tokens",
                "model_max_output_tokens",
                "model_max_retries",
                "max_execution_seconds",
                "rag_min_vector_score",
                "rag_min_lexical_score",
            )
        },
        "variants": VARIANTS,
    }
    output = Path(args.output_dir)
    output.mkdir(parents=True, exist_ok=True)
    rows = []
    by_id = {case["case_id"]: case for case in cases}
    with (output / "cases.jsonl").open("w", encoding="utf-8") as evidence_file:
        for repeat, case_id, variant in jobs:
            kind, config = VARIANTS[variant]
            task = SimpleNamespace(
                project_id=project_id,
                agent_kind=kind,
                agent_config=config,
                agent_model=settings.deepseek_model,
                tool_names=list(KNOWN_TOOL_NAMES),
            )
            collector = UsageCollector(default_model=settings.deepseek_model)
            runtime = build_task_runtime(
                cast(Any, task), session_factory=factory, collector=collector
            )
            case = by_id[case_id]
            t0 = time.perf_counter()
            try:
                async with asyncio.timeout(args.case_timeout):
                    evidence = await run_agent(runtime, agent_kind=kind, query=case["query"])
            except Exception as exc:
                evidence = ExecutionEvidence(
                    error=str(exc) or type(exc).__name__,
                    timed_out=isinstance(exc, TimeoutError),
                    duration_ms=int((time.perf_counter() - t0) * 1000),
                )
            finally:
                await runtime.close()
            judge_collector.reset()
            verdict, judge_error = (
                (None, "未启用独立评审")
                if judge_llm is None
                else (await judge_case(judge_llm, case=case, evidence=evidence))
            )
            # 固定工作流没有意图分类/计划能力，按 ReAct 的 N/A 口径展示。
            metrics, passed, reasons = compute_case_metrics(
                case=case,
                evidence=evidence,
                judge=verdict,
                judge_error=judge_error,
                judge_min_confidence=0.5,
                agent_kind="react" if variant == "workflow" else kind,
            )
            row = {
                "repeat": repeat,
                "case_id": case_id,
                "variant": variant,
                "duration_ms": evidence.duration_ms or 0,
                "error": evidence.error,
                "passed": passed,
                "failure_reasons": reasons,
                "usage": collector.usage_summary(),
                "judge_usage": judge_collector.usage_summary(),
                "metrics": {k: v.model_dump(mode="json") for k, v in metrics.items()},
                "evidence": evidence.model_dump(mode="json"),
                "warnings": runtime.warnings,
            }
            rows.append(row)
            evidence_file.write(json.dumps(row, ensure_ascii=False) + "\n")
            evidence_file.flush()
            print(f"{len(rows)}/{len(jobs)} {variant} {case_id}")
    end_hash = await source_fingerprint(factory, project_id)
    stable = start_hash == end_hash
    report = {
        "manifest": manifest,
        "source_unchanged": stable,
        "source_fingerprint_after": end_hash,
        "summary": summarize(rows),
        "paired_comparisons": paired_comparisons(rows),
        "note": "逐指标比较须使用相同 applicable 用例；N/A 不代表通过。"
        "source_unchanged=false 时不能将差异归因于架构。",
    }
    (output / "summary.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return 0 if stable else 2


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", default="demo-project")
    parser.add_argument("--tags", default="smoke")
    parser.add_argument("--limit", type=int, default=4)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--case-timeout", type=int, default=300)
    parser.add_argument("--no-judge", action="store_true")
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--output-dir", default="artifacts/ablation")
    raise SystemExit(asyncio.run(main(parser.parse_args())))
