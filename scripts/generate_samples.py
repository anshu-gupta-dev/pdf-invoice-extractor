"""Generate sample PDF invoices in sample_data/ for local runs and demos."""

from pathlib import Path
from src.pdf_utils import create_text_pdf


def generate_samples(base_dir: Path | None = None) -> None:
    out_dir = (base_dir or Path(__file__).resolve().parent.parent) / "sample_data"
    out_dir.mkdir(parents=True, exist_ok=True)

    create_text_pdf(
        [
            "Vendor: CloudScale India Pvt Ltd",
            "Invoice Number: INV-2026-101",
            "Date: 2026-12-18",
            "Currency: INR",
            "- Document OCR API Tier | qty=2 | unit_price=4500.00",
            "- Vector Storage Add-on | qty=1 | unit_price=3000.00",
            "Subtotal: 12000.00",
            "Tax: 2160.00",
            "Total: 14160.00",
        ],
        out_dir / "invoice_inr_valid.pdf",
    )

    create_text_pdf(
        [
            "Vendor: Northstar AI Tools Inc",
            "Invoice Number: INV-2026-204",
            "Date: 20/12/2026",
            "Currency: USD",
            "- LLM Evaluation Credits | qty=3 | unit_price=50.00",
            "- PDF Extraction Connector | qty=1 | unit_price=100.00",
            "Subtotal: 250.00",
            "Tax: 25.00",
            "Total: 275.00",
        ],
        out_dir / "invoice_usd_valid.pdf",
    )

    create_text_pdf(
        [
            "Vendor: BrokenFormat Labs",
            "Invoice Number: INV-2026-999",
            "Date: 2026-99-01",
            "Currency: USD",
            "- Data Labeling Batch | qty=2 | unit_price=40.00",
            "Subtotal: 80.00",
            "Tax: 8.00",
            "Total: 120.00",
        ],
        out_dir / "invoice_mismatch_edge_case.pdf",
    )


if __name__ == "__main__":
    generate_samples()
    print("Generated 3 sample PDF invoices in sample_data/")
