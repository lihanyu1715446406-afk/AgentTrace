"""关键词记忆检索的中英同义扩展。

关键词模式没有 embedding，英文查询无法匹配中文记忆（反之亦然）。这里用一个小型
同义词表做确定性的查询扩展：命中任一同义词时，把同组其他写法追加到查询里，
再交给现有的词元重叠检索。它不是翻译器，只覆盖诊断场景的高频词。
"""

from __future__ import annotations

_SYNONYM_GROUPS: tuple[tuple[str, ...], ...] = (
    ("payment", "支付", "付款"),
    ("timeout", "超时"),
    ("login", "登录"),
    ("cost", "成本", "费用"),
    ("token", "令牌"),
    ("error", "错误", "报错"),
    ("failure", "failed", "失败"),
    ("downstream", "下游"),
    ("retry", "重试"),
    ("latency", "延迟", "耗时"),
    ("memory", "记忆"),
    ("trace", "轨迹"),
    ("span",),
    ("root cause", "根因"),
    ("incident", "故障", "事件"),
)


def expand_memory_query(query: str) -> str:
    """追加同组同义词；没有命中时原样返回，保证确定性。"""
    lowered = query.lower()
    extras: list[str] = []
    for group in _SYNONYM_GROUPS:
        if any(term in lowered for term in group):
            extras.extend(term for term in group if term.lower() not in lowered)
    if not extras:
        return query
    # dict.fromkeys 去重且保持顺序，避免同一词被多个组重复追加。
    return f"{query} {' '.join(dict.fromkeys(extras))}"
