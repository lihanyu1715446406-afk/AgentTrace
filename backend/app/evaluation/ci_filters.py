"""评测 CI 的用例筛选：标签子集、数量限制与失败用例回放。

放在 backend 包内而不是 scripts/，方便单测直接导入，避免 mypy 把同一个
脚本同时识别成 ``eval_ci`` 和 ``scripts.eval_ci`` 两个模块。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .standard_cases import STANDARD_EVAL_CASES


def select_cases(
    *,
    rerun_failed: str = "",
    tags: str = "",
    limit: int = 0,
) -> tuple[list[dict[str, Any]], str]:
    """按失败回放 / 标签 / 数量筛选用例，返回 (cases, 过滤说明)。"""
    cases = list(STANDARD_EVAL_CASES)
    notes: list[str] = []

    if rerun_failed:
        payload = json.loads(Path(rerun_failed).read_text(encoding="utf-8"))
        failed_ids = {
            str(item.get("case_id"))
            for item in payload.get("cases", [])
            if item.get("passed") is not True or item.get("status") != "completed"
        }
        cases = [case for case in cases if case["case_id"] in failed_ids]
        notes.append(f"rerun_failed={len(failed_ids)}")

    selected_tags = {tag.strip() for tag in tags.split(",") if tag.strip()}
    if selected_tags:
        cases = [case for case in cases if selected_tags & set(case["tags"])]
        notes.append(f"tags={'/'.join(sorted(selected_tags))}")

    if limit > 0:
        cases = cases[:limit]
        notes.append(f"limit={limit}")

    return cases, ",".join(notes) or "full"
