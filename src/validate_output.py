from __future__ import annotations

from dataclasses import dataclass, field

import fitz
import numpy as np

from src.utils_bbox import intersection_area, rectangles_intersect
from src.utils_units import extract_numbers, extract_units


@dataclass
class ValidationReport:
    lines: list[str] = field(default_factory=list)

    def add(self, line: str) -> None:
        self.lines.append(line)

    def render(self) -> str:
        return "\n".join(self.lines) + "\n"


def validate_run(cfg, page_payloads: list[dict]) -> ValidationReport:
    report = ValidationReport()
    report.add("Layout Translation PoC Validation Report")
    report.add(f"Source PDF: {cfg.pdf_path}")
    report.add(f"Translated PDF: {cfg.output_pdf}")
    report.add(f"Selected pages: {[payload['page_index'] for payload in page_payloads]}")
    report.add("")

    source_doc = fitz.open(cfg.pdf_path)
    translated_doc = fitz.open(cfg.output_pdf)
    try:
        _validate_page_geometry(report, source_doc, translated_doc, page_payloads)
        _validate_tables(report, page_payloads)
        _validate_text_integrity(report, page_payloads)
        _validate_overlaps(report, page_payloads)
        _validate_visual_similarity(report, source_doc, translated_doc, page_payloads)
    finally:
        source_doc.close()
        translated_doc.close()
    return report


def write_validation_report(path, report: ValidationReport) -> None:
    path.write_text(report.render(), encoding="utf-8")


def _validate_page_geometry(report: ValidationReport, source_doc, translated_doc, page_payloads: list[dict]) -> None:
    report.add("Layout Validation")
    report.add(f"- Output page count={translated_doc.page_count} expected_selected_pages={len(page_payloads)}")
    for translated_index, payload in enumerate(page_payloads):
        src_page = source_doc[payload["page_index"]]
        out_page = translated_doc[translated_index]
        size_match = src_page.rect == out_page.rect
        report.add(
            f"- Source Page {payload['page_index']} -> Output Page {translated_index}: size_match={size_match} source=({src_page.rect.width:.2f},{src_page.rect.height:.2f}) "
            f"translated=({out_page.rect.width:.2f},{out_page.rect.height:.2f})"
        )
        missing = 0
        overflow = 0
        for element in payload["elements"]:
            if element["type"] == "text":
                if element.get("skip_rebuild"):
                    continue
                if not element.get("translation", {}).get("translated_text", "").strip():
                    missing += 1
                if element.get("rebuild", {}).get("overflow"):
                    overflow += 1
            elif element["type"] == "table":
                for cell in element["table"]["cells"]:
                    if not _find_translated_cell_text(element, cell["r"], cell["c"]).strip():
                        missing += 1
                    if cell.get("rebuild", {}).get("overflow"):
                        overflow += 1
            elif element["type"] == "image":
                for ocr_item in element.get("image", {}).get("ocr_results", []):
                    if not (ocr_item.get("translated_text") or ocr_item.get("text", "")).strip():
                        missing += 1
                    if ocr_item.get("rebuild", {}).get("overflow"):
                        overflow += 1
        report.add(f"  missing_items={missing} overflow_items={overflow}")
    report.add("")


def _validate_tables(report: ValidationReport, page_payloads: list[dict]) -> None:
    report.add("Table Validation")
    for payload in page_payloads:
        for element in payload["elements"]:
            if element["type"] != "table":
                continue
            expected = element["table"]["rows"] * element["table"]["cols"]
            actual = len(element["table"]["cells"])
            translated = len(element.get("translation", {}).get("cells", []))
            report.add(
                f"- Page {payload['page_index']} {element['id']}: rows={element['table']['rows']} cols={element['table']['cols']} "
                f"cells={actual} translated_cells={translated} expected_slots={expected}"
            )
    report.add("")


def _validate_text_integrity(report: ValidationReport, page_payloads: list[dict]) -> None:
    report.add("Numeric + Unit Validation")
    for payload in page_payloads:
        for element in payload["elements"]:
            if element["type"] == "text":
                if element.get("skip_translation"):
                    continue
                translated_text = element.get("translation", {}).get("translated_text", "")
                numbers_ok = sorted(extract_numbers(element["text"])) == sorted(extract_numbers(translated_text))
                units_ok = sorted(extract_units(element["text"])) == sorted(extract_units(translated_text))
                report.add(f"- Page {payload['page_index']} {element['id']}: numbers_ok={numbers_ok} units_ok={units_ok}")
            elif element["type"] == "table":
                for cell in element["table"]["cells"]:
                    translated_text = _find_translated_cell_text(element, cell["r"], cell["c"])
                    numbers_ok = sorted(extract_numbers(cell["text"])) == sorted(extract_numbers(translated_text))
                    units_ok = sorted(extract_units(cell["text"])) == sorted(extract_units(translated_text))
                    report.add(
                        f"- Page {payload['page_index']} {element['id']}[{cell['r']},{cell['c']}]: numbers_ok={numbers_ok} units_ok={units_ok}"
                    )
    report.add("")


def _validate_overlaps(report: ValidationReport, page_payloads: list[dict]) -> None:
    report.add("Overlap Validation")
    for payload in page_payloads:
        inserted = []
        for element in payload["elements"]:
            if element["type"] == "text":
                if element.get("skip_rebuild"):
                    continue
                inserted.append({"id": element["id"], "bbox": element["bbox"]})
            elif element["type"] == "table":
                for cell in element["table"]["cells"]:
                    inserted.append({"id": f"{element['id']}[{cell['r']},{cell['c']}]", "bbox": cell["bbox"]})
            elif element["type"] == "image":
                for ocr_item in element.get("image", {}).get("ocr_results", []):
                    inserted.append({"id": ocr_item["id"], "bbox": ocr_item["bbox_pdf"]})

        overlap_found = False
        for idx, left in enumerate(inserted):
            for right in inserted[idx + 1 :]:
                if left["id"] == right["id"]:
                    continue
                if rectangles_intersect(left["bbox"], right["bbox"]):
                    overlap_found = True
                    report.add(
                        f"- Page {payload['page_index']}: overlap {left['id']} vs {right['id']} area={intersection_area(left['bbox'], right['bbox']):.2f}"
                    )
        if not overlap_found:
            report.add(f"- Page {payload['page_index']}: no overlaps detected")
    report.add("")


def _validate_visual_similarity(report: ValidationReport, source_doc, translated_doc, page_payloads: list[dict]) -> None:
    report.add("Visual Sanity")
    for translated_index, payload in enumerate(page_payloads):
        src_page = source_doc[payload["page_index"]]
        out_page = translated_doc[translated_index]
        src_pix = src_page.get_pixmap(matrix=fitz.Matrix(1, 1), alpha=False)
        out_pix = out_page.get_pixmap(matrix=fitz.Matrix(1, 1), alpha=False)
        src = np.frombuffer(src_pix.samples, dtype=np.uint8).reshape(src_pix.height, src_pix.width, src_pix.n)
        out = np.frombuffer(out_pix.samples, dtype=np.uint8).reshape(out_pix.height, out_pix.width, out_pix.n)
        channels = min(src.shape[2], out.shape[2], 3)
        diff_ratio = _pixel_diff_ratio(src[:, :, :channels], out[:, :, :channels])
        report.add(f"- Page {payload['page_index']}: pixel_diff_ratio={diff_ratio:.4f}")
    report.add("")


def _find_translated_cell_text(element: dict, row: int, col: int) -> str:
    for cell in element.get("translation", {}).get("cells", []):
        if cell["r"] == row and cell["c"] == col:
            return cell["translated_text"]
    return ""


def _pixel_diff_ratio(src: np.ndarray, out: np.ndarray) -> float:
    if src.shape != out.shape:
        min_height = min(src.shape[0], out.shape[0])
        min_width = min(src.shape[1], out.shape[1])
        min_channels = min(src.shape[2], out.shape[2])
        src = src[:min_height, :min_width, :min_channels]
        out = out[:min_height, :min_width, :min_channels]

    changed = np.any(src != out, axis=2)
    return float(changed.mean())
