from __future__ import annotations

from statistics import median

from src.utils_text import looks_like_bullet, punctuation_density


WARNING_KEYWORDS = ("WAARSCHUWING", "LET OP", "GEVAAR", "OPMERKING")


def classify_page_elements(page_payload: dict) -> dict:
    text_elements = [element for element in page_payload["elements"] if element["type"] == "text"]
    if not text_elements:
        return page_payload

    median_size = median(
        span["size"]
        for element in text_elements
        for span in element.get("spans", [])
    )
    header_ids = set(page_payload.get("header_footer", {}).get("header_ids", []))
    footer_ids = set(page_payload.get("header_footer", {}).get("footer_ids", []))

    for element in text_elements:
        text = element.get("text", "")
        upper_text = text.upper()
        max_size = max((span["size"] for span in element.get("spans", [])), default=median_size)
        is_bold = any(span["bold"] for span in element.get("spans", []))

        if element["id"] in header_ids:
            element["role"] = "header"
        elif element["id"] in footer_ids:
            element["role"] = "footer"
        elif any(keyword in upper_text for keyword in WARNING_KEYWORDS):
            element["role"] = "warning"
        elif looks_like_bullet(text):
            element["role"] = "bullet_list"
        elif max_size >= median_size * 1.25 and len(text) <= 120 and is_bold and punctuation_density(text) < 0.08:
            element["role"] = "heading"
        else:
            element["role"] = "paragraph"

    return page_payload
