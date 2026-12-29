"""Shared message template renderer for Telegram bots and Expo app share/copy actions.

Supports all marketer-configured templates:
- modirateur.design_text_offer_ar / design_text_offer_en (shared by Telegram Top Offers & App Offer Details)
- design_bot.message_offers (Telegram product-link responses, selected by language row)
- design_bot.message_start (Telegram start welcome message, selected by language row)
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional


DEFAULT_OFFER_TEMPLATE_AR = """🔥 {title}

💰 السعر الحالي: {price}
🏷️ السعر الأصلي: {originalPrice}
✅ السعر النهائي: {finalPrice}
🚚 رسوم الشحن: {shipping_fees}

🎁 نسبة التخفيض: {discount}
🎟️ قيمة أفضل كوبون: {couponValue}
🔑 رموز الخصم: {cod_1} {cod_2} {cod_3}
🏷️ قسيمة البائع: {seller_coupon}

📦 عدد الطلبات: {orders}
📝 ملاحظة: {observation}

🏪 معلومات المتجر
🏠 اسم المتجر: {store_name}
⭐️ تقييم المتجر: {evaluateRate}
🔗 رابط المتجر: {shopUrl}

🗂️ الفئة الرئيسية: {category_name}
📂 الفئة الفرعية: {first_level_category_name}


🛒 رابط الشراء:
{link_offer}"""

DEFAULT_OFFER_TEMPLATE_EN = """🔥 {title}

💰 Current price: {price}
🏷️ Original price: {originalPrice}
✅ Final price: {finalPrice}
🚚 Shipping fee: {shipping_fees}

🎁 Discount: {discount}
🎟️ Best coupon value: {couponValue}
🔑 Promo codes: {cod_1} {cod_2} {cod_3}
🏷️ Seller coupon: {seller_coupon}

📦 Orders: {orders}
📝 Note: {observation}

🏪 Store information
🏠 Store name: {store_name}
⭐️ Store rating: {evaluateRate}
🔗 Store link: {shopUrl}

🗂️ Main category: {category_name}
📂 Subcategory: {first_level_category_name}
🛒 Buy now:
{link_offer}"""

DEFAULT_BOT_WELCOME_AR = "👋 مرحباً بك! أرسل أي رابط منتج من AliExpress للحصول على أفضل العروض وأكواد الخصم."
DEFAULT_BOT_WELCOME_EN = "👋 Welcome! Send any AliExpress product link to get the best deals and promo codes."

DEFAULT_BOT_INVALID_INPUT_AR = "⚠️ من فضلك قم بإرسال روابط منتجات Aliexpress فقط"
DEFAULT_BOT_INVALID_INPUT_EN = "⚠️ Please send AliExpress product links only."
DEFAULT_BOT_SEARCHING_OFFERS_AR = "⏳ جاري البحث عن العروض"
DEFAULT_BOT_SEARCHING_OFFERS_EN = "⏳ Searching for offers..."
DEFAULT_BOT_INVALID_PRODUCT_LINK_AR = "❌ انسخ رابط المنتج من تطبيق aliexpress او الموقع وأعد ارساله"
DEFAULT_BOT_INVALID_PRODUCT_LINK_EN = "❌ Copy the product link from the AliExpress app or website and send it again."
DEFAULT_BOT_PRODUCT_ERROR_AR = "❌ حدث خطأ أثناء معالجة طلبك، حاول مرة أخرى."
DEFAULT_BOT_PRODUCT_ERROR_EN = "❌ An error occurred while processing your request. Please try again."

DEFAULT_PRODUCT_BOT_TEMPLATE_AR = """📦 تخفيض على:
{title}

🔗 روابط العروض:
💥 العرض في صفحة العملات:
{coin_link}

💥 رابط مباشر للمنتج:
{direct_link}

💥 عرض السوبر ديلز:
{super_link}

💥 عرض البيق سايف:
{big_save_link}

💥 العرض المحدود:
{limited_link}

💥 خصم محتمل:
{potential_link}

💥 عرض الباندل:
{bundle_direct_link}

💥 العرض في صفحة الباندل:
{bundle_page_link}"""

DEFAULT_PRODUCT_BOT_TEMPLATE_EN = """📦 Deal on:
{title}

🔗 Offer links:
💥 Coin Page Offer:
{coin_link}

💥 Direct Product Link:
{direct_link}

💥 Super Deals:
{super_link}

💥 Big Save Discount:
{big_save_link}

💥 Limited Discount:
{limited_link}

💥 Potential Discount:
{potential_link}

💥 Bundle Direct:
{bundle_direct_link}

💥 Bundle Deals Page:
{bundle_page_link}"""

DEFAULT_PRODUCT_DETAILS_BUTTON_NAME_AR = "تفاصيل المنتج كاملة"
DEFAULT_PRODUCT_DETAILS_BUTTON_NAME_EN = "Complete Product Details"

PREVIOUS_DEFAULT_PRODUCT_DETAILS_BUTTON_AR = """💰 السعر الحالي: {price}
🏷️ السعر الأصلي: {originalPrice}
✅ السعر النهائي: {finalPrice}
🚚 رسوم الشحن: {shipping_fees}

🎁 نسبة التخفيض: {discount}
📊 عدد الطلبات: {orders}
🎟️ أكواد الخصم ({couponValue}): {cod_1} {cod_2} {cod_3}

🏪 معلومات المتجر
🏠 اسم المتجر: {store_name}
⭐️ تقييم المتجر: {evaluateRate}
🔗 رابط المتجر: {shopUrl}

📂 معلومات إضافية:
   • الفئة الرئيسية: {category_name}
   • الفئة الفرعية: {first_level_category_name}"""

PREVIOUS_DEFAULT_PRODUCT_DETAILS_BUTTON_EN = """💰 Current price: {price}
🏷️ Original price: {originalPrice}
✅ Final price: {finalPrice}
🚚 Shipping fee: {shipping_fees}

🎁 Discount: {discount}
📊 Orders: {orders}
🎟️ Promo codes ({couponValue}): {cod_1} {cod_2} {cod_3}

🏪 Store information
🏠 Store name: {store_name}
⭐️ Store rating: {evaluateRate}
🔗 Store link: {shopUrl}

📂 Additional information:
   • Main category: {category_name}
   • Subcategory: {first_level_category_name}"""

DEFAULT_PRODUCT_DETAILS_BUTTON_AR = """💰 السعر الحالي: {price}
🏷️ السعر الأصلي: {originalPrice}
✅ السعر النهائي: {finalPrice}
🚚 رسوم الشحن: {shipping_fees}

🎁 نسبة التخفيض: {discount}
📊 عدد الطلبات: {orders}
🎟️ أكواد الخصم ({couponValue}): {cod_1} {cod_2} {cod_3}

🏪 معلومات المتجر
🏠 اسم المتجر: {store_name}
⭐️ تقييم المتجر: {evaluateRate}
🔗 رابط المتجر: {shopUrl}

📂 معلومات إضافية:
   • الفئة الرئيسية: {category_name}
   • الفئة الفرعية: {first_level_category_name}"""

DEFAULT_PRODUCT_DETAILS_BUTTON_EN = """💰 Current price: {price}
🏷️ Original price: {originalPrice}
✅ Final price: {finalPrice}
🚚 Shipping fee: {shipping_fees}

🎁 Discount: {discount}
📊 Orders: {orders}
🎟️ Promo codes ({couponValue}): {cod_1} {cod_2} {cod_3}

🏪 Store information
🏠 Store name: {store_name}
⭐️ Store rating: {evaluateRate}
🔗 Store link: {shopUrl}

📂 Additional information:
   • Main category: {category_name}
   • Subcategory: {first_level_category_name}"""


def format_offers_block(offers: List[Dict[str, Any]], lang: str = "ar") -> str:
    is_ar = (lang or "ar").lower() == "ar"
    lines: List[str] = []
    for item in offers:
        label = item.get("name_ar") if is_ar else item.get("name_en")
        link = item.get("link") or ""
        if label and link:
            lines.append(f"💥 {label}:\n{link}")
    return "\n\n".join(lines)


def render_template(
    template: Optional[str],
    context: Dict[str, Any],
    fallback_template: str,
) -> str:
    """Replace supported {placeholder} tokens cleanly without crashing on unknown braces."""
    text = (template or "").strip() or fallback_template

    offers_list = context.get("offers") or []
    lang = context.get("language", "ar")
    offers_by_key = {
        o.get("key"): o.get("link", "")
        for o in offers_list
        if isinstance(o, dict) and o.get("key")
    }
    promo_codes = context.get("promo_codes") or []

    replacements: Dict[str, str] = {
        "{title}": str(context.get("title") or ""),
        "{titel}": str(context.get("title") or ""),
        "{price}": str(context.get("price") or context.get("current_price") or "N/A"),
        "{current_price}": str(context.get("current_price") or context.get("price") or "N/A"),
        "{originalPrice}": str(context.get("original_price") or "N/A"),
        "{original_price}": str(context.get("original_price") or "N/A"),
        "{finalPrice}": str(context.get("final_price") or context.get("price") or "N/A"),
        "{final_price}": str(context.get("final_price") or context.get("price") or "N/A"),
        "{discount}": str(context.get("discount") or ""),
        "{couponValue}": str(context.get("coupon_value") or ""),
        "{coupon_value}": str(context.get("coupon_value") or ""),
        "{seller_coupon}": str(context.get("seller_coupon") or ""),
        "{Seller_coupon}": str(context.get("seller_coupon") or ""),
        "{observation}": str(context.get("observation") or ""),
        "{storeName}": str(context.get("store_name") or ""),
        "{store_name}": str(context.get("store_name") or ""),
        "{evaluateRate}": str(context.get("evaluate_rate") or ""),
        "{shopUrl}": str(context.get("affiliate_store_url") or context.get("shop_url") or ""),
        "{orders}": str(context.get("orders") or ""),
        "{commission_rate}": str(context.get("commission_rate") or ""),
        "{category_name}": str(context.get("category_name") or ""),
        "{first_level_category_name}": str(
            context.get("first_level_category_name") or context.get("category_name") or ""
        ),
        "{second_level_category_name}": str(
            context.get("second_level_category_name")
            or context.get("first_level_category_name")
            or context.get("category_name")
            or ""
        ),
        "{shipping_fees}": str(context.get("shipping_fees") or ""),
        "{cod_1}": str(promo_codes[0] if len(promo_codes) > 0 else ""),
        "{cod_2}": str(promo_codes[1] if len(promo_codes) > 1 else ""),
        "{cod_3}": str(promo_codes[2] if len(promo_codes) > 2 else ""),
        "{code_1}": str(promo_codes[0] if len(promo_codes) > 0 else ""),
        "{code_2}": str(promo_codes[1] if len(promo_codes) > 1 else ""),
        "{code_3}": str(promo_codes[2] if len(promo_codes) > 2 else ""),
        "{coupons_summary}": str(context.get("coupons_summary") or ""),
        "{link_offer}": str(context.get("buy_now_url") or context.get("link_offer") or ""),
        "{offers}": format_offers_block(offers_list, lang=lang),
        "{coin_link}": offers_by_key.get("coin_link", ""),
        "{direct_link}": offers_by_key.get("direct_link", ""),
        "{super_link}": offers_by_key.get("super_link", ""),
        "{big_save_link}": offers_by_key.get("big_save_link", ""),
        "{limited_link}": offers_by_key.get("limited_link", ""),
        "{potential_link}": offers_by_key.get("potential_link", ""),
        "{bundle_direct_link}": offers_by_key.get("bundle_direct_link", ""),
        "{bundle_page_link}": offers_by_key.get("bundle_page_link", ""),
    }
    if "commission_cashback" in context:
        replacements["{commission_cashback}"] = str(
            context.get("commission_cashback") or ""
        )

    result = text
    for placeholder, val in replacements.items():
        if placeholder in result:
            result = result.replace(placeholder, val)

    # Clean up empty lines caused by optional blank placeholders
    cleaned_lines = [line.rstrip() for line in result.splitlines()]
    return "\n".join(cleaned_lines).strip()
