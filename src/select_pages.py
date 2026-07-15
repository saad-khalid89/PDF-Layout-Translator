from __future__ import annotations

from dataclasses import dataclass

import fitz


@dataclass
class PageScanResult:
    page_index: int
    text_block_count: int
    image_count: int
    word_count: int
    warning_hits: int
    candidate_table_score: int
    dense_text_score: int


WARNING_KEYWORDS = ("WAARSCHUWING", "LET OP", "GEVAAR", "OPMERKING")


def scan_document_pages(pdf_path: str) -> list[PageScanResult]:
    results: list[PageScanResult] = []
    doc = fitz.open(pdf_path)
    try:
        for page_index, page in enumerate(doc):
            blocks = page.get_text("blocks")
            text_blocks = [block for block in blocks if len(block) >= 5 and str(block[4]).strip()]
            text = page.get_text("text")
            words = page.get_text("words")
            drawings = page.get_drawings()

            warning_hits = sum(text.upper().count(keyword) for keyword in WARNING_KEYWORDS)
            candidate_table_score = text.count("\t") + text.count("|") + len(drawings)
            dense_text_score = len(words) + warning_hits * 20

            results.append(
                PageScanResult(
                    page_index=page_index,
                    text_block_count=len(text_blocks),
                    image_count=len(page.get_images(full=True)),
                    word_count=len(words),
                    warning_hits=warning_hits,
                    candidate_table_score=candidate_table_score,
                    dense_text_score=dense_text_score,
                )
            )
    finally:
        doc.close()
    return results


def choose_representative_pages(
    results: list[PageScanResult],
    requested_pages: list[int] | None,
) -> list[int]:
    if requested_pages:
        return requested_pages
    if not results:
        raise ValueError("No pages found in PDF")

    table_page = max(results, key=lambda item: (item.candidate_table_score, item.word_count)).page_index
    diagram_page = max(results, key=lambda item: (item.image_count, item.word_count)).page_index
    dense_page = max(results, key=lambda item: (item.dense_text_score, item.text_block_count)).page_index

    ordered = []
    for candidate in [table_page, diagram_page, dense_page]:
        if candidate not in ordered:
            ordered.append(candidate)

    for item in results:
        if len(ordered) == 3:
            break
        if item.page_index not in ordered:
            ordered.append(item.page_index)

    return ordered[:3]
