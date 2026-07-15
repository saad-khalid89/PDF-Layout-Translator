import os
import shutil

from src.config import load_config
from src.extract_images import attach_image_metadata
from src.extract_pdf import extract_page_layout, init_manifest, save_page_json, save_manifest
from src.extract_tables import attach_tables_to_page
from src.classify_blocks import classify_page_elements
from src.ocr_images import attach_ocr_to_images
from src.render_pages import render_selected_pages
from src.rebuild_pdf import rebuild_translated_pdf
from src.select_pages import choose_representative_pages, scan_document_pages
from src.translate_blocks import translate_page
from src.validate_output import validate_run, write_validation_report


def main() -> None:
    cfg = load_config()
    cfg.ensure_directories()
    print(f"[1/7] Input PDF: {cfg.pdf_path}")
    print(f"[1/7] OCR engine: {cfg.ocr_engine}")
    print(f"[1/7] OCR languages: {cfg.ocr_languages}")
    print(f"[1/7] Translation engine: {cfg.translation_engine}")
    if cfg.translation_engine == "deepl" and not os.getenv("DEEPL_API_KEY"):
        raise RuntimeError("DEEPL_API_KEY is required because translation engine is set to 'deepl'.")
    if cfg.ocr_engine in {"none", "off", "disabled"}:
        print("[warn] OCR is disabled. Text inside images/diagrams will not be translated.")
    elif cfg.ocr_engine == "tesseract" and shutil.which("tesseract") is None:
        print("[warn] OCR engine is 'tesseract' but the 'tesseract' command is not installed or not on PATH.")
        print("[warn] Install it first or rerun with --ocr none.")

    print("[2/7] Scanning document pages")
    scan_results = scan_document_pages(cfg.pdf_path)
    selected_pages = choose_representative_pages(scan_results, cfg.page_indices)
    print(f"[2/7] Selected pages: {selected_pages}")

    manifest = init_manifest(cfg, selected_pages)
    save_manifest(cfg, manifest)

    print("[3/7] Rendering original page previews")
    render_selected_pages(cfg.pdf_path, selected_pages, cfg.output_original_pages, page_labels=selected_pages)

    page_payloads = []
    print("[4/7] Extracting layout, tables, images, OCR, and translations")
    for page_index in selected_pages:
        print(f"  - Processing page {page_index}")
        page_payload = extract_page_layout(
            cfg.pdf_path,
            page_index,
            ocr_engine=cfg.ocr_engine,
            min_ocr_confidence=cfg.min_ocr_confidence,
            ocr_languages=cfg.ocr_languages,
        )
        page_payload = classify_page_elements(page_payload)
        page_payload = attach_tables_to_page(cfg.pdf_path, page_index, page_payload)
        page_payload = attach_image_metadata(cfg.pdf_path, page_index, page_payload)
        page_payload = attach_ocr_to_images(cfg.pdf_path, page_index, page_payload, cfg)
        page_payload = translate_page(page_payload, cfg)
        save_page_json(cfg, page_payload)
        page_payloads.append(page_payload)

    print("[5/7] Rebuilding translated PDF")
    translated_page_map = rebuild_translated_pdf(cfg, page_payloads)
    print("[6/7] Rendering translated page previews")
    render_selected_pages(
        cfg.output_pdf,
        list(range(len(selected_pages))),
        cfg.output_translated_pages,
        page_labels=[translated_page_map[index] for index in range(len(selected_pages))],
    )

    print("[7/7] Writing validation report")
    report = validate_run(cfg, page_payloads)
    write_validation_report(cfg.output_validation_report, report)
    print(f"[done] Output PDF: {cfg.output_pdf}")
    print(f"[done] Validation report: {cfg.output_validation_report}")


if __name__ == "__main__":
    main()
