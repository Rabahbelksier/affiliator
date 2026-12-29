"""Currency parsing helpers for values stored as numeric or decorated text."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any


_NUMBER_PATTERN = re.compile(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)")


def parse_money(value: Any) -> Decimal:
    """Extract a decimal amount from values such as '$1.25' or '1.25 USD'."""
    if value is None:
        return Decimal("0")
    match = _NUMBER_PATTERN.search(str(value).strip().replace(",", ""))
    if not match:
        return Decimal("0")
    try:
        amount = Decimal(match.group(0))
        return amount if amount.is_finite() else Decimal("0")
    except InvalidOperation:
        return Decimal("0")


def calculate_commission_cashback(
    price: Any,
    commission_rate: Any,
    cashback_rate: Any,
) -> str:
    """Calculate the marketer cashback amount and retain the product-price currency."""
    price_text = str(price if price is not None else "").strip()
    numeric_price = _parse_decimal_value(price_text)
    numeric_commission = _parse_decimal_value(commission_rate)
    numeric_cashback = _parse_decimal_value(cashback_rate)
    if (
        numeric_price is None
        or numeric_commission is None
        or numeric_cashback is None
        or numeric_price < 0
        or numeric_commission < 0
        or numeric_cashback < 0
    ):
        return ""

    amount = (
        numeric_price * numeric_commission * numeric_cashback / Decimal("10000")
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    normalized_price = price_text.replace(",", "")
    match = _NUMBER_PATTERN.search(normalized_price)
    if not match:
        return ""
    return (
        f"{normalized_price[:match.start()]}"
        f"{amount:.2f}"
        f"{normalized_price[match.end():]}"
    )


def _parse_decimal_value(value: Any) -> Decimal | None:
    if value is None:
        return None
    match = _NUMBER_PATTERN.search(str(value).strip().replace(",", ""))
    if not match:
        return None
    try:
        number = Decimal(match.group(0))
        return number if number.is_finite() else None
    except InvalidOperation:
        return None
