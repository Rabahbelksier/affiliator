-- Upgrade only the exact previous built-in templates; preserve marketer-customized text.
UPDATE "modirateur"
SET "design_text_offer_ar" = $new_ar$🔥 {title}

💰 السعر الحالي: {price}
🏷️ السعر الأصلي: {originalPrice}
✅ السعر النهائي: {finalPrice}
🎁 نسبة التخفيض: {discount}
🎟️ قيمة أفضل كوبون: {couponValue}
🔑 رموز الخصم: {cod_1} {cod_2} {cod_3}
🏷️ قسيمة البائع: {seller_coupon}

📦 عدد الطلبات: {orders}
💸 نسبة العمولة: {commission_rate}
🚚 رسوم الشحن: {shipping_fees}
📝 ملاحظة: {observation}

🏪 معلومات المتجر
🏠 اسم المتجر: {store_name}
⭐️ تقييم المتجر: {evaluateRate}
🔗 رابط المتجر: {shopUrl}

📂 الفئة الرئيسية: {category_name}

🛒 رابط الشراء:
{link_offer}$new_ar$
WHERE "design_text_offer_ar" = $old_ar$🔥 {title}

💰 السعر الحالي: {price}
✅ السعر النهائي: {finalPrice}
🏷️ قسيمة البائع: {seller_coupon}
🎟️ كود الخصم ({couponValue}): {cod_1} {cod_2} {cod_3}
📝 {observation}

🛒 رابط الشراء:
{link_offer}$old_ar$;

UPDATE "modirateur"
SET "design_text_offer_en" = $new_en$🔥 {title}

💰 Current Price: {price}
🏷️ Original price: {originalPrice}
✅ Final price: {finalPrice}
🎁 Discount: {discount}
🎟️ Best coupon value: {couponValue}
🔑 Promo codes: {cod_1} {cod_2} {cod_3}
🏷️ Seller coupon: {seller_coupon}

📦 Orders: {orders}
💸 Commission rate: {commission_rate}
🚚 Shipping fees: {shipping_fees}
📝 Note: {observation}

🏪 Store information
🏠 Store name: {store_name}
⭐️ Store rating: {evaluateRate}
🔗 Store link: {shopUrl}

📂 Main category: {category_name}

🛒 Buy now:
{link_offer}$new_en$
WHERE "design_text_offer_en" = $old_en$🔥 {title}

💰 Current Price: {price}
✅ Final Price: {finalPrice}
🏷️ Seller Coupon: {seller_coupon}
🎟️ Promo Code ({couponValue}): {cod_1} {cod_2} {cod_3}
📝 {observation}

🛒 Buy Now:
{link_offer}$old_en$;
