from __future__ import annotations

from decimal import Decimal
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from backend.telegram_bots.cashback import calculate_account_totals
from backend.telegram_bots.handlers import (
    CASHBACK_LABELS,
    MarketerBotHandlers,
    build_top_offers_reply_keyboard,
)
from backend.db.repositories import PlatformRepository


class CashbackRepository:
    def __init__(self):
        self.marketer = {
            "modirateur_id": "m1",
            "bot_traking_id": "tracking-m1",
            "chashback_bot": "on",
            "payment_methods": "baridimob,binance,bybit,redotpay",
        }
        self.user = {
            "modirateur_id": "m1",
            "user_id": "42",
            "language": "ar",
            "country": "DZ",
            "cachback": "on",
        }
        self.cashback = []
        self.payments = []
        self.exchange_rate = Decimal("140")
        self.claimed_order = {
            "result": "claimed",
            "order": {"order_id": "order-1", "redemption_fee": "$2.50"},
        }
        self.withdrawal_result = {"status": "created"}

    async def get_marketer(self, modirateur_id):
        return self.marketer if modirateur_id == "m1" else None

    async def get_design_bot(self, modirateur_id, language):
        return None

    async def get_bot_user(self, modirateur_id, user_id):
        return self.user if (modirateur_id, str(user_id)) == ("m1", "42") else None

    async def set_bot_user_cashback(self, modirateur_id, user_id, enabled):
        self.user["cachback"] = "on" if enabled else "off"
        return True

    async def claim_cashback_order(
        self, modirateur_id, order_id, user_id, expected_tracking_id
    ):
        self.claim_args = (
            modirateur_id,
            order_id,
            user_id,
            expected_tracking_id,
        )
        return self.claimed_order

    async def get_cashback_account_data(self, modirateur_id, user_id):
        return {"cashback": self.cashback, "payments": self.payments}

    async def get_admin_exchange_rate(self):
        return self.exchange_rate

    async def create_or_retry_cashback_withdrawal(self, **kwargs):
        self.withdrawal_args = kwargs
        return self.withdrawal_result


def build_handlers(repo):
    return MarketerBotHandlers(
        modirateur_id="m1",
        repo=repo,
        resolver=None,
        product_service=None,
        offer_service=None,
    )


def test_cashback_button_shares_first_row_with_top_offers_only_when_enabled():
    hidden = build_top_offers_reply_keyboard("ar")
    shown = build_top_offers_reply_keyboard("en", cashback_enabled=True)

    assert [button.text for button in hidden.keyboard[0]] == ["أبرز العروض"]
    assert [button.text for button in shown.keyboard[0]] == [
        "Cashback",
        "Top Offers",
    ]


def test_cashback_account_totals_include_cancelled_dzd_withdrawal_in_usd():
    totals = calculate_account_totals(
        [
            {"order_id": "p1", "status": "pending", "redemption_fee": "$1.25"},
            {"order_id": "c1", "status": "processing", "redemption_fee": "$3.50"},
        ],
        [
            {
                "order_ids": "old-1,old-2",
                "payment_method": "baridimob",
                "total_withdrawals": Decimal("665"),
                "status": "cancellation",
            },
            {
                "order_ids": "ignored",
                "payment_method": "binance",
                "total_withdrawals": Decimal("10"),
                "status": "pending",
            },
        ],
        Decimal("133"),
    )

    assert totals["pending_count"] == 1
    assert totals["pending_amount"] == Decimal("1.25")
    assert totals["confirmed_count"] == 3
    assert totals["confirmed_amount"] == Decimal("8.50")
    assert totals["exchange_rate_missing"] is False


@pytest.mark.asyncio
async def test_cashback_registration_confirmation_updates_only_bot_user_flag():
    repo = CashbackRepository()
    repo.user["cachback"] = "off"
    handlers = build_handlers(repo)
    query = SimpleNamespace(
        data="cashback:register:yes",
        answer=AsyncMock(),
        edit_message_text=AsyncMock(),
        message=SimpleNamespace(chat_id=42),
    )
    context = SimpleNamespace(user_data={}, bot=SimpleNamespace(send_message=AsyncMock()))

    await handlers.handle_cashback_callback(
        SimpleNamespace(
            callback_query=query,
            effective_user=SimpleNamespace(id=42),
        ),
        context,
    )

    assert repo.user["cachback"] == "on"
    assert "تم التسجيل بنجاح" in query.edit_message_text.await_args.kwargs["text"]


@pytest.mark.asyncio
async def test_cashback_order_input_checks_the_bot_tracking_id_and_shows_actions():
    repo = CashbackRepository()
    handlers = build_handlers(repo)
    message = SimpleNamespace(
        chat_id=42,
        text="order-1",
        reply_text=AsyncMock(),
    )
    update = SimpleNamespace(
        message=message,
        effective_user=SimpleNamespace(id=42),
    )
    context = SimpleNamespace(user_data={"cashback_state": "waiting_order_id"})

    await handlers.handle_text_message(update, context)

    assert repo.claim_args == ("m1", "order-1", "42", "tracking-m1")
    assert message.reply_text.await_args.kwargs["reply_markup"] is not None
    assert "أرسل رقم الطلب" in CASHBACK_LABELS["ar"]["enter_order"]
    assert "تمت إضافة طلبك للاسترداد" in message.reply_text.await_args.args[0]
    assert "cashback_state" not in context.user_data


@pytest.mark.asyncio
async def test_cashback_add_prompt_does_not_attach_order_action_buttons():
    repo = CashbackRepository()
    handlers = build_handlers(repo)
    query = SimpleNamespace(
        data="cashback:add",
        answer=AsyncMock(),
        edit_message_text=AsyncMock(),
        message=SimpleNamespace(chat_id=42, message_id=10),
    )
    bot = SimpleNamespace(send_message=AsyncMock())
    context = SimpleNamespace(user_data={}, bot=bot)

    await handlers.handle_cashback_callback(
        SimpleNamespace(
            callback_query=query,
            effective_user=SimpleNamespace(id=42),
        ),
        context,
    )

    edited = query.edit_message_text.await_args.kwargs
    assert edited["text"] == CASHBACK_LABELS["ar"]["enter_order"]
    assert edited["reply_markup"] is None
    bot.send_message.assert_not_awaited()


@pytest.mark.asyncio
async def test_cashback_reply_button_always_sends_a_new_message():
    repo = CashbackRepository()
    handlers = build_handlers(repo)

    first_message = SimpleNamespace(
        chat_id=42,
        text="استرداد الأموال",
        reply_text=AsyncMock(
            return_value=SimpleNamespace(chat_id=42, message_id=901)
        ),
    )
    first_context = SimpleNamespace(
        user_data={},
        bot=SimpleNamespace(send_message=AsyncMock()),
    )
    user = SimpleNamespace(id=42)
    await handlers.handle_text_message(
        SimpleNamespace(message=first_message, effective_user=user),
        first_context,
    )

    second_message = SimpleNamespace(
        chat_id=42,
        text="استرداد الأموال",
        reply_text=AsyncMock(
            return_value=SimpleNamespace(chat_id=42, message_id=902)
        ),
    )
    second_bot = SimpleNamespace(
        edit_message_text=AsyncMock(),
        send_message=AsyncMock(),
    )
    second_context = SimpleNamespace(user_data={}, bot=second_bot)
    await handlers.handle_text_message(
        SimpleNamespace(message=second_message, effective_user=user),
        second_context,
    )

    second_message.reply_text.assert_awaited_once()
    second_bot.send_message.assert_not_awaited()
    second_bot.edit_message_text.assert_not_awaited()
    assert handlers._cashback_screen_messages[(42, "42")] == 902


@pytest.mark.asyncio
async def test_other_cashback_callback_cancels_pending_order_input_in_place():
    repo = CashbackRepository()
    handlers = build_handlers(repo)
    query = SimpleNamespace(
        data="cashback:account",
        answer=AsyncMock(),
        edit_message_text=AsyncMock(),
        message=SimpleNamespace(chat_id=42, message_id=10),
    )
    context = SimpleNamespace(
        user_data={"cashback_state": "waiting_order_id"},
        bot=SimpleNamespace(send_message=AsyncMock()),
    )

    await handlers.handle_cashback_callback(
        SimpleNamespace(
            callback_query=query,
            effective_user=SimpleNamespace(id=42),
        ),
        context,
    )

    assert "cashback_state" not in context.user_data
    assert query.edit_message_text.await_count == 1
    assert "تفاصيل طلباتك المسجلة" in query.edit_message_text.await_args.kwargs["text"]


@pytest.mark.asyncio
async def test_cashback_back_button_returns_to_account_details_in_same_message():
    repo = CashbackRepository()
    handlers = build_handlers(repo)
    query = SimpleNamespace(
        data="cashback:back:account",
        answer=AsyncMock(),
        edit_message_text=AsyncMock(),
        message=SimpleNamespace(chat_id=42, message_id=10),
    )
    context = SimpleNamespace(
        user_data={
            "cashback_state": "waiting_account_number",
            "cashback_payment_method": "bybit",
        },
        bot=SimpleNamespace(send_message=AsyncMock()),
    )

    await handlers.handle_cashback_callback(
        SimpleNamespace(
            callback_query=query,
            effective_user=SimpleNamespace(id=42),
        ),
        context,
    )

    assert "cashback_state" not in context.user_data
    assert "cashback_payment_method" not in context.user_data
    assert query.edit_message_text.await_count == 1
    assert "تفاصيل طلباتك المسجلة" in query.edit_message_text.await_args.kwargs["text"]


@pytest.mark.asyncio
async def test_withdrawal_details_screen_has_back_button():
    repo = CashbackRepository()
    repo.payments = [{
        "order_ids": "old-order",
        "payment_method": "bybit",
        "account_number": "account-42",
        "total_withdrawals": Decimal("5"),
        "status": "cancellation",
    }]
    handlers = build_handlers(repo)
    bot = SimpleNamespace(send_message=AsyncMock())
    context = SimpleNamespace(user_data={}, bot=bot)

    await handlers._send_cashback_withdrawals(
        chat_id=42,
        user_id="42",
        language="ar",
        context=context,
    )

    back_button = bot.send_message.await_args.kwargs["reply_markup"].inline_keyboard[0][0]
    assert back_button.text == "رجوع"
    assert back_button.callback_data == "cashback:back:account"


@pytest.mark.asyncio
async def test_withdrawal_details_screen_shows_identical_records_as_one_request():
    repo = CashbackRepository()
    duplicate_payment = {
        "order_ids": "old-order-1,old-order-2",
        "payment_method": "bybit",
        "account_number": "account-42",
        "total_withdrawals": Decimal("7"),
        "status": "pending",
        "date_request": "2026-12-21 12:00",
        "date_payment": None,
    }
    repo.payments = [duplicate_payment, duplicate_payment.copy()]
    handlers = build_handlers(repo)
    bot = SimpleNamespace(send_message=AsyncMock())
    context = SimpleNamespace(user_data={}, bot=bot)

    await handlers._send_cashback_withdrawals(
        chat_id=42,
        user_id="42",
        language="ar",
        context=context,
    )

    rendered_text = bot.send_message.await_args.kwargs["text"]
    assert rendered_text.count("\n1.") == 1
    assert "\n2." not in rendered_text


@pytest.mark.asyncio
async def test_withdrawal_details_callback_edits_current_message_and_has_back():
    repo = CashbackRepository()
    repo.payments = [{
        "order_ids": "old-order",
        "payment_method": "bybit",
        "account_number": "account-42",
        "total_withdrawals": Decimal("5"),
        "status": "cancellation",
    }]
    handlers = build_handlers(repo)
    query = SimpleNamespace(
        data="cashback:withdrawals",
        answer=AsyncMock(),
        edit_message_text=AsyncMock(),
        message=SimpleNamespace(chat_id=42, message_id=10),
    )
    context = SimpleNamespace(
        user_data={},
        bot=SimpleNamespace(send_message=AsyncMock()),
    )

    await handlers.handle_cashback_callback(
        SimpleNamespace(
            callback_query=query,
            effective_user=SimpleNamespace(id=42),
        ),
        context,
    )

    assert "تفاصيل طلبات السحب" in query.edit_message_text.await_args.kwargs["text"]
    button = query.edit_message_text.await_args.kwargs["reply_markup"].inline_keyboard[0][0]
    assert button.callback_data == "cashback:back:account"
    context.bot.send_message.assert_not_awaited()


@pytest.mark.asyncio
async def test_withdraw_callback_edits_current_message_and_adds_back_button():
    repo = CashbackRepository()
    repo.cashback = [
        {"order_id": "o1", "status": "processing", "redemption_fee": "$5.50"}
    ]
    handlers = build_handlers(repo)
    query = SimpleNamespace(
        data="cashback:withdraw",
        answer=AsyncMock(),
        edit_message_text=AsyncMock(),
        message=SimpleNamespace(chat_id=42, message_id=10),
    )
    context = SimpleNamespace(
        user_data={},
        bot=SimpleNamespace(send_message=AsyncMock()),
    )

    await handlers.handle_cashback_callback(
        SimpleNamespace(
            callback_query=query,
            effective_user=SimpleNamespace(id=42),
        ),
        context,
    )

    assert query.edit_message_text.await_args.kwargs["text"] == "اختر طريقة السحب:"
    markup = query.edit_message_text.await_args.kwargs["reply_markup"]
    back_button = markup.inline_keyboard[-1][0]
    assert back_button.text == "رجوع"
    assert back_button.callback_data == "cashback:back:account"
    context.bot.send_message.assert_not_awaited()


@pytest.mark.asyncio
async def test_top_offers_reply_button_cancels_pending_order_input():
    repo = CashbackRepository()
    handlers = build_handlers(repo)
    handlers._send_top_offers_page = AsyncMock()
    update = SimpleNamespace(
        message=SimpleNamespace(chat_id=42, text="أبرز العروض"),
        effective_user=SimpleNamespace(id=42),
    )
    context = SimpleNamespace(user_data={"cashback_state": "waiting_order_id"})

    await handlers.handle_text_message(update, context)

    assert "cashback_state" not in context.user_data
    handlers._send_top_offers_page.assert_awaited_once()


@pytest.mark.asyncio
async def test_aliexpress_link_cancels_pending_order_input_and_continues_product_flow():
    repo = CashbackRepository()
    handlers = build_handlers(repo)
    handlers._resolver = SimpleNamespace(
        resolve=AsyncMock(return_value=SimpleNamespace(effective_modirateur_id="m1"))
    )
    handlers._enqueue_link = AsyncMock()
    update = SimpleNamespace(
        message=SimpleNamespace(
            chat_id=42,
            text="https://www.aliexpress.com/item/1005001234567890.html",
        ),
        effective_user=SimpleNamespace(id=42, full_name="Test User"),
    )
    context = SimpleNamespace(user_data={"cashback_state": "waiting_order_id"})

    await handlers.handle_text_message(update, context)

    assert "cashback_state" not in context.user_data
    handlers._enqueue_link.assert_awaited_once()
    assert handlers._enqueue_link.await_args.kwargs["url"] == update.message.text


def test_cashback_wrong_bot_message_is_updated_in_both_languages():
    assert CASHBACK_LABELS["ar"]["wrong_bot"] == (
        "طلبك لم يتم عبر البوت، قم باضافة طلب اخر…"
    )
    assert CASHBACK_LABELS["en"]["wrong_bot"] == (
        "This order was not made through this bot. Please add another order…"
    )


class CashbackClaimConnection:
    def __init__(self):
        self.calls = []

    @asynccontextmanager
    async def transaction(self):
        yield

    async def fetchrow(self, query, *args):
        self.calls.append((query, args))
        if 'SELECT ctid AS "_row_ctid"' in query:
            return {
                "_row_ctid": (0, 4),
                "order_id": "order-1",
                "traking_id": "tracking-m1",
                "status": "pending",
                "user_id": "",
                "redemption_fee": "$2.50",
            }
        if query.lstrip().startswith('UPDATE "cashback"'):
            assert args == ("42", (0, 4))
            return {
                "order_id": "order-1",
                "traking_id": "tracking-m1",
                "status": "pending",
                "user_id": "42",
                "redemption_fee": "$2.50",
            }
        raise AssertionError(f"Unexpected query: {query}")


class CashbackClaimPool:
    def __init__(self, connection):
        self.connection = connection

    @asynccontextmanager
    async def acquire(self):
        yield self.connection


@pytest.mark.asyncio
async def test_claim_cashback_order_binds_native_ctid_value():
    connection = CashbackClaimConnection()
    repo = PlatformRepository(CashbackClaimPool(connection))

    result = await repo.claim_cashback_order(
        "m1",
        "order-1",
        "42",
        "tracking-m1",
    )

    assert result["result"] == "claimed"
    select_query, _ = connection.calls[0]
    update_query, update_args = connection.calls[1]
    assert 'SELECT ctid AS "_row_ctid"' in select_query
    assert "WHERE ctid = $2" in update_query
    assert "::tid" not in update_query
    assert update_args == ("42", (0, 4))


class CashbackWithdrawalRetryConnection:
    def __init__(self, cancelled_rows=None):
        self.execute_calls = []
        self.cancelled_rows = cancelled_rows or [{
            "_row_ctid": (0, 4),
            "order_ids": "old-order",
            "payment_method": "binance",
            "total_withdrawals": Decimal("5.00"),
            "status": "cancellation",
        }]

    @asynccontextmanager
    async def transaction(self):
        yield

    async def fetchrow(self, query, *args):
        assert "status" in query and "'pending'" in query
        return None

    async def fetch(self, query, *args):
        if '"payment_users"' in query:
            return self.cancelled_rows
        if '"cashback"' in query:
            return [{
                "order_id": "new-order",
                "redemption_fee": "$2.00",
            }]
        raise AssertionError(f"Unexpected query: {query}")

    async def fetchval(self, query, *args):
        return Decimal("140")

    async def execute(self, query, *args):
        self.execute_calls.append((query, args))
        return "UPDATE 1"


class CashbackWithdrawalRetryPool:
    def __init__(self, connection):
        self.connection = connection

    @asynccontextmanager
    async def acquire(self):
        yield self.connection


@pytest.mark.asyncio
async def test_retry_cashback_withdrawal_reuses_cancelled_row_with_native_ctid():
    connection = CashbackWithdrawalRetryConnection()
    repo = PlatformRepository(CashbackWithdrawalRetryPool(connection))

    result = await repo.create_or_retry_cashback_withdrawal(
        modirateur_id="m1",
        user_id="42",
        payment_method="binance",
        account_number="account-42",
    )

    assert result["status"] == "created"
    assert result["reused_cancelled_row"] is True
    assert result["order_ids"] == ["old-order", "new-order"]
    payment_update, payment_args = connection.execute_calls[0]
    assert '"status" = \'pending\'' in payment_update
    assert "WHERE ctid = $6" in payment_update
    assert "::tid" not in payment_update
    assert payment_args[:4] == (
        "old-order,new-order",
        "binance",
        "account-42",
        Decimal("7.00"),
    )
    assert payment_args[5] == (0, 4)
    assert connection.execute_calls[1][1] == ("m1", "42", ["new-order"])


@pytest.mark.asyncio
async def test_retry_cashback_withdrawal_merges_cancelled_rows_into_one():
    connection = CashbackWithdrawalRetryConnection(
        cancelled_rows=[
            {
                "_row_ctid": (0, 4),
                "order_ids": "old-order-1",
                "payment_method": "binance",
                "total_withdrawals": Decimal("5.00"),
                "status": "cancellation",
            },
            {
                "_row_ctid": (0, 5),
                "order_ids": "old-order-2",
                "payment_method": "binance",
                "total_withdrawals": Decimal("4.00"),
                "status": "cancellation",
            },
        ]
    )
    repo = PlatformRepository(CashbackWithdrawalRetryPool(connection))

    result = await repo.create_or_retry_cashback_withdrawal(
        modirateur_id="m1",
        user_id="42",
        payment_method="binance",
        account_number="new-account-42",
    )

    assert result["status"] == "created"
    assert result["reused_cancelled_rows"] == 2
    assert result["order_ids"] == ["old-order-1", "old-order-2", "new-order"]
    update_query, update_args = connection.execute_calls[0]
    delete_query, delete_args = connection.execute_calls[1]
    assert "WHERE ctid = $6" in update_query
    assert update_args[5] == (0, 4)
    assert delete_query == 'DELETE FROM "payment_users" WHERE ctid = $1'
    assert delete_args == ((0, 5),)
    assert update_args[:4] == (
        "old-order-1,old-order-2,new-order",
        "binance",
        "new-account-42",
        Decimal("11.00"),
    )
    assert connection.execute_calls[2][1] == ("m1", "42", ["new-order"])


@pytest.mark.asyncio
async def test_retry_cashback_withdrawal_does_not_double_count_duplicate_cancelled_rows():
    duplicate_row = {
        "order_ids": "old-order",
        "payment_method": "binance",
        "total_withdrawals": Decimal("5.00"),
        "status": "cancellation",
    }
    connection = CashbackWithdrawalRetryConnection(
        cancelled_rows=[
            {"_row_ctid": (0, 4), **duplicate_row},
            {"_row_ctid": (0, 5), **duplicate_row},
        ]
    )
    repo = PlatformRepository(CashbackWithdrawalRetryPool(connection))

    result = await repo.create_or_retry_cashback_withdrawal(
        modirateur_id="m1",
        user_id="42",
        payment_method="binance",
        account_number="account-42",
    )

    assert result["status"] == "created"
    assert result["total_usd"] == Decimal("7.00")
    assert result["order_ids"] == ["old-order", "new-order"]
    assert len(connection.execute_calls) == 3
    assert connection.execute_calls[0][1][:4] == (
        "old-order,new-order",
        "binance",
        "account-42",
        Decimal("7.00"),
    )
    assert connection.execute_calls[1][0] == 'DELETE FROM "payment_users" WHERE ctid = $1'


def test_cashback_account_totals_deduplicate_cancelled_withdrawal_records():
    duplicate_cancellation = {
        "order_ids": "old-order-1,old-order-2",
        "payment_method": "binance",
        "total_withdrawals": Decimal("7.00"),
        "status": "cancellation",
    }
    totals = calculate_account_totals(
        [],
        [duplicate_cancellation, duplicate_cancellation.copy()],
        Decimal("140"),
    )

    assert totals["cancelled_count"] == 2
    assert totals["cancelled_amount"] == Decimal("7.00")
    assert totals["confirmed_amount"] == Decimal("7.00")


@pytest.mark.asyncio
async def test_cashback_baridi_prompt_uses_converted_dinar_total():
    repo = CashbackRepository()
    repo.cashback = [
        {"order_id": "o1", "status": "processing", "redemption_fee": "$5.50"}
    ]
    handlers = build_handlers(repo)
    query = SimpleNamespace(
        data="cashback:method:baridimob",
        answer=AsyncMock(),
        edit_message_text=AsyncMock(),
        message=SimpleNamespace(chat_id=42, message_id=10),
    )
    bot = SimpleNamespace(send_message=AsyncMock())
    context = SimpleNamespace(user_data={}, bot=bot)

    await handlers.handle_cashback_callback(
        SimpleNamespace(
            callback_query=query,
            effective_user=SimpleNamespace(id=42),
        ),
        context,
    )

    assert "770.00 دج" in query.edit_message_text.await_args.kwargs["text"]
    back_button = query.edit_message_text.await_args.kwargs["reply_markup"].inline_keyboard[0][0]
    assert back_button.text == "رجوع"
    assert back_button.callback_data == "cashback:back:account"
    assert context.user_data["cashback_state"] == "waiting_account_number"
    assert context.user_data["cashback_payment_method"] == "baridimob"


@pytest.mark.asyncio
async def test_account_details_restores_cancelled_withdrawal_and_exposes_actions():
    repo = CashbackRepository()
    repo.cashback = [
        {"order_id": "new-order", "status": "processing", "redemption_fee": "$1.50"}
    ]
    repo.payments = [{
        "order_ids": "old-1,old-2",
        "payment_method": "baridimob",
        "total_withdrawals": Decimal("490"),
        "status": "cancellation",
    }]
    handlers = build_handlers(repo)
    bot = SimpleNamespace(send_message=AsyncMock())
    context = SimpleNamespace(user_data={}, bot=bot)

    await handlers._send_cashback_account_details(
        chat_id=42,
        user_id="42",
        language="ar",
        context=context,
    )

    sent = bot.send_message.await_args.kwargs
    assert "3 طلبات" in sent["text"]
    assert "$5.00" in sent["text"]
    row_labels = [
        button.text
        for row in sent["reply_markup"].inline_keyboard
        for button in row
    ]
    assert "سحب" in row_labels
    assert "تفاصيل السحب" in row_labels


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("language", "configured_methods", "expected", "excluded"),
    [
        ("ar", "bybit,binance", "بايبيت, بايننس", "بريدي موب"),
        ("en", "redotpay", "RedotPay", "Baridi Mob"),
    ],
)
async def test_account_summary_uses_only_marketer_payment_methods(
    language,
    configured_methods,
    expected,
    excluded,
):
    repo = CashbackRepository()
    repo.marketer["payment_methods"] = configured_methods
    handlers = build_handlers(repo)
    bot = SimpleNamespace(send_message=AsyncMock())
    context = SimpleNamespace(user_data={}, bot=bot)

    await handlers._send_cashback_account_details(
        chat_id=42,
        user_id="42",
        language=language,
        context=context,
    )

    summary = bot.send_message.await_args.kwargs["text"]
    assert expected in summary
    assert excluded not in summary


@pytest.mark.asyncio
async def test_withdrawal_account_input_calls_tenant_scoped_repository_and_clears_state():
    repo = CashbackRepository()
    handlers = build_handlers(repo)
    message = SimpleNamespace(
        chat_id=42,
        text="account@example.com",
        reply_text=AsyncMock(),
    )
    update = SimpleNamespace(
        message=message,
        effective_user=SimpleNamespace(id=42),
    )
    context = SimpleNamespace(
        user_data={
            "cashback_state": "waiting_account_number",
            "cashback_payment_method": "bybit",
        }
    )

    await handlers.handle_text_message(update, context)

    assert repo.withdrawal_args == {
        "modirateur_id": "m1",
        "user_id": "42",
        "payment_method": "bybit",
        "account_number": "account@example.com",
    }
    assert "cashback_state" not in context.user_data
    assert "cashback_payment_method" not in context.user_data
    assert "تم إرسال طلب السحب" in message.reply_text.await_args.args[0]
