from __future__ import annotations

import argparse
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


@dataclass
class AppConfig:
    root_dir: Path
    pdf_path: Path
    source_lang: str
    target_lang: str
    page_indices: list[int] | None
    ocr_engine: str
    translation_engine: str
    glossary_path: Path | None
    keep_text_selectable: bool
    min_ocr_confidence: float
    ocr_languages: str

    @property
    def input_dir(self) -> Path:
        return self.root_dir / "input"

    @property
    def document_stem(self) -> str:
        return self.pdf_path.stem or "document"

    @property
    def output_dir(self) -> Path:
        return self.root_dir / "output"

    @property
    def document_output_dir(self) -> Path:
        return self.output_dir / self.document_stem

    @property
    def output_original_pages(self) -> Path:
        return self.document_output_dir / "original_pages"

    @property
    def output_translated_pages(self) -> Path:
        return self.document_output_dir / "translated_pages"

    @property
    def output_layout_json(self) -> Path:
        return self.document_output_dir / "layout_json"

    @property
    def output_pdf_dir(self) -> Path:
        return self.document_output_dir / "translated_pdf"

    @property
    def output_pdf(self) -> Path:
        return self.output_pdf_dir / f"{self.document_stem}_translated_poc.pdf"

    @property
    def output_logs(self) -> Path:
        return self.document_output_dir / "logs"

    @property
    def output_validation_report(self) -> Path:
        return self.document_output_dir / "validation_report.txt"

    @property
    def assets_fonts_dir(self) -> Path:
        return self.root_dir / "assets" / "fonts"

    def ensure_directories(self) -> None:
        for path in [
            self.input_dir,
            self.document_output_dir,
            self.output_original_pages,
            self.output_translated_pages,
            self.output_layout_json,
            self.output_pdf_dir,
            self.output_logs,
            self.assets_fonts_dir,
        ]:
            path.mkdir(parents=True, exist_ok=True)


def _parse_pages(value: str | None) -> list[int] | None:
    if not value:
        return None
    return [int(part.strip()) for part in value.split(",") if part.strip()]


def _default_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _load_dotenv(env_path: Path) -> None:
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if not key:
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        os.environ.setdefault(key, value)


def load_config(argv: Iterable[str] | None = None) -> AppConfig:
    root_dir = _default_root()
    _load_dotenv(root_dir / ".env")

    parser = argparse.ArgumentParser(description="Layout-faithful PDF translation PoC")
    parser.add_argument("pdf_input", nargs="?", default=None, help="Path to source PDF")
    parser.add_argument("--pdf", default=None, help="Path to source PDF")
    parser.add_argument("--pages", default=None, help="Comma-separated zero-based page indices")
    parser.add_argument("--source", default="nl", help="Source language code")
    parser.add_argument("--target", default="en", help="Target language code")
    parser.add_argument("--ocr", default=os.getenv("POC_OCR_ENGINE", "paddleocr"))
    parser.add_argument("--translate", default=os.getenv("POC_TRANSLATION_ENGINE", "deepl"))
    parser.add_argument("--glossary", default=os.getenv("POC_GLOSSARY_PATH"))
    parser.add_argument("--selectable", default=os.getenv("POC_SELECTABLE_TEXT", "yes"))
    parser.add_argument("--ocr-languages", default=os.getenv("POC_OCR_LANGUAGES", "en"))
    parser.add_argument(
        "--min-ocr-confidence",
        type=float,
        default=float(os.getenv("POC_MIN_OCR_CONFIDENCE", "0.50")),
    )
    args = parser.parse_args(list(argv) if argv is not None else None)

    pdf_arg = args.pdf or args.pdf_input
    if not pdf_arg:
        parser.error("Provide a PDF path: `python run_poc.py /path/to/file.pdf` or `--pdf /path/to/file.pdf`.")

    pdf_path = Path(pdf_arg).expanduser().resolve()
    if not pdf_path.exists():
        parser.error(f"PDF not found: {pdf_path}")
    if pdf_path.suffix.lower() != ".pdf":
        parser.error(f"Input must be a PDF file: {pdf_path}")

    glossary_path = Path(args.glossary) if args.glossary else None

    return AppConfig(
        root_dir=root_dir,
        pdf_path=pdf_path,
        source_lang=args.source,
        target_lang=args.target,
        page_indices=_parse_pages(args.pages),
        ocr_engine=args.ocr.lower(),
        translation_engine=args.translate.lower(),
        glossary_path=glossary_path,
        keep_text_selectable=args.selectable.strip().lower() != "no",
        min_ocr_confidence=args.min_ocr_confidence,
        ocr_languages=args.ocr_languages,
    )
