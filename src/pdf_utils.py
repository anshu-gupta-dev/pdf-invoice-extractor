"""Utilities for extracting text from PDFs and creating valid test PDFs."""

from pathlib import Path
from typing import List
import zlib

from pypdf import PdfReader


class PDFExtractionError(Exception):
    """Raised when a PDF file cannot be read or contains no extractable text."""


def extract_text_from_pdf(pdf_path: str | Path) -> str:
    """Extract text from all pages of a PDF file using pypdf.

    Raises:
        FileNotFoundError: If the PDF path does not exist.
        PDFExtractionError: If the file is unreadable, corrupted, or has no text.
    """
    path = Path(pdf_path)
    if not path.exists():
        raise FileNotFoundError(f"PDF file not found: {path}")
    if not path.is_file():
        raise PDFExtractionError(f"Path is not a file: {path}")

    try:
        reader = PdfReader(str(path))
    except Exception as exc:
        raise PDFExtractionError(f"Failed to open PDF '{path.name}': {exc}") from exc

    if len(reader.pages) == 0:
        raise PDFExtractionError(f"PDF '{path.name}' contains zero pages.")

    pages_text: List[str] = []
    for idx, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception as exc:
            raise PDFExtractionError(
                f"Failed to extract text from page {idx} of '{path.name}': {exc}"
            ) from exc
        if text.strip():
            pages_text.append(text.strip())

    combined = "\n".join(pages_text).strip()
    if not combined:
        raise PDFExtractionError(
            f"PDF '{path.name}' has no extractable text (possibly scanned image)."
        )
    return combined


def _escape_pdf_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def create_text_pdf(lines: List[str], output_path: str | Path) -> Path:
    """Create a valid single-page PDF containing the given lines of text.

    Useful for generating reproducible sample documents and test fixtures
    without external binary dependencies.
    """
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    commands = ["BT", "/F1 11 Tf", "50 760 Td", "15 TL"]
    for i, line in enumerate(lines):
        escaped = _escape_pdf_text(line)
        if i == 0:
            commands.append(f"({escaped}) Tj")
        else:
            commands.append(f"T* ({escaped}) Tj")
    commands.append("ET")
    stream_bytes = "\n".join(commands).encode("latin-1", errors="replace")
    compressed = zlib.compress(stream_bytes)

    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n"
        ),
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        (
            f"5 0 obj\n<< /Length {len(compressed)} /Filter /FlateDecode >>\nstream\n".encode(
                "ascii"
            )
            + compressed
            + b"\nendstream\nendobj\n"
        ),
    ]

    header = b"%PDF-1.4\n"
    offsets = [0]
    body = bytearray(header)
    for obj in objects:
        offsets.append(len(body))
        body.extend(obj)

    xref_pos = len(body)
    xref = [f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii")]
    for offset in offsets[1:]:
        xref.append(f"{offset:010d} 00000 n \n".encode("ascii"))

    trailer = (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_pos}\n%%EOF\n"
    ).encode("ascii")

    body.extend(b"".join(xref))
    body.extend(trailer)
    out.write_bytes(bytes(body))
    return out
