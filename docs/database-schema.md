# مخطط قاعدة بيانات المشروع

يوثق هذا الملف الجداول والأعمدة التي يتوقعها المشروع بحسب تعريف المخطط وترحيلات SQL الموجودة في `backend/`. أسماء الأعمدة مكتوبة كما تظهر في قاعدة البيانات، بما في ذلك الاختلافات الإملائية وحالة الأحرف.

> هذا توثيق للمخطط الذي يديره الكود، وليس فحصًا مباشرًا لقاعدة Supabase الحية. قد تحتوي قاعدة البيانات على أعمدة إضافية قديمة أو خاصة بالاستضافة.

## ملخص الجداول

| الجدول | الغرض |
|---|---|
| `modirateur` | حسابات المسوّقين وإعدادات الاشتراك والروابط والقوالب |
| `users_bot` | مستخدمو كل بوت وتفضيلاتهم وإحصاءات طلباتهم |
| `users_app` | تثبيتات التطبيق وتفضيلات المستخدم وإحصاءات الطلبات |
| `design_bot` | نصوص وأزرار البوت، مفصولة حسب اللغة |
| `design_app` | قوالب المشاركة وروابط التواصل للتطبيق |
| `coupons` | كوبونات المسوّقين وبلدان الشحن المشمولة |
| `offers_modinateur` | عروض المسوّق |
| `app_offer_favorites` | حالة تفضيل العرض لكل تثبيت تطبيق |

## `modirateur` — المسوّقون

| العمود | النوع | المفتاح / ملاحظات |
|---|---|---|
| `modirateur_id` | `TEXT` | المفتاح الأساسي |
| `utilisateur` | `TEXT` | الاسم المختصر المستخدم في رابط صفحة الهبوط |
| `user_name` | `TEXT` | اسم المسوّق |
| `email` | `TEXT` | البريد الإلكتروني |
| `password` | `TEXT` | كلمة المرور المخزنة وفق آلية المشروع |
| `telegram_teken` | `TEXT` | اسم العمود محفوظ بهذا الإملاء |
| `app_key` | `TEXT` |  |
| `app_secret` | `TEXT` |  |
| `bot_traking_id` | `TEXT` | اسم العمود محفوظ بهذا الإملاء |
| `app_traking_id` | `TEXT` | اسم العمود محفوظ بهذا الإملاء |
| `subscription_bot` | `TIMESTAMPTZ` | انتهاء اشتراك البوت |
| `subscription_app` | `TIMESTAMPTZ` | انتهاء اشتراك التطبيق |
| `link_app` | `TEXT` | رابط تحميل التطبيق |
| `link_app_web` | `TEXT` | رابط نسخة الويب |
| `version` | `TEXT` | إصدار التطبيق المطلوب |
| `text_version_ar` | `TEXT` | نص إشعار الإصدار بالعربية |
| `text_version_en` | `TEXT` | نص إشعار الإصدار بالإنجليزية |
| `link_page` | `TEXT` | رابط زر التحديث أو رابط صفحة المسوّق |
| `design_text_offer_ar` | `TEXT` | قالب تفاصيل العرض بالعربية |
| `design_text_offer_en` | `TEXT` | قالب تفاصيل العرض بالإنجليزية |

## `users_bot` — مستخدمو البوت

| العمود | النوع | المفتاح / ملاحظات |
|---|---|---|
| `modirateur_id` | `TEXT NOT NULL` | جزء من المفتاح الأساسي |
| `user_id` | `TEXT NOT NULL` | جزء من المفتاح الأساسي |
| `user_name` | `TEXT` |  |
| `language` | `TEXT` |  |
| `country` | `TEXT` | بلد الشحن |
| `request_today` | `INTEGER NOT NULL DEFAULT 0` | عداد الطلبات |
| `request_lastday` | `INTEGER NOT NULL DEFAULT 0` | عداد الطلبات |
| `request_thismonth` | `INTEGER NOT NULL DEFAULT 0` | عداد الطلبات |
| `requests_lastmonth` | `INTEGER NOT NULL DEFAULT 0` | عداد الطلبات |

المفتاح الأساسي: (`modirateur_id`, `user_id`).

## `users_app` — مستخدمو التطبيق

| العمود | النوع | المفتاح / ملاحظات |
|---|---|---|
| `modirateur_id` | `TEXT NOT NULL` |  |
| `android_id` | `TEXT` | مع `modirateur_id` ضمن فهرس فريد |
| `user_name` | `TEXT` |  |
| `language` | `TEXT` |  |
| `country` | `TEXT` | بلد الشحن |
| `request_today` | `INTEGER NOT NULL DEFAULT 0` | عداد الطلبات |
| `request_lastday` | `INTEGER NOT NULL DEFAULT 0` | عداد الطلبات |
| `request_thismonth` | `INTEGER NOT NULL DEFAULT 0` | عداد الطلبات |
| `requests_lastmonth` | `INTEGER NOT NULL DEFAULT 0` | عداد الطلبات |

يوجد فهرس فريد على (`modirateur_id`, `android_id`) لتمييز تثبيت التطبيق لكل مسوّق.

## `design_bot` — إعدادات البوت حسب اللغة

| العمود أو المجموعة | النوع | المفتاح / ملاحظات |
|---|---|---|
| `modirateur_id` | `TEXT NOT NULL` | جزء من المفتاح الأساسي |
| `language` | `TEXT NOT NULL` | جزء من المفتاح الأساسي؛ `ar` أو `en` |
| `message_start` | `TEXT` | رسالة الترحيب |
| `message_offers` | `TEXT` | قالب رد رابط المنتج |
| `message_invalid_input` | `TEXT` | رد الرابط الذي ليس من AliExpress |
| `message_searching_offers` | `TEXT` | رسالة البحث عن العروض |
| `message_invalid_product_link` | `TEXT` | رد رابط المنتج غير الصالح |
| `message_product_error` | `TEXT` | رد تعذر معالجة المنتج |
| `name_button_1` … `name_button_5` | `TEXT` | أسماء أزرار تفاصيل المنتج |
| `message_button_1` … `message_button_5` | `TEXT` | محتوى أزرار تفاصيل المنتج |
| `img_button_1` … `img_button_5` | `TEXT` | صور أزرار تفاصيل المنتج |
| `name_button_markup_1` … `name_button_markup_3` | `TEXT` | أسماء أزرار لوحة الرد |
| `message_button_markup_1` … `message_button_markup_3` | `TEXT` | محتوى أزرار لوحة الرد |
| `img_button_markup_1` … `img_button_markup_3` | `TEXT` | صور أزرار لوحة الرد |

المفتاح الأساسي المركب: (`modirateur_id`, `language`). حقول الأزرار ذات الأرقام تمثل أعمدة منفصلة لكل رقم.

## `design_app` — إعدادات التطبيق

| العمود | النوع | المفتاح / ملاحظات |
|---|---|---|
| `modirateur_id` | `TEXT` | المفتاح الأساسي |
| `sharing_ar` | `TEXT` | قالب المشاركة بالعربية |
| `sharing_en` | `TEXT` | قالب المشاركة بالإنجليزية |
| `telegram_link` | `TEXT` | رابط حساب أو قناة Telegram |
| `facebook_link` | `TEXT` | رابط Facebook |
| `instagram_link` | `TEXT` | رابط Instagram |
| `bot_link` | `TEXT` | رابط البوت |

## `coupons` — الكوبونات

| العمود | النوع | المفتاح / ملاحظات |
|---|---|---|
| `modirateur_id` | `TEXT NOT NULL` | مالك الكوبون |
| `country` | `TEXT NOT NULL DEFAULT ''` | بلد الشحن |
| `code_value` | `TEXT NOT NULL` | قيمة الكوبون والحد الأدنى عند الاقتضاء |
| `code_1` | `TEXT` | رمز ترويجي |
| `code_2` | `TEXT` | رمز ترويجي |
| `code_3` | `TEXT` | رمز ترويجي |

يوجد فهرس على (`modirateur_id`, `country`).

## `offers_modinateur` — عروض المسوّق

| العمود | النوع | المفتاح / ملاحظات |
|---|---|---|
| `id` | `BIGSERIAL` | المفتاح الأساسي |
| `modirateur_id` | `TEXT NOT NULL` | مالك العرض |
| `country` | `TEXT` | بلد أو بلدان العرض |
| `title` | `TEXT` | عنوان العرض |
| `current_price` | `TEXT` | السعر الحالي |
| `final_price` | `TEXT` | السعر النهائي |
| `Seller_coupon` | `TEXT` | اسم العمود محفوظ بحروفه الحالية |
| `observation` | `TEXT` | ملاحظة العرض |
| `link_offer` | `TEXT` | رابط العرض |
| `favorit` | `INTEGER NOT NULL DEFAULT 0` | عداد التفضيل؛ اسم العمود محفوظ كما هو |
| `position` | `INTEGER` | ترتيب العرض في نسخة التطبيق الخاصة بالمسوّق |

## `app_offer_favorites` — مفضلات عروض التطبيق

| العمود | النوع | المفتاح / ملاحظات |
|---|---|---|
| `modirateur_id` | `TEXT NOT NULL` | جزء من المفتاح الأساسي |
| `android_id` | `TEXT NOT NULL` | جزء من المفتاح الأساسي |
| `offer_id` | `BIGINT NOT NULL` | جزء من المفتاح الأساسي، ومفتاح خارجي إلى `offers_modinateur.id` |
| `created_at` | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` | وقت إضافة التفضيل |

المفتاح الأساسي المركب: (`modirateur_id`, `android_id`, `offer_id`). عند حذف العرض المرتبط، تحذف قاعدة البيانات سجل التفضيل التابع له.

## العلاقات والقيود

```mermaid
erDiagram
    offers_modinateur ||--o{ app_offer_favorites : "offer_id (FK, ON DELETE CASCADE)"
```

- تتكرر قيمة `modirateur_id` لربط بيانات المستخدمين والإعدادات والعروض والكوبونات بالمسوّق داخل منطق التطبيق.
- الترحيلات المعروضة لا تعرّف مفاتيح خارجية لبقية أعمدة `modirateur_id`؛ العلاقة الوحيدة المعلنة كمفتاح خارجي هي `app_offer_favorites.offer_id`.
- معظم أعمدة النصوص اختيارية ما لم يذكر الجدول `NOT NULL` صراحةً.
