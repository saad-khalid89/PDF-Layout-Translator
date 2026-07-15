from __future__ import annotations

import json

import fitz

from src.font_manager import choose_font


ALIGN_MAP = {"left": 0, "center": 1, "right": 2}


def rebuild_translated_pdf(cfg, page_payloads: list[dict]) -> dict[int, int]:
    source_doc = fitz.open(cfg.pdf_path)
    output_doc = fitz.open()
    try:
        selected = sorted(page_payloads, key=lambda payload: payload["page_index"])
        log_lines = []
        translated_page_map = {}

        for output_index, payload in enumerate(selected):
            source_page_index = payload["page_index"]
            output_doc.insert_pdf(source_doc, from_page=source_page_index, to_page=source_page_index)
            page = output_doc[output_index]
            _apply_redactions(page, payload)
            for event in _insert_translated_content(page, payload, cfg):
                log_lines.append(json.dumps(event, ensure_ascii=False))
            translated_page_map[output_index] = source_page_index

        output_doc.save(cfg.output_pdf)
        rebuild_log = cfg.output_logs / "rebuild_all_pages.jsonl"
        rebuild_log.write_text("\n".join(log_lines), encoding="utf-8")
        return translated_page_map
    finally:
        output_doc.close()
        source_doc.close()


def _apply_redactions(page, payload: dict) -> None:
    for element in payload["elements"]:
        if element["type"] == "text":
            if element.get("skip_rebuild"):
                continue
            page.add_redact_annot(fitz.Rect(element["bbox"]), fill=(1, 1, 1))
        elif element["type"] == "table":
            for cell in element["table"]["cells"]:
                if cell["text"].strip():
                    page.add_redact_annot(fitz.Rect(cell["bbox"]), fill=(1, 1, 1))
    page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE)


def _insert_translated_content(page, payload: dict, cfg) -> list[dict]:
    events = []
    for element in payload["elements"]:
        if element["type"] == "text":
            if element.get("skip_rebuild"):
                continue
            style = choose_font(element.get("style", {}), cfg.assets_fonts_dir)
            result = insert_autofit_textbox(
                page=page,
                bbox=element["bbox"],
                text=element["translation"]["translated_text"],
                font_style=style,
                alignment=element.get("alignment", "left"),
                line_height=element.get("line_height", style["size"] * 1.2),
            )
            element["rebuild"] = result
            events.append({"page_index": payload["page_index"], "element_id": element["id"], **result})
        elif element["type"] == "table":
            for cell in element["table"]["cells"]:
                translated = _lookup_translated_cell(element, cell["r"], cell["c"])
                style = choose_font({"size": 9.0, "font": "Helvetica"}, cfg.assets_fonts_dir)
                result = insert_autofit_textbox(
                    page=page,
                    bbox=cell["bbox"],
                    text=translated,
                    font_style=style,
                    alignment="left",
                    line_height=style["size"] * 1.2,
                )
                cell["rebuild"] = result
                events.append(
                    {
                        "page_index": payload["page_index"],
                        "element_id": element["id"],
                        "cell": [cell["r"], cell["c"]],
                        **result,
                    }
                )
        elif element["type"] == "image":
            for ocr_item in element.get("image", {}).get("ocr_results", []):
                _mask_image_text(page, ocr_item["bbox_pdf"])
                style = choose_font({"size": _bbox_font_size(ocr_item["bbox_pdf"]), "font": "Helvetica"}, cfg.assets_fonts_dir)
                result = insert_autofit_textbox(
                    page=page,
                    bbox=ocr_item["bbox_pdf"],
                    text=ocr_item["translated_text"] or ocr_item["text"],
                    font_style=style,
                    alignment="center",
                    line_height=style["size"] * 1.1,
                )
                ocr_item["rebuild"] = result
                events.append(
                    {
                        "page_index": payload["page_index"],
                        "element_id": element["id"],
                        "ocr_id": ocr_item["id"],
                        **result,
                    }
                )
    return events


def insert_autofit_textbox(page, bbox: list[float], text: str, font_style: dict, alignment: str, line_height: float) -> dict:
    rect = fitz.Rect(bbox)
    original_size = float(font_style["size"])
    min_size = max(original_size * 0.85, 6.0)
    font_size = original_size
    status = "fit"
    overflow = True

    while font_size >= min_size:
        rc = page.insert_textbox(
            rect,
            text,
            fontname=font_style["fontname"],
            fontfile=font_style["fontfile"],
            fontsize=font_size,
            align=ALIGN_MAP.get(alignment, 0),
            lineheight=max(1.0, line_height / max(original_size, 1.0)),
            color=(0, 0, 0),
            overlay=True,
        )
        if rc >= 0:
            overflow = False
            break
        font_size -= 0.25

    if overflow:
        page.draw_rect(rect, color=None, fill=(1, 1, 1), overlay=True)
        clipped = _clip_text(text, max_chars=max(1, int((rect.width / max(min_size, 1.0)) * max(rect.height / max(min_size, 1.0), 1))))
        page.insert_textbox(
            rect,
            clipped,
            fontname=font_style["fontname"],
            fontfile=font_style["fontfile"],
            fontsize=min_size,
            align=ALIGN_MAP.get(alignment, 0),
            lineheight=max(1.0, line_height / max(original_size, 1.0)),
            color=(0, 0, 0),
            overlay=True,
        )
        status = "clipped"
        font_size = min_size

    return {
        "bbox": bbox,
        "font_size": round(font_size, 2),
        "status": status,
        "overflow": overflow,
    }


def _lookup_translated_cell(element: dict, row: int, col: int) -> str:
    for cell in element.get("translation", {}).get("cells", []):
        if cell["r"] == row and cell["c"] == col:
            return cell["translated_text"]
    return ""


def _mask_image_text(page, bbox: list[float]) -> None:
    page.draw_rect(fitz.Rect(bbox), color=None, fill=(1, 1, 1), overlay=True)


def _bbox_font_size(bbox: list[float]) -> float:
    return max(6.0, min(18.0, (bbox[3] - bbox[1]) * 0.75))


def _clip_text(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    return text[: max(0, max_chars - 1)].rstrip() + "…"
