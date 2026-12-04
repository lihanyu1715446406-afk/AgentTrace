"""限制送入模型的证据体积，显式标注节选；响应仍保留完整工具输出。"""

import json


def evidence_text(data, limit: int = 12000) -> str:
    raw = json.dumps(data, ensure_ascii=False)
    if len(raw) <= limit:
        return raw
    return json.dumps(
        {
            "prompt_excerpt_only": True,
            "original_characters": len(raw),
            "warning": "模型只看到了证据节选，不能据此断言未展示部分的状态",
            "excerpt": raw[:limit],
        },
        ensure_ascii=False,
    )
