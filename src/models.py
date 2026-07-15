from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


BBox = list[float]


@dataclass
class SpanModel:
    bbox: BBox
    text: str
    font: str
    size: float
    bold: bool
    italic: bool


@dataclass
class TranslationRecord:
    source_lang: str
    target_lang: str
    engine: str
    protected_source_text: str
    protected_tokens: dict[str, str]
    translated_protected_text: str
    translated_text: str
    glossary_applied: dict[str, str] = field(default_factory=dict)


@dataclass
class OCRResult:
    id: str
    text: str
    confidence: float
    bbox_image_px: list[int]
    bbox_pdf: BBox
    translated_text: str = ""


@dataclass
class TableCell:
    r: int
    c: int
    bbox: BBox
    text: str


@dataclass
class ValidationIssue:
    severity: str
    page_index: int
    element_id: str
    message: str
    details: dict[str, Any] = field(default_factory=dict)
