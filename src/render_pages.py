from __future__ import annotations

from pathlib import Path

import fitz


def render_selected_pages(pdf_path, page_indices: list[int], output_dir: Path, page_labels: list[int] | None = None) -> None:
    doc = fitz.open(pdf_path)
    try:
        for idx, page_index in enumerate(page_indices):
            page = doc[page_index]
            pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
            label = page_labels[idx] if page_labels is not None else page_index
            output_path = output_dir / f"page_{label + 1:03d}.png"
            pix.save(output_path)
    finally:
        doc.close()
