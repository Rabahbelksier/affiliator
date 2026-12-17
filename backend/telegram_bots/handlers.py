"""Per-bot async Telegram handlers implementing Sections 12, 13, and 14.

- /start ALWAYS asks for language (ar/en), then 6 countries (DZ, FR, ES, BR, SA, US),
  and saves to users_bot keyed by (modirateur_id, user_id) ONLY after both choices complete.
- Configurable inline buttons (up to 5 per language): hides empty ones, auto-detects URL vs callback.
- Product links: per-user asyncio.Queue worker, calls shared ProductService, formats with
  language-specific design_bot.message_offers, adds the product-details button, and splits long captions.
- Top Offers: reply keyboard button, fetches country-eligible offer IDs, loads details on demand,
  caches viewed cards for Previous, and falls back to text when an image cannot be sent.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlsplit

from telegram import (
    BotCommand,
    BotCommandScopeChat,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputMediaPhoto,
    KeyboardButton,
    ReplyKeyboardMarkup,
    Update,
)
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from backend.config import SUPPORTED_COUNTRIES
from backend.db.repositories import PlatformRepository
from backend.services.offer_service import OfferNotFoundError, OfferService
from backend.services.product_service import InvalidAliExpressUrlError, ProductService
from backend.services.subscription import SubscriptionResolver
from backend.services.template_renderer import (
    DEFAULT_BOT_WELCOME_AR,
    DEFAULT_BOT_WELCOME_EN,
    DEFAULT_BOT_INVALID_INPUT_AR,
    DEFAULT_BOT_INVALID_INPUT_EN,
    DEFAULT_BOT_SEARCHING_OFFERS_AR,
    DEFAULT_BOT_SEARCHING_OFFERS_EN,
    DEFAULT_BOT_INVALID_PRODUCT_LINK_AR,
    DEFAULT_BOT_INVALID_PRODUCT_LINK_EN,
    DEFAULT_BOT_PRODUCT_ERROR_AR,
    DEFAULT_BOT_PRODUCT_ERROR_EN,
    DEFAULT_OFFER_TEMPLATE_AR,
    DEFAULT_OFFER_TEMPLATE_EN,
    DEFAULT_PRODUCT_DETAILS_BUTTON_AR,
    DEFAULT_PRODUCT_DETAILS_BUTTON_EN,
    DEFAULT_PRODUCT_DETAILS_BUTTON_NAME_AR,
    DEFAULT_PRODUCT_DETAILS_BUTTON_NAME_EN,
    DEFAULT_PRODUCT_BOT_TEMPLATE_AR,
    DEFAULT_PRODUCT_BOT_TEMPLATE_EN,
    render_template,
)
from backend.services.url_parser import extract_aliexpress_url

logger = logging.getLogger("backend.telegram_bots.handlers")

TOP_OFFERS_BTN_AR = "أبرز العروض"
TOP_OFFERS_BTN_EN = "Top Offers"
LEGACY_TOP_OFFERS_BUTTONS = {"🔥 أبرز العروض", "🔥أبرز العروض", "🔥 Top Offers"}
TELEGRAM_CAPTION_LIMIT = 1024

COUNTRY_LABELS = {
    "DZ": ("🇩🇿 الجزائر (DZ)", "🇩🇿 Algeria (DZ)"),
    "FR": ("🇫🇷 فرنسا (FR)", "🇫🇷 France (FR)"),
    "ES": ("🇪🇸 إسبانيا (ES)", "🇪🇸 Spain (ES)"),
    "BR": ("🇧🇷 البرازيل (BR)", "🇧🇷 Brazil (BR)"),
    "SA": ("🇸🇦 السعودية (SA)", "🇸🇦 Saudi Arabia (SA)"),
    "US": ("🇺🇸 الولايات المتحدة (US)", "🇺🇸 United States (US)"),
}

PRODUCT_FLOW_MESSAGE_DEFAULTS = {
    "message_invalid_input": {
        "ar": DEFAULT_BOT_INVALID_INPUT_AR,
        "en": DEFAULT_BOT_INVALID_INPUT_EN,
    },
    "message_searching_offers": {
        "ar": DEFAULT_BOT_SEARCHING_OFFERS_AR,
        "en": DEFAULT_BOT_SEARCHING_OFFERS_EN,
    },
    "message_invalid_product_link": {
        "ar": DEFAULT_BOT_INVALID_PRODUCT_LINK_AR,
        "en": DEFAULT_BOT_INVALID_PRODUCT_LINK_EN,
    },
    "message_product_error": {
        "ar": DEFAULT_BOT_PRODUCT_ERROR_AR,
        "en": DEFAULT_BOT_PRODUCT_ERROR_EN,
    },
}


def localized_design_bot_message(
    design_bot: Optional[Dict[str, Any]],
    column: str,
    language: str,
) -> str:
    """Read a localized design_bot message, falling back to its language default."""
    lang = "en" if (language or "ar").lower() == "en" else "ar"
    configured = (design_bot.get(column) or "").strip() if design_bot else ""
    defaults = PRODUCT_FLOW_MESSAGE_DEFAULTS.get(column)
    return configured or (defaults[lang] if defaults else "")


def is_external_url(value: str) -> bool:
    v = (value or "").strip().lower()
    return v.startswith("http://") or v.startswith("https://") or v.startswith("tg://")


def is_valid_image_url(value: Optional[str]) -> bool:
    candidate = (value or "").strip()
    if not candidate:
        return False
    try:
        parsed = urlsplit(candidate)
        return (
            parsed.scheme.lower() in {"http", "https"}
            and bool(parsed.hostname)
            and parsed.port != 0
        )
    except ValueError:
        return False


def build_configured_inline_buttons(
    design_bot: Optional[Dict[str, Any]],
    language: str,
    *,
    include_product_details: bool = False,
) -> Tuple[Optional[InlineKeyboardMarkup], Dict[str, str]]:
    """Build up to 5 marketer-configured inline buttons for the selected language.

    Product-link messages get a default first button when it is not configured.
    Automatically determines URL vs callback action.
    Returns (InlineKeyboardMarkup | None, callback_action_map).
    """
    if not design_bot and not include_product_details:
        return None, {}

    lang = "en" if (language or "ar").lower() == "en" else "ar"
    button_config = design_bot or {}
    rows: List[List[InlineKeyboardButton]] = []
    callback_messages: Dict[str, str] = {}

    for idx in range(1, 6):
        name = (button_config.get(f"name_button_{idx}") or "").strip()
        content = (button_config.get(f"message_button_{idx}") or "").strip()
        if idx == 1 and include_product_details:
            name = name or (
                DEFAULT_PRODUCT_DETAILS_BUTTON_NAME_EN
                if lang == "en"
                else DEFAULT_PRODUCT_DETAILS_BUTTON_NAME_AR
            )
            content = content or (
                DEFAULT_PRODUCT_DETAILS_BUTTON_EN
                if lang == "en"
                else DEFAULT_PRODUCT_DETAILS_BUTTON_AR
            )
        if not name or not content:
            continue

        if is_external_url(content):
            rows.append([InlineKeyboardButton(text=name, url=content)])
        else:
            cb_key = f"cfgbtn:{lang}:{idx}"
            callback_messages[cb_key] = content
            rows.append([InlineKeyboardButton(text=name, callback_data=cb_key)])

    if not rows:
        return None, callback_messages
    return InlineKeyboardMarkup(rows), callback_messages


def build_top_offers_reply_keyboard(
    language: str,
    design_bot: Optional[Dict[str, Any]] = None,
) -> ReplyKeyboardMarkup:
    """Build a hideable keyboard with Top Offers alone above optional marketer buttons."""
    label = TOP_OFFERS_BTN_EN if (language or "ar").lower() == "en" else TOP_OFFERS_BTN_AR
    extra_buttons: List[KeyboardButton] = []
    button_config = design_bot or {}
    for idx in range(1, 4):
        name = (button_config.get(f"name_button_markup_{idx}") or "").strip()
        content = (button_config.get(f"message_button_markup_{idx}") or "").strip()
        if (
            name
            and len(name) <= 64
            and content
            and name not in {label, *LEGACY_TOP_OFFERS_BUTTONS}
        ):
            extra_buttons.append(KeyboardButton(name))

    keyboard_rows = [[KeyboardButton(label)]]
    if extra_buttons:
        keyboard_rows.append(extra_buttons)
    return ReplyKeyboardMarkup(
        keyboard_rows,
        resize_keyboard=True,
        one_time_keyboard=False,
        is_persistent=False,
    )


def build_language_keyboard(
    callback_prefix: str = "onboard:lang",
) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("العربية 🇩🇿", callback_data=f"{callback_prefix}:ar"),
            InlineKeyboardButton("English 🇺🇸", callback_data=f"{callback_prefix}:en"),
        ]
    ])


def build_country_keyboard(
    language: str,
    callback_prefix: str = "onboard:country",
) -> InlineKeyboardMarkup:
    is_en = (language or "ar").lower() == "en"
    buttons = []
    row: List[InlineKeyboardButton] = []
    for code in SUPPORTED_COUNTRIES:
        ar_lbl, en_lbl = COUNTRY_LABELS[code]
        row.append(
            InlineKeyboardButton(
                en_lbl if is_en else ar_lbl,
                callback_data=f"{callback_prefix}:{code}",
            )
        )
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    return InlineKeyboardMarkup(buttons)


def build_bot_menu_commands(language: str) -> List[BotCommand]:
    if (language or "ar").lower() == "en":
        return [
            BotCommand("start", "Restart bot"),
            BotCommand("language", "Change language"),
            BotCommand("country", "Change shipping country"),
            BotCommand("coupons", "Show your country coupons"),
        ]
    return [
        BotCommand("start", "إعادة تشغيل البوت"),
        BotCommand("language", "تغيير اللغة"),
        BotCommand("country", "تغيير بلد الشحن"),
        BotCommand("coupons", "عرض كوبونات بلد الشحن"),
    ]


async def configure_bot_menu(bot: Any) -> None:
    """Publish localized Telegram menu commands."""
    for language in (None, "ar", "en"):
        try:
            commands = build_bot_menu_commands(language or "ar")
            if language is None:
                await bot.set_my_commands(commands)
            else:
                await bot.set_my_commands(commands, language_code=language)
        except Exception:
            logger.exception("Failed to configure Telegram menu commands for language=%s", language)


async def configure_bot_menu_for_chat(bot: Any, chat_id: int, language: str) -> None:
    """Override command descriptions for one user's private chat language."""
    try:
        await bot.set_my_commands(
            build_bot_menu_commands(language),
            scope=BotCommandScopeChat(chat_id=chat_id),
        )
    except Exception:
        logger.exception(
            "Failed to configure Telegram menu commands for chat_id=%s",
            chat_id,
        )


def format_marketer_coupons(
    coupons: List[Dict[str, Any]],
    country: str,
    language: str,
) -> str:
    is_en = (language or "ar").lower() == "en"
    sections: List[str] = []
    for coupon in coupons:
        codes = [
            str(coupon.get(f"code_{index}") or "").strip()
            for index in range(1, 4)
            if str(coupon.get(f"code_{index}") or "").strip()
        ]
        if not codes:
            continue
        value = str(coupon.get("code_value") or "").strip()
        if is_en:
            lines = [f"💰 Coupon value: {value}"] if value else []
            lines.append(f"🔑 Codes: {' • '.join(codes)}")
        else:
            lines = [f"💰 قيمة الكوبون: {value}"] if value else []
            lines.append(f"🔑 الرموز: {' • '.join(codes)}")
        sections.append("\n".join(lines))

    if not sections:
        return (
            f"There are currently no coupons for shipping country {country}."
            if is_en
            else f"لا توجد كوبونات حاليا لبلد الشحن {country}"
        )
    heading = f"🎟️ Coupons for {country}:" if is_en else f"🎟️ كوبونات بلد الشحن ({country}):"
    return f"{heading}\n\n" + "\n\n".join(sections)


class MarketerBotHandlers:
    """Encapsulates all Telegram handlers & per-user async queue for one marketer's bot."""

    def __init__(
        self,
        *,
        modirateur_id: str,
        repo: PlatformRepository,
        resolver: SubscriptionResolver,
        product_service: ProductService,
        offer_service: OfferService,
    ) -> None:
        self.modirateur_id = modirateur_id
        self._repo = repo
        self._resolver = resolver
        self._product_service = product_service
        self._offer_service = offer_service

        # Per-user async queue preserving reference bot's non-blocking sequential processing
        self._user_queues: Dict[int, asyncio.Queue] = {}
        self._active_workers: set[int] = set()

    @staticmethod
    def _remember_product_button_context(
        context: ContextTypes.DEFAULT_TYPE,
        sent_message: Any,
        product_data: Dict[str, Any],
    ) -> None:
        if not sent_message:
            return
        message_contexts = context.user_data.setdefault("product_button_contexts", {})
        message_key = f"{sent_message.chat_id}:{sent_message.message_id}"
        message_contexts[message_key] = product_data
        while len(message_contexts) > 20:
            del message_contexts[next(iter(message_contexts))]

    def register(self, app: Application) -> None:
        app.add_handler(CommandHandler("start", self.handle_start))
        app.add_handler(CommandHandler("language", self.handle_language_command))
        app.add_handler(CommandHandler("country", self.handle_country_command))
        app.add_handler(CommandHandler("coupons", self.handle_coupons_command))
        app.add_handler(CallbackQueryHandler(self.handle_language_callback, pattern=r"^onboard:lang:(ar|en)$"))
        app.add_handler(CallbackQueryHandler(self.handle_country_callback, pattern=r"^onboard:country:([A-Z]{2})$"))
        app.add_handler(CallbackQueryHandler(self.handle_settings_language_callback, pattern=r"^settings:language:(ar|en)$"))
        app.add_handler(CallbackQueryHandler(self.handle_settings_country_callback, pattern=r"^settings:country:([A-Z]{2})$"))
        app.add_handler(CallbackQueryHandler(self.handle_configured_button_callback, pattern=r"^cfgbtn:(ar|en):[1-5]$"))
        app.add_handler(CallbackQueryHandler(self.handle_top_offers_nav, pattern=r"^topoffer:(prev|next):(\d+)$"))
        app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self.handle_text_message))

    async def _reply_keyboard_for_language(
        self, language: str
    ) -> ReplyKeyboardMarkup:
        if self._resolver is None:
            return build_top_offers_reply_keyboard(language)
        ctx = await self._resolver.resolve(self.modirateur_id, interface="bot")
        design_bot = await self._repo.get_design_bot(
            ctx.effective_modirateur_id,
            language,
        )
        return build_top_offers_reply_keyboard(language, design_bot)

    async def _send_settings_confirmation(
        self,
        *,
        query: Any,
        user_id: int,
        text: str,
        reply_keyboard: ReplyKeyboardMarkup,
        context: ContextTypes.DEFAULT_TYPE,
    ) -> None:
        chat_id = query.message.chat_id if query.message else user_id
        await context.bot.send_message(
            chat_id=chat_id,
            text=text,
            reply_markup=reply_keyboard,
        )
        if query.message:
            try:
                await query.message.delete()
            except Exception:
                logger.debug("Could not remove the previous bot settings prompt")

    async def _ensure_marketer_bot_defaults(self, marketer_id: str) -> None:
        await self._repo.ensure_marketer_bot_defaults(
            marketer_id,
            offer_template_ar=DEFAULT_OFFER_TEMPLATE_AR,
            offer_template_en=DEFAULT_OFFER_TEMPLATE_EN,
            design_bot_defaults={
                "ar": {
                    "message_start": DEFAULT_BOT_WELCOME_AR,
                    "message_offers": DEFAULT_PRODUCT_BOT_TEMPLATE_AR,
                    "message_invalid_input": DEFAULT_BOT_INVALID_INPUT_AR,
                    "message_searching_offers": DEFAULT_BOT_SEARCHING_OFFERS_AR,
                    "message_invalid_product_link": DEFAULT_BOT_INVALID_PRODUCT_LINK_AR,
                    "message_product_error": DEFAULT_BOT_PRODUCT_ERROR_AR,
                    "name_button_1": DEFAULT_PRODUCT_DETAILS_BUTTON_NAME_AR,
                    "message_button_1": DEFAULT_PRODUCT_DETAILS_BUTTON_AR,
                },
                "en": {
                    "message_start": DEFAULT_BOT_WELCOME_EN,
                    "message_offers": DEFAULT_PRODUCT_BOT_TEMPLATE_EN,
                    "message_invalid_input": DEFAULT_BOT_INVALID_INPUT_EN,
                    "message_searching_offers": DEFAULT_BOT_SEARCHING_OFFERS_EN,
                    "message_invalid_product_link": DEFAULT_BOT_INVALID_PRODUCT_LINK_EN,
                    "message_product_error": DEFAULT_BOT_PRODUCT_ERROR_EN,
                    "name_button_1": DEFAULT_PRODUCT_DETAILS_BUTTON_NAME_EN,
                    "message_button_1": DEFAULT_PRODUCT_DETAILS_BUTTON_EN,
                },
            },
        )

    # ── Section 12: /start Onboarding (Always asks language -> country) ───────

    async def handle_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not update.message:
            return
        marketer_ids = [self.modirateur_id]
        if self._resolver is not None:
            try:
                ctx = await self._resolver.resolve(
                    self.modirateur_id,
                    interface="bot",
                )
                if ctx.effective_modirateur_id not in marketer_ids:
                    marketer_ids.append(ctx.effective_modirateur_id)
            except Exception:
                logger.exception(
                    "Failed to resolve effective marketer for bot defaults marketer=%s",
                    self.modirateur_id,
                )
        try:
            for marketer_id in marketer_ids:
                await self._ensure_marketer_bot_defaults(marketer_id)
        except Exception:
            logger.exception(
                "Failed to initialize default bot templates for marketers=%s",
                marketer_ids,
            )
        chat_id = self._private_chat_id(update)
        if update.effective_user and chat_id is not None:
            try:
                saved_user = await self._repo.get_bot_user(
                    self.modirateur_id,
                    str(update.effective_user.id),
                )
                if saved_user and saved_user.get("language"):
                    await configure_bot_menu_for_chat(
                        context.bot,
                        chat_id,
                        saved_user["language"],
                    )
            except Exception:
                logger.exception(
                    "Failed to load saved language for Telegram menu chat_id=%s",
                    update.effective_user.id,
                )
        context.user_data.pop("pending_language", None)
        await update.message.reply_text(
            "🌐 اختر لغتك / Choose your language:",
            reply_markup=build_language_keyboard(),
        )

    @staticmethod
    def _telegram_user_name(tg_user: Any) -> str:
        full_name = " ".join(
            part for part in (tg_user.first_name or "", tg_user.last_name or "") if part
        ).strip()
        return full_name or tg_user.username or str(tg_user.id)

    @staticmethod
    def _private_chat_id(update: Update) -> Optional[int]:
        chat = getattr(update, "effective_chat", None)
        if chat and chat.type == "private":
            return chat.id
        return None

    async def handle_language_command(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        if not update.message or not update.effective_user:
            return
        user_rec = await self._repo.get_bot_user(
            self.modirateur_id,
            str(update.effective_user.id),
        )
        lang = (user_rec.get("language") if user_rec else "ar") or "ar"
        prompt = "Choose your new language:" if lang == "en" else "اختر اللغة الجديدة:"
        await update.message.reply_text(
            prompt,
            reply_markup=build_language_keyboard("settings:language"),
        )

    async def handle_settings_language_callback(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        query = update.callback_query
        tg_user = update.effective_user
        if not query or not query.data or not tg_user:
            return
        await query.answer()
        language = query.data.rsplit(":", 1)[-1]
        existing = await self._repo.get_bot_user(self.modirateur_id, str(tg_user.id))
        country = str((existing or {}).get("country") or "")
        await self._repo.upsert_bot_user(
            modirateur_id=self.modirateur_id,
            user_id=str(tg_user.id),
            user_name=self._telegram_user_name(tg_user),
            language=language,
            country=country,
        )
        chat_id = self._private_chat_id(update)
        if chat_id is not None:
            await configure_bot_menu_for_chat(context.bot, chat_id, language)
        reply_keyboard = await self._reply_keyboard_for_language(language)
        success = (
            "✅ Language changed to English."
            if language == "en"
            else "✅ تم تغيير اللغة إلى العربية."
        )
        await self._send_settings_confirmation(
            query=query,
            user_id=tg_user.id,
            text=success,
            reply_keyboard=reply_keyboard,
            context=context,
        )

    async def handle_country_command(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        if not update.message or not update.effective_user:
            return
        user_rec = await self._repo.get_bot_user(
            self.modirateur_id,
            str(update.effective_user.id),
        )
        lang = (user_rec.get("language") if user_rec else "ar") or "ar"
        prompt = "Choose your shipping country:" if lang == "en" else "اختر بلد الشحن:"
        await update.message.reply_text(
            prompt,
            reply_markup=build_country_keyboard(lang, callback_prefix="settings:country"),
        )

    async def handle_settings_country_callback(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        query = update.callback_query
        tg_user = update.effective_user
        if not query or not query.data or not tg_user:
            return
        await query.answer()
        country = query.data.rsplit(":", 1)[-1].upper()
        existing = await self._repo.get_bot_user(self.modirateur_id, str(tg_user.id))
        language = (existing or {}).get("language") or "ar"
        if country not in SUPPORTED_COUNTRIES:
            invalid = (
                "Invalid country selection."
                if language == "en"
                else "اختيار البلد غير صالح."
            )
            if query.message:
                await query.edit_message_text(text=invalid)
            return

        await self._repo.upsert_bot_user(
            modirateur_id=self.modirateur_id,
            user_id=str(tg_user.id),
            user_name=self._telegram_user_name(tg_user),
            language=language,
            country=country,
        )
        chat_id = self._private_chat_id(update)
        if chat_id is not None:
            await configure_bot_menu_for_chat(context.bot, chat_id, language)
        reply_keyboard = await self._reply_keyboard_for_language(language)
        success = (
            f"✅ Shipping country changed to {country}."
            if language == "en"
            else f"✅ تم تغيير بلد الشحن إلى {country}."
        )
        await self._send_settings_confirmation(
            query=query,
            user_id=tg_user.id,
            text=success,
            reply_keyboard=reply_keyboard,
            context=context,
        )

    async def handle_coupons_command(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        if not update.message or not update.effective_user:
            return
        user_rec = await self._repo.get_bot_user(
            self.modirateur_id,
            str(update.effective_user.id),
        )
        language = (user_rec.get("language") if user_rec else "ar") or "ar"
        country = (user_rec.get("country") if user_rec else "DZ") or "DZ"
        coupons = await self._repo.list_coupons_for_marketer(self.modirateur_id, country)
        await update.message.reply_text(
            format_marketer_coupons(coupons, country, language),
        )

    async def handle_language_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        query = update.callback_query
        if not query or not query.data:
            return
        await query.answer()
        lang = query.data.split(":")[-1]
        # Do NOT save to DB yet — save ONLY after both language & country are selected
        context.user_data["pending_language"] = lang

        prompt = (
            "🌍 Please select your shipping country:"
            if lang == "en"
            else "🌍 من فضلك اختر بلد الشحن:"
        )
        await query.edit_message_text(
            text=prompt,
            reply_markup=build_country_keyboard(lang),
        )

    async def handle_country_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        query = update.callback_query
        if not query or not query.data or not update.effective_user:
            return
        await query.answer()

        country = query.data.split(":")[-1].upper()
        lang = context.user_data.pop("pending_language", "ar")
        tg_user = update.effective_user
        full_name = self._telegram_user_name(tg_user)

        # Save user settings keyed by composite (modirateur_id, user_id)
        await self._repo.upsert_bot_user(
            modirateur_id=self.modirateur_id,
            user_id=str(tg_user.id),
            user_name=full_name,
            language=lang,
            country=country,
        )
        chat_id = self._private_chat_id(update)
        if chat_id is not None:
            await configure_bot_menu_for_chat(context.bot, chat_id, lang)

        # Resolve effective marketer configuration (respects subscription_bot fallback)
        ctx = await self._resolver.resolve(self.modirateur_id, interface="bot")
        design_bot = await self._repo.get_design_bot(ctx.effective_modirateur_id, lang)

        default_welcome = DEFAULT_BOT_WELCOME_EN if lang == "en" else DEFAULT_BOT_WELCOME_AR
        start_text = design_bot.get("message_start") if design_bot else None
        start_text = (start_text or "").strip() or default_welcome

        reply_keyboard = await self._reply_keyboard_for_language(lang)

        # Confirm setup, then show the keyboard cue only after both choices are complete.
        saved_msg = (
            f"✅ Saved: English • {country}"
            if lang == "en"
            else f"✅ تم الحفظ: العربية • {country}"
        )
        await query.edit_message_text(text=saved_msg)

        chat_id = query.message.chat_id if query.message else tg_user.id
        await context.bot.send_message(
            chat_id=chat_id,
            text=start_text,
        )
        await context.bot.send_message(
            chat_id=chat_id,
            text="👇",
            reply_markup=reply_keyboard,
        )

    async def handle_configured_button_callback(
        self, update: Update, context: ContextTypes.DEFAULT_TYPE
    ) -> None:
        query = update.callback_query
        if not query or not query.data:
            return
        await query.answer()
        _, lang, idx_str = query.data.split(":")
        ctx = await self._resolver.resolve(self.modirateur_id, interface="bot")
        design_bot = await self._repo.get_design_bot(ctx.effective_modirateur_id, lang)
        msg_content = (
            (design_bot.get(f"message_button_{idx_str}") or "").strip()
            if design_bot
            else ""
        )
        if idx_str == "1" and not msg_content:
            msg_content = (
                DEFAULT_PRODUCT_DETAILS_BUTTON_EN
                if lang == "en"
                else DEFAULT_PRODUCT_DETAILS_BUTTON_AR
            )
        if not msg_content or not query.message:
            return

        product_contexts = context.user_data.get("product_button_contexts", {})
        message_key = f"{query.message.chat_id}:{query.message.message_id}"
        product_data = product_contexts.get(message_key)
        if product_data:
            response_text = render_template(msg_content, product_data, msg_content)
        elif "{" in msg_content and "}" in msg_content:
            response_text = (
                "Send the product link again."
                if lang == "en"
                else "أعد إرسال رابط المنتج."
            )
        else:
            response_text = msg_content
        image_url = (
            design_bot.get(f"img_button_{idx_str}")
            if design_bot and int(idx_str) <= 5
            else None
        )
        if is_valid_image_url(image_url):
            try:
                if len(response_text) <= TELEGRAM_CAPTION_LIMIT:
                    await context.bot.send_photo(
                        chat_id=query.message.chat_id,
                        photo=image_url.strip(),
                        caption=response_text,
                    )
                else:
                    await context.bot.send_photo(
                        chat_id=query.message.chat_id,
                        photo=image_url.strip(),
                    )
            except Exception:
                # An inaccessible or non-image URL should not block the button text.
                logger.debug(
                    "Configured button image could not be sent for marketer=%s, slot=%s",
                    self.modirateur_id,
                    idx_str,
                )
            else:
                if len(response_text) > TELEGRAM_CAPTION_LIMIT:
                    await context.bot.send_message(
                        chat_id=query.message.chat_id,
                        text=response_text,
                    )
                return

        await context.bot.send_message(
            chat_id=query.message.chat_id,
            text=response_text,
        )

    # ── Text messages: Top Offers button OR AliExpress product link ───────────

    async def handle_text_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not update.message or not update.effective_user:
            return
        text = (update.message.text or "").strip()
        tg_user = update.effective_user
        user_rec = await self._repo.get_bot_user(self.modirateur_id, str(tg_user.id))
        lang = (user_rec.get("language") if user_rec else "ar") or "ar"
        country = (user_rec.get("country") if user_rec else "DZ") or "DZ"

        # Persistent Top Offers button
        if text in (
            TOP_OFFERS_BTN_AR,
            TOP_OFFERS_BTN_EN,
            *LEGACY_TOP_OFFERS_BUTTONS,
        ):
            await self._send_top_offers_page(
                chat_id=update.message.chat_id,
                user_id=str(tg_user.id),
                lang=lang,
                country=country,
                index=0,
                context=context,
                edit_message=None,
            )
            return

        ctx = await self._resolver.resolve(self.modirateur_id, interface="bot")
        design_bot = await self._repo.get_design_bot(ctx.effective_modirateur_id, lang)

        # Marketer-configured ReplyKeyboard buttons send their configured text/image.
        for idx in range(1, 4):
            name = (design_bot.get(f"name_button_markup_{idx}") or "").strip() if design_bot else ""
            content = (
                (design_bot.get(f"message_button_markup_{idx}") or "").strip()
                if design_bot
                else ""
            )
            if name and content and text == name:
                await self._send_markup_button_content(
                    chat_id=update.message.chat_id,
                    text=content,
                    image_url=design_bot.get(f"img_button_markup_{idx}"),
                    context=context,
                )
                return

        # AliExpress URL check
        target_url = extract_aliexpress_url(text)
        if not target_url:
            await update.message.reply_text(
                localized_design_bot_message(
                    design_bot,
                    "message_invalid_input",
                    lang,
                ),
            )
            return

        await self._enqueue_link(
            chat_id=update.message.chat_id,
            user_id=str(tg_user.id),
            user_name=tg_user.full_name or tg_user.username or str(tg_user.id),
            url=target_url,
            lang=lang,
            country=country,
            design_bot=design_bot,
            context=context,
        )

    async def _send_markup_button_content(
        self,
        *,
        chat_id: int,
        text: str,
        image_url: Optional[str],
        context: ContextTypes.DEFAULT_TYPE,
    ) -> None:
        if is_valid_image_url(image_url):
            try:
                if len(text) <= TELEGRAM_CAPTION_LIMIT:
                    await context.bot.send_photo(
                        chat_id=chat_id,
                        photo=image_url.strip(),
                        caption=text,
                    )
                else:
                    await context.bot.send_photo(
                        chat_id=chat_id,
                        photo=image_url.strip(),
                    )
                    await context.bot.send_message(
                        chat_id=chat_id,
                        text=text,
                    )
                return
            except Exception:
                # Ignore invalid/unavailable image URLs and still deliver the configured text.
                logger.debug(
                    "Configured reply-keyboard image could not be sent for marketer=%s",
                    self.modirateur_id,
                )
        await context.bot.send_message(
            chat_id=chat_id,
            text=text,
        )

    # ── Section 13 & 22: Per-user async queue for product links ───────────────

    async def _enqueue_link(
        self,
        *,
        chat_id: int,
        user_id: str,
        user_name: str,
        url: str,
        lang: str,
        country: str,
        design_bot: Optional[Dict[str, Any]],
        context: ContextTypes.DEFAULT_TYPE,
    ) -> None:
        if chat_id not in self._user_queues:
            self._user_queues[chat_id] = asyncio.Queue()
        await self._user_queues[chat_id].put(
            (user_id, user_name, url, lang, country, design_bot, context)
        )

        if chat_id not in self._active_workers:
            self._active_workers.add(chat_id)
            asyncio.create_task(self._user_worker(chat_id))

    async def _user_worker(self, chat_id: int) -> None:
        queue = self._user_queues.get(chat_id)
        if queue is None:
            self._active_workers.discard(chat_id)
            return
        try:
            while not queue.empty():
                user_id, user_name, url, lang, country, design_bot, context = queue.get_nowait()
                try:
                    await self._process_single_link(
                        chat_id=chat_id,
                        user_id=user_id,
                        user_name=user_name,
                        url=url,
                        lang=lang,
                        country=country,
                        design_bot=design_bot,
                        context=context,
                    )
                except Exception as exc:
                    logger.error(
                        "Error processing link for bot=%s chat=%s: %s",
                        self.modirateur_id,
                        chat_id,
                        exc,
                    )
                finally:
                    queue.task_done()
        finally:
            self._active_workers.discard(chat_id)
            if chat_id in self._user_queues and self._user_queues[chat_id].empty():
                self._user_queues.pop(chat_id, None)

    async def _process_single_link(
        self,
        *,
        chat_id: int,
        user_id: str,
        user_name: str,
        url: str,
        lang: str,
        country: str,
        design_bot: Optional[Dict[str, Any]],
        context: ContextTypes.DEFAULT_TYPE,
    ) -> None:
        loading_text = localized_design_bot_message(
            design_bot,
            "message_searching_offers",
            lang,
        )
        loading_msg = await context.bot.send_message(chat_id=chat_id, text=loading_text)

        try:
            result = await self._product_service.process_product_url(
                raw_url=url,
                modirateur_id=self.modirateur_id,
                interface="bot",
                user_identity=user_id,
                country=country,
                language=lang,
                user_name=user_name,
                count_request=True,
            )

            design_bot = await self._repo.get_design_bot(
                result["effective_modirateur_id"],
                lang,
            )
            template = (
                design_bot.get("message_offers")
                if design_bot
                else None
            )
            fallback = DEFAULT_PRODUCT_BOT_TEMPLATE_EN if lang == "en" else DEFAULT_PRODUCT_BOT_TEMPLATE_AR
            formatted = render_template(template, result, fallback)
            inline_markup, _ = build_configured_inline_buttons(
                design_bot,
                lang,
                include_product_details=True,
            )

            image_url = result.get("image_url")
            if image_url:
                if len(formatted) <= TELEGRAM_CAPTION_LIMIT:
                    try:
                        sent_message = await context.bot.send_photo(
                            chat_id=chat_id,
                            photo=image_url,
                            caption=formatted,
                            reply_markup=inline_markup,
                        )
                        self._remember_product_button_context(
                            context, sent_message, result
                        )
                    except Exception as photo_exc:
                        logger.warning("Failed sending photo with caption: %s", photo_exc)
                        sent_message = await context.bot.send_message(
                            chat_id=chat_id,
                            text=formatted,
                            reply_markup=inline_markup,
                        )
                        self._remember_product_button_context(
                            context, sent_message, result
                        )
                else:
                    # Section 13.1: Exceeds Telegram caption limit -> send photo first, text second
                    try:
                        await context.bot.send_photo(chat_id=chat_id, photo=image_url)
                    except Exception as photo_exc:
                        logger.warning("Failed sending standalone photo: %s", photo_exc)
                    sent_message = await context.bot.send_message(
                        chat_id=chat_id,
                        text=formatted,
                        reply_markup=inline_markup,
                    )
                    self._remember_product_button_context(
                        context, sent_message, result
                    )
            else:
                sent_message = await context.bot.send_message(
                    chat_id=chat_id,
                    text=formatted,
                    reply_markup=inline_markup,
                )
                self._remember_product_button_context(
                    context, sent_message, result
                )

        except InvalidAliExpressUrlError:
            err_msg = localized_design_bot_message(
                design_bot,
                "message_invalid_product_link",
                lang,
            )
            await context.bot.send_message(chat_id=chat_id, text=err_msg)
        except Exception as exc:
            logger.error("Product link processing failed for bot=%s: %s", self.modirateur_id, exc)
            err_msg = localized_design_bot_message(
                design_bot,
                "message_product_error",
                lang,
            )
            await context.bot.send_message(chat_id=chat_id, text=err_msg)
        finally:
            try:
                await context.bot.delete_message(chat_id=chat_id, message_id=loading_msg.message_id)
            except Exception:
                pass

    # ── Section 14: Telegram Top Offers (Sequential Prev/Next editing same msg) ─

    async def handle_top_offers_nav(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        query = update.callback_query
        if not query or not query.data or not update.effective_user:
            return
        await query.answer()

        _, direction, idx_str = query.data.split(":")
        current_idx = int(idx_str)
        next_idx = current_idx - 1 if direction == "prev" else current_idx + 1

        user_rec = await self._repo.get_bot_user(self.modirateur_id, str(update.effective_user.id))
        lang = (user_rec.get("language") if user_rec else "ar") or "ar"
        country = (user_rec.get("country") if user_rec else "DZ") or "DZ"

        await self._send_top_offers_page(
            chat_id=query.message.chat_id if query.message else update.effective_user.id,
            user_id=str(update.effective_user.id),
            lang=lang,
            country=country,
            index=next_idx,
            context=context,
            edit_message=query,
        )

    @staticmethod
    def _top_offer_message_key(message: Any) -> str:
        return f"{message.chat_id}:{message.message_id}"

    @staticmethod
    def _top_offer_photo_file_id(message: Any) -> Optional[str]:
        photos = getattr(message, "photo", None) or []
        if not photos:
            return None
        return getattr(photos[-1], "file_id", None)

    def _save_top_offer_session(
        self,
        context: ContextTypes.DEFAULT_TYPE,
        message: Any,
        session: Dict[str, Any],
    ) -> None:
        sessions = context.user_data.setdefault("top_offer_sessions", {})
        key = self._top_offer_message_key(message)
        sessions[key] = session
        while len(sessions) > 5:
            sessions.pop(next(iter(sessions)))

    async def _send_top_offer_card(
        self,
        *,
        chat_id: int,
        text: str,
        page: Dict[str, Any],
        reply_markup: Optional[InlineKeyboardMarkup],
        context: ContextTypes.DEFAULT_TYPE,
        allow_photo: bool = True,
    ) -> Any:
        photo_sources: List[str] = []
        if allow_photo and not page.get("image_unavailable") and len(text) <= TELEGRAM_CAPTION_LIMIT:
            file_id = page.get("photo_file_id")
            image_url = page.get("image_url")
            if file_id:
                photo_sources.append(file_id)
            if is_valid_image_url(image_url) and image_url not in photo_sources:
                photo_sources.append(image_url.strip())
            elif image_url and not file_id:
                page["image_unavailable"] = True
            for source in photo_sources:
                try:
                    sent = await context.bot.send_photo(
                        chat_id=chat_id,
                        photo=source,
                        caption=text,
                        reply_markup=reply_markup,
                    )
                    page["photo_file_id"] = self._top_offer_photo_file_id(sent)
                    return sent
                except Exception:
                    logger.debug("Could not send top-offer image for chat=%s", chat_id)
            if photo_sources:
                page["image_unavailable"] = True
        elif page.get("image_url"):
            page["image_unavailable"] = True

        page["photo_file_id"] = None
        return await context.bot.send_message(
            chat_id=chat_id,
            text=text,
            reply_markup=reply_markup,
        )

    async def _delete_top_offer_message(self, message: Any) -> None:
        try:
            await message.delete()
        except Exception:
            logger.debug("Could not remove replaced top-offer message")

    async def _send_top_offers_page(
        self,
        *,
        chat_id: int,
        user_id: str,
        lang: str,
        country: str,
        index: int,
        context: ContextTypes.DEFAULT_TYPE,
        edit_message: Optional[Any],
    ) -> None:
        sessions = context.user_data.setdefault("top_offer_sessions", {})
        old_message = edit_message.message if edit_message else None
        old_key = (
            self._top_offer_message_key(old_message)
            if old_message
            else None
        )
        session = sessions.get(old_key) if old_key else None
        if (
            not session
            or session.get("country") != country
            or session.get("language") != lang
        ):
            offer_ids = await self._offer_service.list_offer_ids(
                modirateur_id=self.modirateur_id,
                interface="bot",
                country=country,
            )
            session = {
                "country": country,
                "language": lang,
                "offer_ids": offer_ids,
                "pages": {},
            }

        offer_ids = session["offer_ids"]
        if not offer_ids:
            empty_msg = (
                f"No offers available for {country} right now."
                if lang == "en"
                else f"لا توجد عروض متاحة لبلد {country} حالياً."
            )
            if edit_message:
                if getattr(old_message, "photo", None):
                    new_message = await context.bot.send_message(
                        chat_id=chat_id,
                        text=empty_msg,
                    )
                    await self._delete_top_offer_message(old_message)
                    sessions.pop(old_key, None)
                    session["offer_ids"] = []
                    self._save_top_offer_session(context, new_message, session)
                else:
                    await edit_message.edit_message_text(text=empty_msg)
                    sessions.pop(old_key, None)
            else:
                await context.bot.send_message(chat_id=chat_id, text=empty_msg)
            return

        total = len(offer_ids)
        safe_idx = max(0, min(index, total - 1))
        page: Optional[Dict[str, Any]] = None
        while offer_ids:
            offer_id = offer_ids[safe_idx]
            page = session["pages"].get(offer_id)
            if page:
                break
            try:
                details = await self._offer_service.get_offer_details_by_id(
                    offer_id=offer_id,
                    modirateur_id=self.modirateur_id,
                    interface="bot",
                    user_identity=user_id,
                    country=country,
                    language=lang,
                    count_request=True,
                )
            except OfferNotFoundError:
                offer_ids.pop(safe_idx)
                session["pages"].pop(offer_id, None)
                if not offer_ids:
                    page = None
                    break
                safe_idx = min(safe_idx, len(offer_ids) - 1)
                continue
            page = {
                "text": details["share_text"],
                "image_url": details.get("image_url"),
                "photo_file_id": None,
                "image_unavailable": False,
            }
            session["pages"][offer_id] = page
            break

        if page is None:
            empty_msg = (
                f"No offers available for {country} right now."
                if lang == "en"
                else f"لا توجد عروض متاحة لبلد {country} حالياً."
            )
            if edit_message and old_message:
                if getattr(old_message, "photo", None):
                    new_message = await context.bot.send_message(
                        chat_id=chat_id,
                        text=empty_msg,
                    )
                    await self._delete_top_offer_message(old_message)
                    sessions.pop(old_key, None)
                    self._save_top_offer_session(context, new_message, session)
                else:
                    await edit_message.edit_message_text(text=empty_msg)
                    sessions.pop(old_key, None)
            else:
                await context.bot.send_message(chat_id=chat_id, text=empty_msg)
            return

        total = len(offer_ids)
        offer_id = offer_ids[safe_idx]
        text = f"{page['text']}\n\n({safe_idx + 1} / {total})"
        nav_row: List[InlineKeyboardButton] = []
        if safe_idx > 0:
            nav_row.append(
                InlineKeyboardButton(
                    "⬅️ Previous" if lang == "en" else "⬅️ السابق",
                    callback_data=f"topoffer:prev:{safe_idx}",
                )
            )
        if safe_idx < total - 1:
            nav_row.append(
                InlineKeyboardButton(
                    "Next ➡️" if lang == "en" else "التالي ➡️",
                    callback_data=f"topoffer:next:{safe_idx}",
                )
            )
        nav_markup = InlineKeyboardMarkup([nav_row]) if nav_row else None

        if edit_message:
            old_is_photo = bool(getattr(old_message, "photo", None))
            image_url = page.get("image_url")
            if image_url and not is_valid_image_url(image_url) and not page.get("photo_file_id"):
                page["image_unavailable"] = True
            can_show_photo = (
                not page.get("image_unavailable")
                and len(text) <= TELEGRAM_CAPTION_LIMIT
                and bool(page.get("photo_file_id") or is_valid_image_url(image_url))
            )

            if old_is_photo and can_show_photo:
                sources = [page["photo_file_id"]] if page.get("photo_file_id") else []
                if is_valid_image_url(image_url) and image_url not in sources:
                    sources.append(image_url.strip())
                edited_message = None
                for source in sources:
                    try:
                        edited_message = await edit_message.edit_message_media(
                            media=InputMediaPhoto(media=source, caption=text),
                            reply_markup=nav_markup,
                        )
                        break
                    except Exception:
                        logger.debug("Could not update top-offer photo for chat=%s", chat_id)
                if edited_message:
                    page["photo_file_id"] = self._top_offer_photo_file_id(edited_message)
                    self._save_top_offer_session(context, old_message, session)
                    return
                page["image_unavailable"] = True
                page["photo_file_id"] = None
                can_show_photo = False

            if old_is_photo != can_show_photo:
                new_message = await self._send_top_offer_card(
                    chat_id=chat_id,
                    text=text,
                    page=page,
                    reply_markup=nav_markup,
                    context=context,
                    allow_photo=not (old_is_photo and page.get("image_unavailable")),
                )
                await self._delete_top_offer_message(old_message)
                sessions.pop(old_key, None)
                self._save_top_offer_session(context, new_message, session)
            else:
                try:
                    await edit_message.edit_message_text(text=text, reply_markup=nav_markup)
                    self._save_top_offer_session(context, old_message, session)
                except Exception:
                    new_message = await self._send_top_offer_card(
                        chat_id=chat_id,
                        text=text,
                        page=page,
                        reply_markup=nav_markup,
                        context=context,
                        allow_photo=False,
                    )
                    await self._delete_top_offer_message(old_message)
                    sessions.pop(old_key, None)
                    self._save_top_offer_session(context, new_message, session)
        else:
            sent_message = await self._send_top_offer_card(
                chat_id=chat_id,
                text=text,
                page=page,
                reply_markup=nav_markup,
                context=context,
            )
            self._save_top_offer_session(context, sent_message, session)
