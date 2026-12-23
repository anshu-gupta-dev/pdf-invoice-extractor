"""REST API client for fetching currency conversion rates with strict status & JSON checks."""

from typing import Optional
import requests


class CurrencyAPIError(Exception):
    """Raised when the REST API returns an error status or invalid JSON payload."""


def fetch_exchange_rate(
    base_currency: str,
    target_currency: str = "INR",
    api_base_url: str = "https://open.er-api.com/v6/latest",
    timeout: float = 5.0,
) -> float:
    """Call a REST API, verify HTTP 200 status, and extract the target rate from JSON."""
    base = (base_currency or "").strip().upper()
    target = (target_currency or "").strip().upper()

    if len(base) != 3 or len(target) != 3:
        raise ValueError(
            f"Currency codes must be 3 letters (got base='{base_currency}', target='{target_currency}')."
        )

    if base == target:
        return 1.0

    url = f"{api_base_url.rstrip('/')}/{base}"
    try:
        response = requests.get(url, timeout=timeout)
    except requests.RequestException as exc:
        raise CurrencyAPIError(f"Network error calling {url}: {exc}") from exc

    if response.status_code != 200:
        raise CurrencyAPIError(
            f"Currency API returned HTTP {response.status_code} for {url}"
        )

    try:
        payload = response.json()
    except ValueError as exc:
        raise CurrencyAPIError("Currency API response is not valid JSON.") from exc

    if not isinstance(payload, dict) or "rates" not in payload or not isinstance(payload["rates"], dict):
        raise CurrencyAPIError("JSON response missing expected 'rates' dictionary.")

    rate: Optional[float] = payload["rates"].get(target)
    if rate is None or not isinstance(rate, (int, float)) or rate <= 0:
        raise CurrencyAPIError(f"Target currency '{target}' missing or invalid in API response.")

    return float(rate)
