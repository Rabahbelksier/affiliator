"""Country-derived AliExpress price currencies.

Currency is derived at request time from the selected country and is never
persisted separately.
"""

from __future__ import annotations

from typing import Optional


COUNTRY_CURRENCIES = {
    "DZ": "USD",
    "FR": "EUR",
    "ES": "EUR",
    "BR": "BRL",
    "SA": "SAR",
    "US": "USD",
}


def currency_for_country(country: Optional[str]) -> str:
    """Return the display/API currency for an ISO country code."""
    code = (country or "DZ").strip().upper()
    return COUNTRY_CURRENCIES.get(code, "USD")
