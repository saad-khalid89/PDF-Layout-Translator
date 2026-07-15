from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import fitz

from src.config import AppConfig
from src.ocr_images import run_ocr_on_image_bytes
from src.utils_bbox import near_bottom, near_top, normalize_bbox
from src.utils_text import (
    estimate_alignment,
    estimate_line_height,
    join_spans_readably,
    normalize_text_for_repeat,
    text_looks_garbled,
    text_quality_score,
)


def _is_bold(font_name: str) -> bool:
    return "bold" in font_name.lower() or font_name.lower().endswith("-bd")


def _is_italic(font_name: str) -> bool:
    lowered = font_name.lower()
    return "italic" in lowered or "oblique" in lowered or lowered.endswith("-it")


def extract_page_layout(
    pdf_path: Path,
    page_index: int,
    ocr_engine: str = "none",
    min_ocr_confidence: float = 0.5,
    ocr_languages: str = "eng",
) -> dict:
    doc = fitz.open(pdf_path)
    try:
        page = doc[page_index]
        page_dict = page.get_text("dict")
        page_payload = {
            "page_index": page_index,
            "page_size": {"width": float(page.rect.width), "height": float(page.rect.height)},
            "rotation": int(page.rotation),
            "elements": [],
            "header_footer": {"header_ids": [], "footer_ids": [], "page_number": None},
        }

        top_band: list[str] = []
        bottom_band: list[str] = []
        page_number_candidate = None

        text_idx = 0
        for block in page_dict["blocks"]:
            if block["type"] != 0:
                continue

            spans = []
            block_text_parts = []
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    text = span.get("text", "")
                    if not text.strip():
                        continue
                    span_payload = {
                        "bbox": normalize_bbox(span["bbox"]),
                        "text": text,
                        "font": span.get("font", "Helvetica"),
                        "size": float(span.get("size", 12.0)),
                        "bold": _is_bold(span.get("font", "")),
                        "italic": _is_italic(span.get("font", "")),
                    }
                    spans.append(span_payload)
                    block_text_parts.append(text)

            if not spans:
                continue

            text = join_spans_readably(block_text_parts)
            bbox = normalize_bbox(block["bbox"])
            element_id = f"t_{text_idx:03d}"
            text_idx += 1
            extraction = {
                "method": "pdf_text",
                "quality_score": round(text_quality_score(text), 3),
            }

            if ocr_engine not in {"none", "off", "disabled"} and text_looks_garbled(text):
                ocr_text, ocr_confidence = _ocr_block_text(page, bbox, ocr_engine, min_ocr_confidence, ocr_languages)
                if ocr_text:
                    pdf_score = text_quality_score(text)
                    ocr_score = text_quality_score(ocr_text)
                    if ocr_score > pdf_score + 0.1:
                        text = ocr_text
                        extraction = {
                            "method": "ocr_fallback",
                            "quality_score": round(ocr_score, 3),
                            "replaced_pdf_text_score": round(pdf_score, 3),
                            "ocr_confidence": round(ocr_confidence, 3),
                        }

            element = {
                "id": element_id,
                "type": "text",
                "role": "paragraph",
                "bbox": bbox,
                "text": text,
                "alignment": estimate_alignment(spans, page.rect.width),
                "line_height": estimate_line_height(block.get("lines", []), spans),
                "spans": spans,
                "style": {
                    "font": spans[0]["font"],
                    "size": spans[0]["size"],
                    "bold": spans[0]["bold"],
                    "italic": spans[0]["italic"],
                },
                "extraction": extraction,
            }
            page_payload["elements"].append(element)

            normalized = normalize_text_for_repeat(text)
            if near_top(page.rect.height, bbox):
                top_band.append(element_id)
            if near_bottom(page.rect.height, bbox):
                bottom_band.append(element_id)
                if text.strip().isdigit():
                    page_number_candidate = {"text": text.strip(), "bbox": bbox}

        page_payload["header_footer"]["header_ids"] = top_band
        page_payload["header_footer"]["footer_ids"] = bottom_band
        page_payload["header_footer"]["page_number"] = page_number_candidate
        return page_payload
    finally:
        doc.close()


def _ocr_block_text(
    page,
    bbox: list[float],
    ocr_engine: str,
    min_confidence: float,
    ocr_languages: str,
) -> tuple[str, float]:
    pix = page.get_pixmap(clip=fitz.Rect(bbox), matrix=fitz.Matrix(2, 2), alpha=False)
    items = run_ocr_on_image_bytes(pix.tobytes("png"), ocr_engine, ocr_languages)
    accepted = [item for item in items if item["confidence"] >= min_confidence and item["text"].strip()]
    if not accepted:
        return "", 0.0
    accepted.sort(key=lambda item: (item["bbox_image_px"][1], item["bbox_image_px"][0]))
    text = join_spans_readably([item["text"] for item in accepted])
    confidence = sum(item["confidence"] for item in accepted) / len(accepted)
    return text, confidence


def init_manifest(cfg: AppConfig, selected_pages: list[int]) -> dict:
    return {
        "source_pdf": str(cfg.pdf_path),
        "selected_pages": selected_pages,
        "languages": {"source": cfg.source_lang, "target": cfg.target_lang},
        "translation_engine": cfg.translation_engine,
        "ocr_engine": cfg.ocr_engine,
        "tool_versions": _tool_versions(),
        "font_policy": {
            "reuse_original_when_possible": True,
            "fallback_family": "Noto Sans",
            "substitutions": {},
        },
        "keep_text_selectable": cfg.keep_text_selectable,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }


def _tool_versions() -> dict[str, str]:
    versions = {}
    try:
        import fitz as pymupdf

        versions["pymupdf"] = getattr(pymupdf, "VersionBind", "unknown")
    except Exception:
        versions["pymupdf"] = "unavailable"

    try:
        import pdfplumber

        versions["pdfplumber"] = getattr(pdfplumber, "__version__", "unknown")
    except Exception:
        versions["pdfplumber"] = "unavailable"

    try:
        import paddleocr

        versions["paddleocr"] = getattr(paddleocr, "__version__", "unknown")
    except Exception:
        versions["paddleocr"] = "unavailable"

    return versions


def save_page_json(cfg: AppConfig, page_payload: dict) -> None:
    page_name = f"page_{page_payload['page_index'] + 1:03d}.json"
    path = cfg.output_layout_json / page_name
    path.write_text(json.dumps(page_payload, indent=2, ensure_ascii=False), encoding="utf-8")
    extraction_log = cfg.output_logs / "extraction.log"
    with extraction_log.open("a", encoding="utf-8") as handle:
        handle.write(
            json.dumps(
                {
                    "page_index": page_payload["page_index"],
                    "element_count": len(page_payload["elements"]),
                    "header_footer": page_payload.get("header_footer", {}),
                },
                ensure_ascii=False,
            )
            + "\n"
        )


def save_manifest(cfg: AppConfig, manifest: dict) -> None:
    path = cfg.output_layout_json / "document_manifest.json"
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
