"""Tests for PDF extraction, invoice parsing, REST API checks, and pipeline export."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading

import pytest

from src.currency_api import CurrencyAPIError, fetch_exchange_rate
from src.parser import parse_invoice_text
from src.pdf_utils import PDFExtractionError, create_text_pdf, extract_text_from_pdf
from src.pipeline import process_directory, process_invoice_pdf


class _MockRatesHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path == "/v6/latest/USD":
            body = json.dumps({"result": "success", "rates": {"INR": 85.5, "EUR": 0.92}}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/v6/latest/BAD":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"{not-valid-json")
        elif self.path == "/v6/latest/ERR":
            self.send_response(500)
            self.end_headers()
            self.wfile.write(b"Internal Server Error")
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format: str, *args: object) -> None:
        return


@pytest.fixture(scope="module")
def mock_api_url():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _MockRatesHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{port}/v6/latest"
    server.shutdown()
    server.server_close()


def test_pdf_creation_and_extraction(tmp_path: Path) -> None:
    pdf_path = tmp_path / "sample.pdf"
    create_text_pdf(
        [
            "Vendor: Acme Corp",
            "Invoice Number: INV-100",
            "Date: 2026-12-22",
            "Currency: USD",
            "- API Package | qty=2 | unit_price=25.00",
            "Subtotal: 50.00",
            "Tax: 5.00",
            "Total: 55.00",
        ],
        pdf_path,
    )
    text = extract_text_from_pdf(pdf_path)
    assert "Vendor: Acme Corp" in text
    parsed = parse_invoice_text(text)
    assert parsed["is_valid"] is True
    assert parsed["date"] == "2026-12-22"
    assert parsed["total"] == 55.00


def test_missing_and_mismatched_fields_flagged() -> None:
    broken_text = """
    Vendor: Broken Labs
    Date: 99/99/2026
    Currency: USD
    - OCR Job | qty=2 | unit_price=40.00
    Subtotal: 80.00
    Tax: 8.00
    Total: 120.00
    """
    parsed = parse_invoice_text(broken_text)
    assert parsed["is_valid"] is False
    warnings = " | ".join(parsed["warnings"])
    assert "invoice_number" in warnings
    assert "Invalid date format" in warnings
    assert "Total mismatch" in warnings


def test_corrupt_or_missing_pdf_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        extract_text_from_pdf(tmp_path / "does_not_exist.pdf")

    corrupt = tmp_path / "corrupt.pdf"
    corrupt.write_text("not a real pdf", encoding="utf-8")
    with pytest.raises(PDFExtractionError):
        extract_text_from_pdf(corrupt)


def test_rest_api_checks_status_and_extracts_json(mock_api_url: str) -> None:
    rate = fetch_exchange_rate("USD", "INR", api_base_url=mock_api_url)
    assert rate == 85.5

    with pytest.raises(CurrencyAPIError, match="HTTP 500"):
        fetch_exchange_rate("ERR", "INR", api_base_url=mock_api_url)

    with pytest.raises(CurrencyAPIError, match="not valid JSON"):
        fetch_exchange_rate("BAD", "INR", api_base_url=mock_api_url)

    with pytest.raises(CurrencyAPIError, match="HTTP 404"):
        fetch_exchange_rate("ZZZ", "INR", api_base_url=mock_api_url)


def test_end_to_end_pipeline_and_csv_export(tmp_path: Path, mock_api_url: str) -> None:
    in_dir = tmp_path / "pdfs"
    out_dir = tmp_path / "out"
    create_text_pdf(
        [
            "Vendor: Northstar AI",
            "Invoice Number: INV-204",
            "Date: 20/12/2026",
            "Currency: USD",
            "- LLM Credits | qty=2 | unit_price=50.00",
            "Subtotal: 100.00",
            "Tax: 10.00",
            "Total: 110.00",
        ],
        in_dir / "usd.pdf",
    )

    single = process_invoice_pdf(in_dir / "usd.pdf", target_currency="INR", api_base_url=mock_api_url)
    assert single["is_valid"] is True
    assert single["converted_total"] == round(110.0 * 85.5, 2)
    assert single["rate_source"] == "rest_api"

    df = process_directory(in_dir, out_dir, target_currency="INR", api_base_url=mock_api_url)
    assert len(df) == 1
    assert (out_dir / "normalized_invoices.json").exists()
    assert (out_dir / "invoice_summary.csv").exists()
