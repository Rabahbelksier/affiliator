"""Authoritative coupon selection and pricing logic.

Ported verbatim from the authoritative application reference:
offresupdate/server/coupon-matching.ts (findBestCouponWithCodeFallback).
Used identically by BOTH the Expo application and all Telegram bots.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional


@dataclass
class BestCouponMatch:
    value: float
    threshold: float
    currency: str
    codes: List[str]
    raw_value: str

    def format_value(self, fallback_currency: str = "$") -> str:
        curr = self.currency or fallback_currency
        num_str = f"{self.value:g}"
        return f"{num_str} {curr}".strip() if curr else num_str


def parse_numeric_price(raw_price: Any) -> Optional[float]:
    """Extract a numeric float price from strings like '25.62 USD', '$25.62', or numbers."""
    if raw_price is None:
        return None
    if isinstance(raw_price, (int, float)):
        val = float(raw_price)
        return val if math.isfinite(val) else None
    text = str(raw_price).strip()
    if not text or text.upper().startswith("N/A"):
        return None
    cleaned = re.sub(r"[^0-9.]", "", text.replace(",", "."))
    if not cleaned:
        return None
    try:
        val = float(cleaned)
        return val if math.isfinite(val) else None
    except ValueError:
        return None


def extract_currency_symbol(raw_price: Optional[str], default: str = "USD") -> str:
    if not raw_price:
        return default
    sym = re.sub(r"[\d.,\s]", "", str(raw_price)).strip()
    return sym or default


def get_coupon_codes(row: Dict[str, Any]) -> List[str]:
    """Extract up to 3 non-empty promotional codes from code_1, code_2, code_3."""
    codes: List[str] = []
    for key in ("code_1", "code_2", "code_3"):
        val = row.get(key)
        if isinstance(val, str) and val.strip():
            codes.append(val.strip())
    return codes[:3]


def parse_code_value(raw_value: str) -> Optional[tuple[float, float, str]]:
    """Parse a code_value string like '8/60$' into (discount_value, threshold, currency)."""
    if not isinstance(raw_value, str) or not raw_value.strip():
        return None
    parts = raw_value.split("/")
    if len(parts) < 2:
        return None
    val = parse_numeric_price(parts[0])
    threshold = parse_numeric_price(parts[1])
    if val is None or threshold is None:
        return None
    currency = re.sub(r"[\d.,\s/]", "", raw_value).strip()
    return val, threshold, currency


def find_best_coupon_with_code_fallback(
    rows: Iterable[Dict[str, Any]],
    current_price: Optional[float],
) -> Optional[BestCouponMatch]:
    """Select the best qualifying coupon matching offresupdate's exact rules:

    1. Parse discount value & minimum threshold from code_value (e.g. '8/60$').
    2. Eligible only when threshold <= current_price.
    3. Choose the highest eligible threshold.
    4. Prefer a qualifying coupon row that contains promotional codes (code_1..code_3).
    5. If no qualifying row has codes, fall back to the highest eligible value-only row.
    """
    if current_price is None or not math.isfinite(current_price):
        return None

    best_eligible: Optional[BestCouponMatch] = None
    best_with_codes: Optional[BestCouponMatch] = None

    for row in rows:
        if not isinstance(row, dict):
            continue
        raw_value = row.get("code_value")
        if not isinstance(raw_value, str) or not raw_value.strip():
            continue
        parsed = parse_code_value(raw_value)
        if parsed is None:
            continue
        discount_val, threshold, currency = parsed
        if threshold > current_price:
            continue

        codes = get_coupon_codes(row)
        match = BestCouponMatch(
            value=discount_val,
            threshold=threshold,
            currency=currency,
            codes=codes,
            raw_value=raw_value.strip(),
        )

        if best_eligible is None or threshold > best_eligible.threshold:
            best_eligible = match

        if codes and (best_with_codes is None or threshold > best_with_codes.threshold):
            best_with_codes = match

    return best_with_codes if best_with_codes is not None else best_eligible


def calculate_final_price(
    display_price: str,
    best_coupon: Optional[BestCouponMatch],
    seller_coupon: Optional[str] = None,
) -> str:
    """Calculate final price after eligible global coupon (and seller_coupon on Offer Details ONLY)."""
    price_num = parse_numeric_price(display_price)
    if price_num is None:
        return "N/A"
    discount_total = 0.0
    if best_coupon is not None:
        discount_total += best_coupon.value
    if seller_coupon:
        seller_num = parse_numeric_price(seller_coupon)
        if seller_num is not None and seller_num > 0:
            discount_total += seller_num

    final_num = max(0.0, price_num - discount_total)
    currency = extract_currency_symbol(display_price, default="USD")
    return f"{final_num:.2f} {currency}".strip()


def add_shipping_fee_to_final_price(final_price: str, shipping_fee: Optional[str]) -> str:
    """Add shipping after coupon calculation, only when both amounts use the same currency."""
    final_amount = parse_numeric_price(final_price)
    shipping_amount = parse_numeric_price(shipping_fee)
    if final_amount is None or shipping_amount is None or shipping_amount <= 0:
        return final_price or "N/A"

    currency_aliases = {
        "$": "USD",
        "US$": "USD",
        "€": "EUR",
        "£": "GBP",
        "¥": "JPY",
    }
    final_currency = extract_currency_symbol(final_price, default="USD").upper()
    shipping_currency = extract_currency_symbol(
        shipping_fee, default=final_currency
    ).upper()
    final_currency = currency_aliases.get(final_currency, final_currency)
    shipping_currency = currency_aliases.get(shipping_currency, shipping_currency)
    if final_currency != shipping_currency:
        return final_price

    display_currency = extract_currency_symbol(final_price, default="USD")
    return f"{final_amount + shipping_amount:.2f} {display_currency}".strip()
