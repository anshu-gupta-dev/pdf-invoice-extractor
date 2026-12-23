# PDF Invoice Extractor & REST Normalizer

A small Python pipeline for pulling structured fields out of PDF invoices, catching formatting or math errors, and normalizing totals to a target currency via a REST exchange-rate endpoint.

## What it does

- Extracts text from multi-page PDFs with `pypdf` and fails cleanly on missing or unreadable files.
- Parses vendor name, invoice number, dates (`YYYY-MM-DD`, `DD-MM-YYYY`, `DD/MM/YYYY`), line items, subtotal, tax, and total into dictionaries.
- Flags missing fields, invalid dates, and subtotal/total arithmetic mismatches as `warnings` rather than aborting the whole batch.
- Fetches conversion rates from a REST JSON API (checking HTTP status and JSON structure, with an optional offline fallback map) and writes `normalized_invoices.json` + `invoice_summary.csv` via `pandas`.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Usage

Generate sample invoice PDFs and run the pipeline:

```bash
python -m scripts.generate_samples
python -m src.pipeline --input-dir sample_data --output-dir output --target-currency INR
```

To use a live exchange-rate endpoint:

```bash
python -m src.pipeline --input-dir sample_data --output-dir output --api-base-url https://open.er-api.com/v6/latest
```

## Tests

```bash
pytest -v
```

`tests/test_extractor.py` spins up a local `ThreadingHTTPServer` to verify `200`, `404`, `500`, and malformed JSON responses without external network flakiness.
