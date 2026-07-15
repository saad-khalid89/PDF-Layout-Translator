from __future__ import annotations

import re


NUM_RE = re.compile(r"(?<![A-Za-z0-9])[-+]?\d+(?:[.,]\d+)?(?![A-Za-z])")
UNIT_RE = re.compile(r"\b(?:mm|cm|m|km|°C|V|W|kW|Nm|bar|kg|g|mg|A|mA|Hz|rpm|ml|l|L|kPa|MPa|%)\b")
PRODUCT_CODE_RE = re.compile(r"\b[A-Z]{1,5}[-/]?[A-Z0-9]{2,}\b")


def extract_numbers(text: str) -> list[str]:
    return NUM_RE.findall(text or "")


def extract_units(text: str) -> list[str]:
    return UNIT_RE.findall(text or "")


def extract_product_codes(text: str) -> list[str]:
    return PRODUCT_CODE_RE.findall(text or "")
