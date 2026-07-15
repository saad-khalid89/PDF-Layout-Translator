from __future__ import annotations

import re
from collections import Counter


def join_spans_readably(parts: list[str]) -> str:
    text = " ".join(part.strip() for part in parts if part and part.strip())
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"\s+([,.;:!?])", r"\1", text)
    return text


def estimate_alignment(spans: list[dict], page_width: float) -> str:
    left_edges = [round(span["bbox"][0], 1) for span in spans]
    right_edges = [round(span["bbox"][2], 1) for span in spans]
    centers = [round((span["bbox"][0] + span["bbox"][2]) / 2.0, 1) for span in spans]

    left_common = Counter(left_edges).most_common(1)[0][1]
    right_common = Counter(right_edges).most_common(1)[0][1]
    center_common = Counter(centers).most_common(1)[0][1]
    threshold = max(1, len(spans) // 2)

    if center_common >= threshold and abs(sum(centers) / len(centers) - page_width / 2.0) < page_width * 0.1:
        return "center"
    if right_common >= threshold:
        return "right"
    return "left"


def estimate_line_height(lines: list[dict], spans: list[dict]) -> float:
    if len(lines) > 1:
        tops = sorted(line["bbox"][1] for line in lines if "bbox" in line)
        deltas = [b - a for a, b in zip(tops, tops[1:]) if b > a]
        if deltas:
            return sum(deltas) / len(deltas)
    if spans:
        return max(span["size"] * 1.2 for span in spans)
    return 12.0


def normalize_text_for_repeat(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def looks_like_bullet(text: str) -> bool:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return False
    bullet_re = re.compile(r"^(?:[•\-–]|\d+[.)])\s+")
    return sum(1 for line in lines if bullet_re.match(line)) >= max(1, len(lines) // 2)


def punctuation_density(text: str) -> float:
    if not text:
        return 0.0
    punct = sum(1 for ch in text if ch in ",.;:!?()[]")
    return punct / max(1, len(text))


def text_quality_score(text: str) -> float:
    normalized = (text or "").strip()
    if not normalized:
        return 0.0

    length = len(normalized)
    letters = sum(ch.isalpha() for ch in normalized)
    spaces = sum(ch.isspace() for ch in normalized)
    digits = sum(ch.isdigit() for ch in normalized)
    weird = sum(not (ch.isalnum() or ch.isspace() or ch in ",.;:!?()[]/%+-<>=:_&'\"") for ch in normalized)
    digit_in_word = len(re.findall(r"[A-Za-z]\d|\d[A-Za-z]", normalized))
    long_symbol_runs = len(re.findall(r"[^A-Za-z0-9\s]{3,}", normalized))

    letter_ratio = letters / max(1, length)
    space_ratio = spaces / max(1, length)
    digit_ratio = digits / max(1, length)
    weird_ratio = weird / max(1, length)

    score = 0.0
    score += min(0.6, letter_ratio)
    score += min(0.15, space_ratio * 0.5)
    score -= min(0.4, digit_ratio * 0.8)
    score -= min(0.5, weird_ratio * 1.5)
    score -= min(0.3, digit_in_word * 0.08)
    score -= min(0.3, long_symbol_runs * 0.1)
    return max(0.0, min(1.0, score))


def text_looks_garbled(text: str) -> bool:
    normalized = (text or "").strip()
    if not normalized:
        return False
    return text_quality_score(normalized) < 0.32
