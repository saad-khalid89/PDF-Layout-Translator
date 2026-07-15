# Layout-Faithful PDF Translation PoC

This project translates a small set of PDF pages while preserving the original layout as closely as possible.

It is built for a PoC workflow:

- extract page layout into structured JSON
- classify blocks and tables
- OCR text inside images/diagrams
- translate block-by-block
- rebuild a translated PDF using original coordinates
- generate validation outputs

## What It Does

Given an input PDF, the pipeline:

- selects 3 representative pages automatically unless you pass `--pages`
- extracts text blocks, spans, tables, and image regions
- OCRs text inside image regions
- translates text block-by-block
- redraws translated text into the original bounding boxes
- writes layout JSON, rendered page PNGs, a translated PDF, and a validation report

## Current Limits

- The default translation engine is `deepl`, so you must provide a `DEEPL_API_KEY`.
- `mock` still exists for pipeline-only testing, but it is not the default path anymore.
- OCR quality depends on the installed engine and the source PDF quality.
- Embedded PDF fonts are not fully reused; the fallback path uses Noto Sans if the font files are present.
- The base dependency stack is compatible with Python `3.14`.
- Default OCR uses the system `tesseract` binary so the Python environment stays lightweight.

## Project Structure

```text
poc_layout_translation/
  README.md
  requirements.txt
  run_poc.py
  input/
  output/
  assets/
    fonts/
  src/
```

Each run writes outputs under:

```text
output/<pdf-file-name-without-extension>/
```

Example:

```text
output/catalog/
  original_pages/
  translated_pages/
  layout_json/
  translated_pdf/
  logs/
  validation_report.txt
```

## Setup

## 1. Create a virtual environment

```bash
cd "/Users/ai/Desktop/Projects/AI document translation"
python3 -m venv .venv
source .venv/bin/activate
```

## 2. Install Python dependencies

```bash
pip install -r poc_layout_translation/requirements.txt
```

## 3. Add your DeepL key in `.env`

Create this file:

```text
poc_layout_translation/.env
```

Put this inside it:

```text
DEEPL_API_KEY="your_actual_deepl_key_here"
```

You can copy the template:

```bash
cp poc_layout_translation/.env.example poc_layout_translation/.env
```

## 4. Install OCR runtime

You have two supported OCR modes:

### Option A: Tesseract

This is the default in the code and the recommended option for Python `3.14`.

```bash
brew install tesseract
```

If `brew` is missing on your Mac, install Homebrew first. See the Homebrew section below.

Run with:

```bash
python3 poc_layout_translation/run_poc.py /path/to/file.pdf --ocr tesseract
```

For Dutch manuals, the default OCR language set is:

```text
nld+eng
```

You can override it if needed:

```bash
python3 poc_layout_translation/run_poc.py /path/to/file.pdf --ocr tesseract --ocr-languages nld+eng
```

### Option B: PaddleOCR

This is still supported by the code, but it is not part of the base requirements because Python package compatibility is weaker on newer Python versions.

If your environment supports it, install manually:

```bash
pip install paddleocr
```

## 5. Optional fonts

If you want the fallback font files available, place these in:

```text
poc_layout_translation/assets/fonts/
```

Recommended files:

- `NotoSans-Regular.ttf`
- `NotoSans-Bold.ttf`
- `NotoSans-Italic.ttf`
- `NotoSans-BoldItalic.ttf`

If they are missing, PyMuPDF will fall back to built-in fonts where possible.

## Translation Engine Options

## 1. DeepL

This is the default.

Run:

```bash
python3 poc_layout_translation/run_poc.py /path/to/file.pdf
```

## 2. Mock mode

No external API needed.

Use this only for pipeline testing:

```bash
python3 poc_layout_translation/run_poc.py /path/to/file.pdf --translate mock
```

## 3. OpenAI

Set your API key:

```bash
export OPENAI_API_KEY="your_key_here"
```

Run:

```bash
python3 poc_layout_translation/run_poc.py /path/to/file.pdf --translate openai
```

Optional environment variables:

```bash
export OPENAI_BASE_URL="https://api.openai.com/v1"
export OPENAI_TRANSLATION_MODEL="gpt-4.1-mini"
```

## Basic Usage

Run against any PDF directly:

```bash
python3 poc_layout_translation/run_poc.py /absolute/path/to/document.pdf
```

This will auto-select 3 pages.

## Run with specific pages

Use zero-based page indices:

```bash
python3 poc_layout_translation/run_poc.py /absolute/path/to/document.pdf --pages 2,7,11
```

## Run with Tesseract OCR

```bash
python3 poc_layout_translation/run_poc.py /absolute/path/to/document.pdf --ocr tesseract
```

## Run with explicit source/target languages

```bash
python3 poc_layout_translation/run_poc.py /absolute/path/to/document.pdf --source nl --target en
```

## Run with glossary

Create a glossary file like this:

```text
Motor=Motor
Koppel=Torque
Spanning=Voltage
```

Then run:

```bash
python3 poc_layout_translation/run_poc.py /absolute/path/to/document.pdf --glossary /absolute/path/to/glossary.txt
```

## Output Files

For input file `document.pdf`, outputs will be written to:

```text
poc_layout_translation/output/document/
```

Main outputs:

- `translated_pdf/document_translated_poc.pdf`
- `original_pages/page_XXX.png`
- `translated_pages/page_XXX.png`
- `layout_json/page_XXX.json`
- `layout_json/document_manifest.json`
- `validation_report.txt`
- `logs/extraction.log`
- `logs/ocr_page_XXX.jsonl`
- `logs/translation_page_XXX.jsonl`
- `logs/rebuild_all_pages.jsonl`

## Recommended First Run

Then run:

```bash
python3 poc_layout_translation/run_poc.py "/absolute/path/to/your.pdf" --pages 0,1,2 --ocr none
```

Then inspect:

- the translated PDF
- the JSON files
- the validation report

## Homebrew on macOS

Check whether Homebrew is already installed:

```bash
brew --version
```

If you get `command not found: brew`, install Homebrew with the official installer:

```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```

After installation, the installer will tell you which command to run to add Homebrew to your shell.

Typical Apple Silicon Mac step:

```bash
echo 'eval "$(/opt/homebrew/bin/brew shellenv)"' >> ~/.zprofile
eval "$(/opt/homebrew/bin/brew shellenv)"
```

Typical Intel Mac step:

```bash
echo 'eval "$(/usr/local/bin/brew shellenv)"' >> ~/.zprofile
eval "$(/usr/local/bin/brew shellenv)"
```

Then verify:

```bash
brew --version
```

Install Tesseract:

```bash
brew install tesseract
```

Verify:

```bash
tesseract --version
```

## What To Check After Running

Open these files first:

- `output/<name>/translated_pdf/<name>_translated_poc.pdf`
- `output/<name>/validation_report.txt`
- `output/<name>/layout_json/document_manifest.json`

Look for:

- page size preserved
- tables still aligned
- translated text drawn inside original regions
- OCR text in diagrams replaced or overlaid correctly
- no heavy overflow or clipping in the validation report

## Common Problems

## `PDF not found`

Use an absolute path or verify the file exists.

Example:

```bash
python3 poc_layout_translation/run_poc.py "/Users/ai/Desktop/manual.pdf"
```

## OCR returns nothing

- try `--ocr tesseract`
- check image quality in the source PDF
- lower or tune OCR confidence in code if needed

## `pip install` fails on Python 3.14

The base requirements should install on Python `3.14`.

If installation still fails, it is usually because an optional OCR package was installed separately. Use the default `tesseract` path instead of Python OCR packages.

## Translation is not actually translating

You are probably using the default `mock` engine.

Switch to:

- `--translate deepl`
- `--translate openai`

and set the matching API key.

## Font appearance looks different

Place the Noto Sans font files in `assets/fonts/`.

## Quick Command Summary

Setup:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r poc_layout_translation/requirements.txt
```

Run:

```bash
python3 poc_layout_translation/run_poc.py "/absolute/path/to/file.pdf"
```

Run with pages:

```bash
python3 poc_layout_translation/run_poc.py "/absolute/path/to/file.pdf" --pages 3,8,14
```

Run with real translation:

```bash
export OPENAI_API_KEY="your_key_here"
python3 poc_layout_translation/run_poc.py "/absolute/path/to/file.pdf" --translate openai
```
