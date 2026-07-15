from __future__ import annotations

import re

from src.utils_units import PRODUCT_CODE_RE, NUM_RE, UNIT_RE


SYMBOL_RE = re.compile(r"[≤≥±]")


def protect_text(text: str) -> tuple[str, dict[str, str]]:
    protected: dict[str, str] = {}
    matches: list[tuple[int, int, str]] = []

    for regex in [PRODUCT_CODE_RE, UNIT_RE, NUM_RE, SYMBOL_RE]:
        for match in regex.finditer(text):
            matches.append((match.start(), match.end(), match.group(0)))

    if not matches:
        return text, protected

    matches.sort(key=lambda item: (item[0], -(item[1] - item[0])))
    accepted: list[tuple[int, int, str]] = []
    cursor = -1
    for start, end, value in matches:
        if start < cursor:
            continue
        accepted.append((start, end, value))
        cursor = end

    parts: list[str] = []
    last_index = 0
    for index, (start, end, value) in enumerate(accepted, start=1):
        token = f"__TOK_{index:03d}__"
        parts.append(text[last_index:start])
        parts.append(token)
        protected[token] = value
        last_index = end
    parts.append(text[last_index:])

    return "".join(parts), protected


def restore_text(text: str, protected_tokens: dict[str, str]) -> str:
    restored = text
    for token, original in protected_tokens.items():
        restored = restored.replace(token, original)
    return restored
