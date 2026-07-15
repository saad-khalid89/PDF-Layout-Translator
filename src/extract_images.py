from __future__ import annotations

import hashlib

import fitz

from src.utils_bbox import normalize_bbox


def attach_image_metadata(pdf_path, page_index: int, page_payload: dict) -> dict:
    doc = fitz.open(pdf_path)
    try:
        page = doc[page_index]
        image_counter = 0
        for image in page.get_images(full=True):
            xref = image[0]
            image_rects = page.get_image_rects(xref, transform=False)
            if not image_rects:
                continue
            image_bytes = doc.extract_image(xref).get("image", b"")
            digest = hashlib.sha256(image_bytes).hexdigest() if image_bytes else "unavailable"

            for rect in image_rects:
                page_payload["elements"].append(
                    {
                        "id": f"img_{image_counter:03d}",
                        "type": "image",
                        "role": "diagram",
                        "bbox": normalize_bbox(list(rect)),
                        "text": "",
                        "image": {
                            "xref": xref,
                            "hash": f"sha256:{digest}",
                            "bbox": normalize_bbox(list(rect)),
                            "ocr_results": [],
                        },
                    }
                )
                image_counter += 1
        return page_payload
    finally:
        doc.close()
