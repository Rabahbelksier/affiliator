"""Template-driven AliExpress product-data requirements."""

from __future__ import annotations

import re
from dataclasses import dataclass


OFFER_KEYS = (
    "coin_link",
    "direct_link",
    "super_link",
    "big_save_link",
    "limited_link",
    "potential_link",
    "bundle_direct_link",
    "bundle_page_link",
)

_PRICE_FIELDS = {
    "sale_price",
    "app_sale_price",
    "target_sale_price",
    "target_sale_price_currency",
}
_ORIGINAL_PRICE_FIELDS = {
    "original_price",
    "target_original_price",
    "target_original_price_currency",
}
_SHIPPING_FIELDS = {"sku_id", "target_sale_price", "tax_rate"}

_PLACEHOLDER_FIELDS = {
    "title": {"product_title"},
    "titel": {"product_title"},
    "price": _PRICE_FIELDS,
    "current_price": _PRICE_FIELDS,
    "originalprice": _ORIGINAL_PRICE_FIELDS,
    "original_price": _ORIGINAL_PRICE_FIELDS,
    "finalprice": _PRICE_FIELDS | _SHIPPING_FIELDS,
    "final_price": _PRICE_FIELDS | _SHIPPING_FIELDS,
    "discount": {"discount"},
    "storename": {"shop_name"},
    "store_name": {"shop_name"},
    "evaluaterate": {"evaluate_rate"},
    "shopurl": {"shop_url"},
    "orders": {"lastest_volume"},
    "commission_rate": {"commission_rate"},
    "commission_cashback": _PRICE_FIELDS | {"commission_rate"},
    "category_name": {"first_level_category_name"},
    "first_level_category_name": {"second_level_category_name"},
    "second_level_category_name": {"second_level_category_name"},
    "shipping_fees": _SHIPPING_FIELDS,
}

_OFFER_PLACEHOLDER_KEYS = {
    key: key for key in OFFER_KEYS
}

_PLACEHOLDER_RESULT_KEYS = {
    "title": {"title"},
    "titel": {"title"},
    "price": {"price"},
    "current_price": {"current_price", "price"},
    "originalprice": {"original_price"},
    "original_price": {"original_price"},
    "finalprice": {
        "final_price",
        "price",
        "shipping_fees",
        "coupon_value",
        "promo_codes",
        "coupons_summary",
    },
    "final_price": {
        "final_price",
        "price",
        "shipping_fees",
        "coupon_value",
        "promo_codes",
        "coupons_summary",
    },
    "discount": {"discount"},
    "couponvalue": {"coupon_value"},
    "coupon_value": {"coupon_value"},
    "seller_coupon": {"seller_coupon"},
    "observation": {"observation"},
    "storename": {"store_name"},
    "store_name": {"store_name"},
    "evaluaterate": {"evaluate_rate"},
    "shopurl": {"shop_url", "affiliate_store_url"},
    "orders": {"orders"},
    "commission_rate": {"commission_rate"},
    "commission_cashback": {"commission_cashback"},
    "category_name": {"category_name"},
    "first_level_category_name": {"first_level_category_name"},
    "second_level_category_name": {"second_level_category_name"},
    "shipping_fees": {"shipping_fees", "price"},
    "coupons_summary": {"coupons_summary"},
    "link_offer": {"link_offer", "buy_now_url"},
}

for _index in range(1, 4):
    _PLACEHOLDER_RESULT_KEYS[f"cod_{_index}"] = {"promo_codes"}
    _PLACEHOLDER_RESULT_KEYS[f"code_{_index}"] = {"promo_codes"}


@dataclass(frozen=True)
class ProductTemplateRequirements:
    api_fields: frozenset[str]
    offer_keys: frozenset[str]
    needs_shipping_fee: bool
    needs_product_link: bool


def template_placeholders(template: str | None) -> set[str]:
    return {
        match.casefold()
        for match in re.findall(r"\{([A-Za-z0-9_]+)\}", template or "")
    }


def product_template_requirements(
    template: str | None,
    *,
    include_product_image: bool = False,
) -> ProductTemplateRequirements:
    placeholders = template_placeholders(template)
    fields: set[str] = set()
    offer_keys: set[str] = set()

    for placeholder in placeholders:
        fields.update(_PLACEHOLDER_FIELDS.get(placeholder, set()))
        offer_key = _OFFER_PLACEHOLDER_KEYS.get(placeholder)
        if offer_key:
            offer_keys.add(offer_key)

    if "offers" in placeholders:
        offer_keys.update(OFFER_KEYS)

    needs_shipping_fee = bool(
        {"shipping_fees", "finalprice", "final_price"} & placeholders
    )
    needs_product_link = "link_offer" in placeholders
    if include_product_image:
        fields.add("product_main_image_url")

    return ProductTemplateRequirements(
        api_fields=frozenset(fields),
        offer_keys=frozenset(offer_keys),
        needs_shipping_fee=needs_shipping_fee,
        needs_product_link=needs_product_link,
    )


def result_keys_for_template(template: str | None) -> set[str]:
    placeholders = template_placeholders(template)
    result_keys: set[str] = set()
    for placeholder in placeholders:
        result_keys.update(_PLACEHOLDER_RESULT_KEYS.get(placeholder, set()))
    if "offers" in placeholders or any(
        placeholder in _OFFER_PLACEHOLDER_KEYS for placeholder in placeholders
    ):
        result_keys.add("offers")
    return result_keys
