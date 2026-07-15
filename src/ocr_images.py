from __future__ import annotations

import csv
import json
import shutil
import subprocess
import tempfile

import fitz


def attach_ocr_to_images(pdf_path, page_index: int, page_payload: dict, cfg) -> dict:
    doc = fitz.open(pdf_path)
    try:
        page = doc[page_index]
        log_path = cfg.output_logs / f"ocr_page_{page_index + 1:03d}.jsonl"
        log_lines = []

        for element in page_payload["elements"]:
            if element["type"] != "image":
                continue

            bbox = fitz.Rect(element["bbox"])
            pix = page.get_pixmap(clip=bbox, matrix=fitz.Matrix(2, 2), alpha=False)
            image_bytes = pix.tobytes("png")
            pixel_width = pix.width
            pixel_height = pix.height

            element["image"]["pixel_size"] = {"width": pixel_width, "height": pixel_height}
            ocr_items = run_ocr_on_image_bytes(image_bytes, cfg.ocr_engine, cfg.ocr_languages)

            mapped_items = []
            for idx, item in enumerate(ocr_items):
                if item["confidence"] < cfg.min_ocr_confidence:
                    continue
                bbox_pdf = _map_ocr_bbox_to_pdf(element["bbox"], [pixel_width, pixel_height], item["bbox_image_px"])
                mapped = {
                    "id": f"{element['id']}_ocr_{idx:03d}",
                    "text": item["text"],
                    "confidence": item["confidence"],
                    "bbox_image_px": item["bbox_image_px"],
                    "bbox_pdf": bbox_pdf,
                    "translated_text": "",
                }
                mapped_items.append(mapped)
                log_lines.append(json.dumps({"page_index": page_index, "element_id": element["id"], **mapped}, ensure_ascii=False))

            element["image"]["ocr_results"] = mapped_items

        log_path.write_text("\n".join(log_lines), encoding="utf-8")
        return page_payload
    finally:
        doc.close()


def run_ocr_on_image_bytes(image_bytes: bytes, engine_name: str, ocr_languages: str = "eng") -> list[dict]:
    if engine_name in {"none", "off", "disabled"}:
        return []

    if engine_name == "paddleocr":
        try:
            from paddleocr import PaddleOCR

            ocr = PaddleOCR(use_angle_cls=True, lang=ocr_languages)
            result = ocr.ocr(image_bytes, cls=True) or []
            items = []
            for line in result[0] if result else []:
                quad = line[0]
                text, confidence = line[1]
                xs = [point[0] for point in quad]
                ys = [point[1] for point in quad]
                items.append(
                    {
                        "text": text,
                        "confidence": float(confidence),
                        "bbox_image_px": [int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))],
                    }
                )
            return items
        except Exception:
            return []

    if engine_name == "tesseract":
        try:
            return _run_tesseract_cli(image_bytes, ocr_languages)
        except Exception:
            return []

    return []


def _run_tesseract_cli(image_bytes: bytes, ocr_languages: str) -> list[dict]:
    if shutil.which("tesseract") is None:
        return []

    with tempfile.NamedTemporaryFile(suffix=".png") as temp_image:
        temp_image.write(image_bytes)
        temp_image.flush()
        completed = subprocess.run(
            ["tesseract", temp_image.name, "stdout", "-l", ocr_languages, "--psm", "6", "tsv"],
            capture_output=True,
            text=True,
            check=False,
        )

    if completed.returncode != 0 or not completed.stdout.strip():
        return []

    items = []
    reader = csv.DictReader(completed.stdout.splitlines(), delimiter="\t")
    for row in reader:
        text = (row.get("text") or "").strip()
        if not text:
            continue

        try:
            conf_raw = float(row.get("conf", "-1"))
        except ValueError:
            conf_raw = -1.0
        confidence = max(0.0, min(1.0, conf_raw / 100.0))

        try:
            left = int(row.get("left", "0"))
            top = int(row.get("top", "0"))
            width = int(row.get("width", "0"))
            height = int(row.get("height", "0"))
        except ValueError:
            continue

        if width <= 0 or height <= 0:
            continue

        items.append(
            {
                "text": text,
                "confidence": confidence,
                "bbox_image_px": [left, top, left + width, top + height],
            }
        )
    return items


def _map_ocr_bbox_to_pdf(image_bbox_pdf: list[float], image_px_size: list[int], ocr_bbox_px: list[int]) -> list[float]:
    pdf_x0, pdf_y0, pdf_x1, pdf_y1 = image_bbox_pdf
    image_width, image_height = image_px_size
    px0, py0, px1, py1 = ocr_bbox_px

    scale_x = (pdf_x1 - pdf_x0) / max(1, image_width)
    scale_y = (pdf_y1 - pdf_y0) / max(1, image_height)

    return [
        pdf_x0 + px0 * scale_x,
        pdf_y0 + py0 * scale_y,
        pdf_x0 + px1 * scale_x,
        pdf_y0 + py1 * scale_y,
    ]
