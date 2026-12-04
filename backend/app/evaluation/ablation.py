"""可重复消融评测：固定输入与模型，逐条件交错运行，保留原始证据。"""

from __future__ import annotations

import hashlib
import json
import math
import random
from pathlib import Path
from statistics import mean, stdev

from sqlalchemy import text

VARIANTS = {
    "workflow": ("multi_agent", {"fixed_workflow": True}),
    "react": ("react", {}),
    "planning": ("planning", {}),
    "multi": ("multi_agent", {}),
    "multi_rag_memory": ("multi_agent", {"pipeline": True, "reflect": False}),
    "multi_reflection": ("multi_agent", {"pipeline": True, "reflect": True}),
}


def implementation_fingerprint() -> str:
    root = Path(__file__).resolve().parents[1]
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*.py")):
        digest.update(path.relative_to(root).as_posix().encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def paired_comparisons(rows: list[dict], reference: str = "workflow") -> dict:
    """只对同一 repeat/case 且双方适用的指标计算差值；不把缺失当成零。"""
    base = {(r["repeat"], r["case_id"]): r for r in rows if r["variant"] == reference}
    output = {}
    for variant in VARIANTS:
        if variant == reference:
            continue
        differences: dict[str, list[float]] = {}
        for row in rows:
            other = base.get((row["repeat"], row["case_id"]))
            if row["variant"] != variant or other is None:
                continue
            for key, metric in row.get("metrics", {}).items():
                score = metric.get("score")
                before = other.get("metrics", {}).get(key, {}).get("score")
                if score is not None and before is not None:
                    differences.setdefault(key, []).append(score - before)
        output[variant] = {
            key: {"mean_delta": mean(values), "paired_runs": len(values)}
            for key, values in differences.items()
        }
    return {"reference": reference, "variants": output}


def schedule(case_ids: list[str], repeats: int, seed: int) -> list[tuple[int, str, str]]:
    if repeats < 1:
        raise ValueError("repeats 必须大于 0")
    rng = random.Random(seed)
    jobs: list[tuple[int, str, str]] = []
    for repeat in range(repeats):
        cases = list(case_ids)
        rng.shuffle(cases)
        for case_id in cases:
            variants = list(VARIANTS)
            rng.shuffle(variants)
            jobs.extend((repeat, case_id, variant) for variant in variants)
    return jobs


def summarize(rows: list[dict]) -> dict:
    """总分受 N/A 权重变化影响，输出逐指标覆盖数，不据总分宣布胜者。"""
    output = {}
    for variant in VARIANTS:
        items = [row for row in rows if row["variant"] == variant]
        if not items:
            continue
        durations = sorted(float(row["duration_ms"]) for row in items)
        metrics = {}
        for key in sorted({key for row in items for key in row.get("metrics", {})}):
            scores = [
                row["metrics"][key]["score"]
                for row in items
                if row.get("metrics", {}).get(key, {}).get("score") is not None
            ]
            metrics[key] = {
                "mean": mean(scores) if scores else None,
                "stddev": stdev(scores) if len(scores) > 1 else None,
                "applicable": len(scores),
                "total": len(items),
            }
        costs = [row["usage"].get("cost") for row in items]
        output[variant] = {
            "runs": len(items),
            "error_rate": sum(bool(r.get("error")) for r in items) / len(items),
            "mean_latency_ms": mean(durations),
            "p95_latency_ms": durations[math.ceil(len(durations) * 0.95) - 1],
            "mean_tokens": mean(int(r["usage"].get("total_tokens") or 0) for r in items),
            "mean_model_calls": mean(int(r["usage"].get("llm_calls") or 0) for r in items),
            "mean_cost": mean(costs) if all(c is not None for c in costs) else None,
            "metrics": metrics,
        }
    return output


async def source_fingerprint(factory, project_id) -> str:
    """同一只读快照覆盖 Trace/Span/Token、知识、项目记忆；仅导出哈希。"""
    digest = hashlib.sha256()
    statements = [
        "SELECT to_jsonb(t)::text FROM traces t WHERE project_id=:pid "
        "AND coalesce(t.metadata->>'source', '') <> 'evaluation' ORDER BY trace_id",
        "SELECT to_jsonb(s)::text FROM spans s JOIN traces t USING(trace_id) "
        "WHERE t.project_id=:pid AND coalesce(t.metadata->>'source', '') <> 'evaluation' "
        "ORDER BY s.span_id",
        "SELECT to_jsonb(u)::text FROM token_usages u JOIN traces t USING(trace_id) "
        "WHERE t.project_id=:pid AND coalesce(t.metadata->>'source', '') <> 'evaluation' "
        "ORDER BY u.id",
        "SELECT to_jsonb(k)::text FROM knowledge_documents k ORDER BY document_id",
        "SELECT to_jsonb(m)::text FROM memory_records m WHERE project_id=:pid ORDER BY memory_id",
    ]
    async with factory() as session:
        await session.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"))
        for statement in statements:
            stream = await session.stream_scalars(text(statement), {"pid": project_id})
            async for row in stream:
                digest.update(json.dumps(row).encode())
    return digest.hexdigest()
