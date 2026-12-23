"""End-to-end invoice PDF processing pipeline with JSON and CSV/pandas export."""

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from .currency_api import CurrencyAPIError, fetch_exchange_rate
from .parser import parse_invoice_text
from .pdf_utils import PDFExtractionError, extract_text_from_pdf


def process_invoice_pdf(
    pdf_path: str | Path,
    target_currency: str = "INR",
    api_base_url: Optional[str] = None,
    fallback_rates: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """Extract, parse, validate, and normalize one invoice PDF."""
    path = Path(pdf_path)
    try:
        raw_text = extract_text_from_pdf(path)
    except (FileNotFoundError, PDFExtractionError) as exc:
        return {
            "source_file": path.name,
            "status": "error",
            "error": str(exc),
            "is_valid": False,
            "warnings": [str(exc)],
        }

    parsed = parse_invoice_text(raw_text)
    parsed["source_file"] = path.name
    parsed["status"] = "ok"

    amount = parsed.get("total")
    source_currency = parsed.get("currency")
    converted_total = None
    exchange_rate = None
    rate_source = None

    if amount is not None and source_currency:
        if source_currency == target_currency.upper():
            exchange_rate = 1.0
            converted_total = round(amount, 2)
            rate_source = "identity"
        else:
            if api_base_url:
                try:
                    exchange_rate = fetch_exchange_rate(
                        source_currency, target_currency, api_base_url=api_base_url
                    )
                    rate_source = "rest_api"
                except CurrencyAPIError as exc:
                    parsed["warnings"].append(f"REST API conversion failed: {exc}")
            if exchange_rate is None and fallback_rates and source_currency in fallback_rates:
                exchange_rate = float(fallback_rates[source_currency])
                rate_source = "fallback_table"

            if exchange_rate is not None:
                converted_total = round(amount * exchange_rate, 2)

    parsed["target_currency"] = target_currency.upper()
    parsed["exchange_rate"] = exchange_rate
    parsed["rate_source"] = rate_source
    parsed["converted_total"] = converted_total
    parsed["is_valid"] = len(parsed["warnings"]) == 0
    return parsed


def process_directory(
    input_dir: str | Path,
    output_dir: str | Path,
    target_currency: str = "INR",
    api_base_url: Optional[str] = None,
    fallback_rates: Optional[Dict[str, float]] = None,
) -> pd.DataFrame:
    """Process all PDFs in input_dir, saving JSON records and a pandas CSV summary."""
    in_path = Path(input_dir)
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    pdf_files = sorted(in_path.glob("*.pdf"))
    records: List[Dict[str, Any]] = [
        process_invoice_pdf(
            pdf,
            target_currency=target_currency,
            api_base_url=api_base_url,
            fallback_rates=fallback_rates,
        )
        for pdf in pdf_files
    ]

    json_file = out_path / "normalized_invoices.json"
    json_file.write_text(json.dumps(records, indent=2), encoding="utf-8")

    summary_rows = [
        {
            "source_file": r.get("source_file"),
            "vendor": r.get("vendor"),
            "invoice_number": r.get("invoice_number"),
            "date": r.get("date"),
            "currency": r.get("currency"),
            "total": r.get("total"),
            "target_currency": r.get("target_currency"),
            "converted_total": r.get("converted_total"),
            "is_valid": r.get("is_valid"),
            "warning_count": len(r.get("warnings", [])),
            "warnings": "; ".join(r.get("warnings", [])),
        }
        for r in records
    ]
    df = pd.DataFrame(summary_rows)
    df.to_csv(out_path / "invoice_summary.csv", index=False)
    return df


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract and normalize PDF invoices.")
    parser.add_argument("--input-dir", default="sample_data", help="Directory containing PDF invoices")
    parser.add_argument("--output-dir", default="output", help="Directory for JSON/CSV outputs")
    parser.add_argument("--target-currency", default="INR", help="Target currency code")
    parser.add_argument("--api-base-url", default=None, help="Optional REST exchange rate endpoint")
    args = parser.parse_args()

    default_fallback = {"USD": 85.0, "EUR": 92.0, "GBP": 107.0, "INR": 1.0}
    df = process_directory(
        args.input_dir,
        args.output_dir,
        target_currency=args.target_currency,
        api_base_url=args.api_base_url,
        fallback_rates=default_fallback,
    )
    print(df.to_string(index=False))


if __name__ == "__main__":
    main()
