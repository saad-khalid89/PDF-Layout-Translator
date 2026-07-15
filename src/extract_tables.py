from __future__ import annotations

from collections import defaultdict

import fitz
import pdfplumber

from src.utils_bbox import area, bbox_overlap_ratio, intersection_area, normalize_bbox, union_bbox
from src.utils_text import join_spans_readably


def attach_tables_to_page(pdf_path, page_index: int, page_payload: dict) -> dict:
    doc = fitz.open(pdf_path)
    plumber = pdfplumber.open(str(pdf_path))
    try:
        page = doc[page_index]
        plumber_page = plumber.pages[page_index]
        words = [
            {
                "text": word[4],
                "bbox": normalize_bbox(word[:4]),
            }
            for word in page.get_text("words")
        ]

        tables = plumber_page.find_tables()
        table_bboxes: list[list[float]] = []
        for table_idx, table in enumerate(tables):
            cells = []
            row_counts: dict[int, int] = defaultdict(int)

            for cell in table.cells:
                if not cell:
                    continue
                x0, top, x1, bottom = cell
                cell_bbox = normalize_bbox([x0, top, x1, bottom])
                row_idx = _row_index_for_cell(table, cell)
                col_idx = row_counts[row_idx]
                row_counts[row_idx] += 1
                words_in_cell = [
                    word["text"]
                    for word in words
                    if bbox_overlap_ratio(cell_bbox, word["bbox"]) >= 0.8
                ]
                cells.append(
                    {
                        "r": row_idx,
                        "c": col_idx,
                        "bbox": cell_bbox,
                        "text": join_spans_readably(words_in_cell),
                    }
                )

            if not cells:
                continue

            rows = max(cell["r"] for cell in cells) + 1
            cols = max(cell["c"] for cell in cells) + 1
            table_bbox = union_bbox([cell["bbox"] for cell in cells])
            table_bboxes.append(table_bbox)
            page_payload["elements"].append(
                {
                    "id": f"tbl_{table_idx:03d}",
                    "type": "table",
                    "role": "table",
                    "bbox": table_bbox,
                    "text": "",
                    "table": {
                        "rows": rows,
                        "cols": cols,
                        "cells": sorted(cells, key=lambda item: (item["r"], item["c"])),
                    },
                }
            )
        _mark_table_text_duplicates(page_payload, table_bboxes)
        return page_payload
    finally:
        plumber.close()
        doc.close()


def _row_index_for_cell(table, target_cell) -> int:
    for idx, row in enumerate(table.rows):
        for row_cell in row.cells:
            if row_cell == target_cell:
                return idx
    return 0


def _mark_table_text_duplicates(page_payload: dict, table_bboxes: list[list[float]]) -> None:
    if not table_bboxes:
        return

    for element in page_payload["elements"]:
        if element["type"] != "text":
            continue

        text_area = area(element["bbox"])
        if text_area == 0:
            continue

        max_overlap = max(intersection_area(element["bbox"], table_bbox) / text_area for table_bbox in table_bboxes)
        if max_overlap >= 0.7:
            element["skip_translation"] = True
            element["skip_rebuild"] = True
            element["skip_reason"] = "covered_by_table"
