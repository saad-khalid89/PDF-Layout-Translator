from __future__ import annotations

import json
import os
from pathlib import Path

import requests

from src.protect_tokens import protect_text, restore_text


WARNING_TRANSLATIONS = {
    "WAARSCHUWING": "WARNING",
    "LET OP": "CAUTION",
    "GEVAAR": "DANGER",
    "OPMERKING": "NOTE",
}


def translate_page(page_payload: dict, cfg) -> dict:
    glossary = _load_glossary(cfg.glossary_path)
    log_path = cfg.output_logs / f"translation_page_{page_payload['page_index'] + 1:03d}.jsonl"
    log_lines = []

    for element in page_payload["elements"]:
        if element["type"] == "text":
            if element.get("skip_translation"):
                element["translation"] = {
                    "source_lang": cfg.source_lang,
                    "target_lang": cfg.target_lang,
                    "engine": cfg.translation_engine,
                    "protected_source_text": element["text"],
                    "protected_tokens": {},
                    "translated_protected_text": element["text"],
                    "translated_text": element["text"],
                    "glossary_applied": {},
                    "status": "skipped",
                    "reason": element.get("skip_reason", "unspecified"),
                }
                continue
            record = _translate_text(element["text"], cfg, glossary)
            element["translation"] = record
            log_lines.append(json.dumps({"page_index": page_payload["page_index"], "element_id": element["id"], **record}, ensure_ascii=False))
        elif element["type"] == "table":
            translated_cells = []
            for cell in element["table"]["cells"]:
                record = _translate_text(cell["text"], cfg, glossary)
                translated_cells.append({"r": cell["r"], "c": cell["c"], "translated_text": record["translated_text"]})
                log_lines.append(
                    json.dumps(
                        {
                            "page_index": page_payload["page_index"],
                            "element_id": element["id"],
                            "cell": [cell["r"], cell["c"]],
                            **record,
                        },
                        ensure_ascii=False,
                    )
                )
            element["translation"] = {"cells": translated_cells}
        elif element["type"] == "image":
            for ocr_item in element.get("image", {}).get("ocr_results", []):
                record = _translate_text(ocr_item["text"], cfg, glossary)
                ocr_item["translated_text"] = record["translated_text"]
                log_lines.append(
                    json.dumps(
                        {
                            "page_index": page_payload["page_index"],
                            "element_id": element["id"],
                            "ocr_id": ocr_item["id"],
                            **record,
                        },
                        ensure_ascii=False,
                    )
                )

    log_path.write_text("\n".join(log_lines), encoding="utf-8")
    return page_payload


def _translate_text(text: str, cfg, glossary: dict[str, str]) -> dict:
    if not text.strip():
        return {
            "source_lang": cfg.source_lang,
            "target_lang": cfg.target_lang,
            "engine": cfg.translation_engine,
            "protected_source_text": text,
            "protected_tokens": {},
            "translated_protected_text": text,
            "translated_text": text,
            "glossary_applied": {},
            "status": "empty",
        }

    protected_text, protected_tokens = protect_text(text)
    translated_protected = _dispatch_translation(protected_text, cfg)
    translated = restore_text(translated_protected, protected_tokens)

    glossary_applied = {}
    for source_term, target_term in glossary.items():
        if source_term in translated:
            translated = translated.replace(source_term, target_term)
            glossary_applied[source_term] = target_term

    return {
        "source_lang": cfg.source_lang,
        "target_lang": cfg.target_lang,
        "engine": cfg.translation_engine,
        "protected_source_text": protected_text,
        "protected_tokens": protected_tokens,
        "translated_protected_text": translated_protected,
        "translated_text": _postprocess_known_terms(translated),
        "glossary_applied": glossary_applied,
        "status": "ok",
    }


def _dispatch_translation(text: str, cfg) -> str:
    engine = cfg.translation_engine
    if engine == "mock":
        return _mock_translate(text)
    if engine == "deepl":
        return _translate_with_deepl(text, cfg.source_lang, cfg.target_lang)
    if engine == "openai":
        return _translate_with_openai(text, cfg.source_lang, cfg.target_lang)
    raise ValueError(f"Unsupported translation engine: {engine}")


def _mock_translate(text: str) -> str:
    translated = text
    for source, target in WARNING_TRANSLATIONS.items():
        translated = translated.replace(source, target)
    return translated


def _translate_with_deepl(text: str, source_lang: str, target_lang: str) -> str:
    api_key = os.getenv("DEEPL_API_KEY")
    if not api_key:
        raise RuntimeError("DEEPL_API_KEY is required for translation_engine=deepl")
    response = requests.post(
        os.getenv("DEEPL_API_URL", "https://api-free.deepl.com/v2/translate"),
        data={
            "text": text,
            "source_lang": source_lang.upper(),
            "target_lang": target_lang.upper(),
        },
        headers={"Authorization": f"DeepL-Auth-Key {api_key}"},
        timeout=60,
    )
    response.raise_for_status()
    payload = response.json()
    return payload["translations"][0]["text"]


def _translate_with_openai(text: str, source_lang: str, target_lang: str) -> str:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is required for translation_engine=openai")
    base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    model = os.getenv("OPENAI_TRANSLATION_MODEL", "gpt-4.1-mini")
    response = requests.post(
        f"{base_url}/chat/completions",
        json={
            "model": model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        f"Translate from {source_lang} to {target_lang}. Preserve placeholders like __TOK_001__ exactly."
                    ),
                },
                {"role": "user", "content": text},
            ],
            "temperature": 0,
        },
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=60,
    )
    response.raise_for_status()
    payload = response.json()
    return payload["choices"][0]["message"]["content"].strip()


def _load_glossary(glossary_path: Path | None) -> dict[str, str]:
    if not glossary_path or not glossary_path.exists():
        return {}
    glossary: dict[str, str] = {}
    for line in glossary_path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.strip().startswith("#") or "=" not in line:
            continue
        source, target = line.split("=", 1)
        glossary[source.strip()] = target.strip()
    return glossary


def _postprocess_known_terms(text: str) -> str:
    translated = text
    for source, target in WARNING_TRANSLATIONS.items():
        translated = translated.replace(source, target)
    return translated
