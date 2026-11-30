"""轻量文本词元：英文/数字词 + 中文双字，用于无 embedding 时的关键词检索。"""

from __future__ import annotations

import re

_WORD_RE = re.compile(r"[a-z0-9_]+")
_CJK_RE = re.compile(r"[一-鿿]")


def lexical_tokens(text: str) -> set[str]:
    """把文本转成词元集合。

    - 英文/数字按连续词切分；
    - 中文按相邻双字切分（bigram），无需分词器即可获得稳定的词面匹配。
    """
    lowered = text.lower()
    words = _WORD_RE.findall(lowered)
    chars = _CJK_RE.findall(lowered)
    bigrams = ["".join(pair) for pair in zip(chars, chars[1:], strict=False)]
    return set(words + bigrams)
