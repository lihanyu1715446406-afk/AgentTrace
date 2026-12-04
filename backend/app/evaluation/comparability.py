"""对评测输入快照与评分规则生成指纹，避免把不同条件下的总分直接比较。"""

from __future__ import annotations

import hashlib
import json

from ..core.config import get_settings

# 修改评分语义时递增；旧报告保留原版本，不能用新版本重新解释旧分数。
SCORING_VERSION = "2"


def _fingerprint(value: object) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def dataset_fingerprint(snapshots: list[dict]) -> str | None:
    """只使用实际运行的用例快照；时间戳和所在数据集不影响用例语义。"""
    if not snapshots or any(not snapshot.get("case_id") for snapshot in snapshots):
        return None
    ignored = {"created_at", "updated_at", "dataset_id"}
    cases = [
        {key: value for key, value in snapshot.items() if key not in ignored}
        for snapshot in snapshots
    ]
    return _fingerprint(sorted(cases, key=lambda case: case["case_id"]))


def scoring_fingerprint(task) -> str:
    """捕获本次评分使用的配置及环境默认值，不包含 API Key 等凭据。"""
    settings = get_settings()
    defaults = {
        name: getattr(settings, f"evaluation_{name}")
        for name in (
            "latency_target_ms",
            "latency_max_ms",
            "p95_target_ms",
            "p95_max_ms",
            "tokens_target",
            "tokens_max",
            "cost_target",
            "cost_max",
            "input_price_per_mtok",
            "output_price_per_mtok",
        )
    }
    return _fingerprint(
        {
            "version": SCORING_VERSION,
            "dimension_weights": task.dimension_weights or {},
            "metric_weights": task.metric_weights or {},
            "metric_config": task.metric_config or {},
            "enable_llm_judge": task.enable_llm_judge,
            "judge_model": task.judge_model if task.enable_llm_judge else None,
            "judge_min_confidence": task.judge_min_confidence if task.enable_llm_judge else None,
            "defaults": defaults,
        }
    )
