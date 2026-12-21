"""Currency parsing helpers for values stored as numeric or decorated text."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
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
