"""Parse structured invoice fields from raw extracted PDF text."""

from datetime import datetime
import re
from typing import Any, Dict, List, Optional


FIELD_PATTERNS = {
    "vendor": r"^Vendor:\s*(.+)$",
    "invoice_number": r"^Invoice\s*(?:Number|No|#):\s*(.+)$",
    "date": r"^Date:\s*(.+)$",
    "currency": r"^Currency:\s*([A-Za-z]{3})$",
    "subtotal": r"^Subtotal:\s*([0-9]+(?:\.[0-9]+)?)$",
    "tax": r"^Tax:\s*([0-9]+(?:\.[0-9]+)?)$",
    "total": r"^Total:\s*([0-9]+(?:\.[0-9]+)?)$",
}

LINE_ITEM_PATTERN = re.compile(
    r"^-\s*(?P<description>.+?)\s*\|\s*qty=(?P<qty>\d+)\s*\|\s*unit_price=(?P<unit_price>[0-9]+(?:\.[0-9]+)?)$"
)


def _safe_float(value: Optional[str]) -> Optional[float]:
    if value is None:
        return None
    try:
        return round(float(value.strip()), 2)
    except ValueError:
        return None


def _normalize_date(raw_date: Optional[str]) -> Optional[str]:
    if not raw_date:
        return None
    cleaned = raw_date.strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(cleaned, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def parse_invoice_text(text: str) -> Dict[str, Any]:
    """Parse invoice text into a normalized dictionary with validation warnings.

    Handles missing or malformed fields gracefully instead of crashing,
    and checks whether line items + tax match the stated invoice total.
    """
    if not isinstance(text, str) or not text.strip():
        return {
            "vendor": None,
            "invoice_number": None,
            "date": None,
            "currency": None,
            "line_items": [],
            "subtotal": None,
            "tax": 0.0,
            "total": None,
            "computed_total": None,
            "is_valid": False,
            "warnings": ["Input text is empty."],
        }

    warnings: List[str] = []
    extracted: Dict[str, Optional[str]] = {key: None for key in FIELD_PATTERNS}
    line_items: List[Dict[str, Any]] = []

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        item_match = LINE_ITEM_PATTERN.match(line)
        if item_match:
            qty = int(item_match.group("qty"))
            unit_price = round(float(item_match.group("unit_price")), 2)
            line_total = round(qty * unit_price, 2)
            line_items.append(
                {
                    "description": item_match.group("description").strip(),
                    "qty": qty,
                    "unit_price": unit_price,
                    "line_total": line_total,
                }
            )
            continue

        for field, pattern in FIELD_PATTERNS.items():
            match = re.match(pattern, line, flags=re.IGNORECASE)
            if match:
                extracted[field] = match.group(1).strip()
                break

    vendor = extracted["vendor"]
    if not vendor:
        warnings.append("Missing required field: vendor")

    invoice_number = extracted["invoice_number"]
    if not invoice_number:
        warnings.append("Missing required field: invoice_number")

    normalized_date = _normalize_date(extracted["date"])
    if extracted["date"] and normalized_date is None:
        warnings.append(f"Invalid date format: '{extracted['date']}'")
    elif normalized_date is None:
        warnings.append("Missing required field: date")

    currency = extracted["currency"].upper() if extracted["currency"] else None
    if not currency:
        warnings.append("Missing or invalid 3-letter currency code")

    subtotal = _safe_float(extracted["subtotal"])
    tax = _safe_float(extracted["tax"])
    if tax is None:
        tax = 0.0
    total = _safe_float(extracted["total"])

    if not line_items:
        warnings.append("No line items found")

    items_sum = round(sum(item["line_total"] for item in line_items), 2) if line_items else None
    if subtotal is not None and items_sum is not None and abs(subtotal - items_sum) > 0.01:
        warnings.append(
            f"Subtotal mismatch: stated {subtotal:.2f} vs line items sum {items_sum:.2f}"
        )

    effective_subtotal = subtotal if subtotal is not None else items_sum
    computed_total = (
        round(effective_subtotal + tax, 2) if effective_subtotal is not None else None
    )

    if total is None:
        warnings.append("Missing required field: total")
    elif computed_total is not None and abs(total - computed_total) > 0.01:
        warnings.append(
            f"Total mismatch: stated {total:.2f} vs computed {computed_total:.2f}"
        )

    return {
        "vendor": vendor,
        "invoice_number": invoice_number,
        "date": normalized_date,
        "currency": currency,
        "line_items": line_items,
        "subtotal": subtotal,
        "tax": tax,
        "total": total,
        "computed_total": computed_total,
        "is_valid": len(warnings) == 0,
        "warnings": warnings,
    }
