from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes

from config import ADMIN_IDS, WITHDRAW_LOG_CHAT_ID, WITHDRAW_LOG_PROMO
from database import (
    get_pending_withdraw_requests,
    get_withdraw_request_by_id,
    approve_withdraw_request,
    reject_withdraw_request,
    set_admin_action_session,
    get_admin_action_session,
    clear_admin_action_session,
    get_user_by_id,
)
from handlers.menu import get_admin_menu_keyboard
from handlers.dynamic_text import render_dynamic_text


def build_withdraw_action_keyboard(request_id: int):
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✅ Approve", callback_data=f"wd_approve:{request_id}"),
            InlineKeyboardButton("❌ Reject", callback_data=f"wd_reject:{request_id}"),
        ]
    ])


def mask_account_number(value: str) -> str:
    value = str(value or "").strip()
    if len(value) <= 7:
        return value
    first_part = value[:5]
    last_part = value[-2:]
    middle_len = len(value) - 7
    return f"{first_part}{'*' * middle_len}{last_part}"


def try_extract_trx_id(text: str):
    if not text:
        return ""

    lines = [line.strip() for line in str(text).splitlines() if line.strip()]

    for line in lines:
        upper = line.upper()
        if upper.startswith("TRX:") or upper.startswith("TRX ID:") or upper.startswith("TXID:"):
            return line.split(":", 1)[1].strip() if ":" in line else ""

    return ""


def build_request_extra_data(request, text: str):
    return {
        "withdraw_amount": f"{float(request['amount']):.2f}",
        "withdraw_method": f"{request['method']} - {request['withdraw_type'] or 'N/A'}",
        "withdraw_number": request["account_number"],
        "trx_id": try_extract_trx_id(text),
        "note": text,
    }


async def send_withdraw_log(context: ContextTypes.DEFAULT_TYPE, request, result, action: str, admin_id: int):
    try:
        user_row = get_user_by_id(request["user_id"])
        user_name = user_row["full_name"] if user_row else "Unknown User"
        masked_account = mask_account_number(result["account_number"])

        text = (
            "💳 Withdraw Log\n\n"
            f"📌 Action: {action}\n"
            f"🆔 Request ID: {result['request_id']}\n"
            f"👤 User ID: {result['user_id']}\n"
            f"👤 Name: {user_name}\n"
            f"🏦 Method: {result['method']}\n"
            f"📂 Type: {result['withdraw_type'] or 'N/A'}\n"
            f"💵 Request Amount: ৳ {result['amount']:.2f}\n"
            f"💸 Fee: ৳ {result['fee_amount']:.2f}\n"
            f"✅ Net Payout: ৳ {result['net_amount']:.2f}\n"
            f"💳 Account / Wallet: {masked_account}\n"
        )

        if result.get("usdt_amount") is not None:
            text += f"💎 USDT Amount: {result['usdt_amount']:.8f} USDT\n"

        if action == "Approved":
            if result.get("trx_id"):
                text += f"🔖 TRX ID: {result['trx_id']}\n"
            if result.get("admin_message"):
                text += f"📝 Admin Message:\n{result['admin_message']}\n"
        else:
            if result.get("reject_reason"):
                text += f"❌ Reject Reason:\n{result['reject_reason']}\n"

        text += f"\n{WITHDRAW_LOG_PROMO}"

        await context.bot.send_message(
            chat_id=WITHDRAW_LOG_CHAT_ID,
            text=text,
            parse_mode="Markdown"
        )
    except Exception:
        pass


async def withdraw_requests_panel_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_id = update.effective_user.id

    if telegram_id not in ADMIN_IDS:
        await update.message.reply_text("❌ Access Denied")
        return

    rows = get_pending_withdraw_requests(limit=20)

    if not rows:
        await update.message.reply_text(
            "💳 Withdraw Requests\n\nNo pending withdraw request found.",
            reply_markup=get_admin_menu_keyboard()
        )
        return

    await update.message.reply_text(
        "💳 Pending Withdraw Requests\n\nLatest pending requests are shown below.",
        reply_markup=get_admin_menu_keyboard()
    )

    for row in rows:
        username_text = f"@{row['username']}" if row["username"] else "Not Set"

        text = (
            "💸 Withdraw Request\n\n"
            f"🆔 Request ID: {row['id']}\n"
            f"👤 Name: {row['full_name']}\n"
            f"🔗 Username: {username_text}\n"
            f"👥 User ID: {row['user_id']}\n"
            f"🏦 Method: {row['method']}\n"
            f"📂 Type: {row['withdraw_type'] or 'N/A'}\n"
            f"💵 Request Amount: ৳ {float(row['amount']):.2f}\n"
            f"💸 Fee: ৳ {float(row['fee_amount'] or 0):.2f}\n"
            f"✅ Net Payout: ৳ {float(row['net_amount'] or 0):.2f}\n"
            f"💰 Balance Before: ৳ {float(row['balance_before'] or 0):.2f}\n"
            f"💰 Balance After: ৳ {float(row['balance_after'] or 0):.2f}\n"
            f"💳 Account / Wallet: `{row['account_number']}`\n"
            f"📅 Created: {row['created_at']}\n"
            f"📌 Status: {row['status'].title()}"
        )

        if row["usdt_amount"] is not None:
            text += f"\n💎 USDT Amount: {float(row['usdt_amount']):.8f} USDT"

        await update.message.reply_text(
            text,
            reply_markup=build_withdraw_action_keyboard(row["id"]),
            parse_mode="Markdown"
        )


async def withdraw_approve_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    telegram_id = query.from_user.id

    if telegram_id not in ADMIN_IDS:
        await query.message.reply_text("❌ Access Denied")
        return

    data = query.data or ""
    parts = data.split(":")
    if len(parts) != 2:
        await query.message.reply_text("❌ Invalid action")
        return

    request_id = int(parts[1])
    request = get_withdraw_request_by_id(request_id)

    if not request:
        await query.message.reply_text("❌ Request not found")
        return

    if request["status"] != "pending":
        await query.message.reply_text(
            f"⚠️ This request is already processed as {request['status']}."
        )
        return

    set_admin_action_session(
        admin_telegram_id=telegram_id,
        action_type="withdraw_admin_approve_message",
        target_user_id=request["user_id"],
        target_username=str(request_id)
    )

    await query.message.reply_text(
        "✅ Approve Withdraw\n\n"
        f"🆔 Request ID: {request['id']}\n"
        f"🏦 Method: {request['method']}\n"
        f"📂 Type: {request['withdraw_type'] or 'N/A'}\n"
        f"💵 Request Amount: ৳ {float(request['amount']):.2f}\n"
        f"💸 Fee: ৳ {float(request['fee_amount'] or 0):.2f}\n"
        f"✅ Net Payout: ৳ {float(request['net_amount'] or 0):.2f}\n"
        f"💳 Account / Wallet: {request['account_number']}\n\n"
        "এখন approval message লিখে পাঠান。\n\n"
        "Dynamic variables use করতে পারবেন:\n"
        "{name}\n{balance}\n{withdraw_amount}\n{withdraw_method}\n{withdraw_number}\n{trx_id}"
    )

async def withdraw_reject_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    telegram_id = query.from_user.id

    if telegram_id not in ADMIN_IDS:
        await query.message.reply_text("❌ Access Denied")
        return

    data = query.data or ""
    parts = data.split(":")
    if len(parts) != 2:
        await query.message.reply_text("❌ Invalid action")
        return

    request_id = int(parts[1])
    request = get_withdraw_request_by_id(request_id)

    if not request:
        await query.message.reply_text("❌ Request not found")
        return

    if request["status"] != "pending":
        await query.message.reply_text(
            f"⚠️ This request is already processed as {request['status']}."
        )
        return

    set_admin_action_session(
        admin_telegram_id=telegram_id,
        action_type="withdraw_admin_reject_reason",
        target_user_id=request["user_id"],
        target_username=str(request_id)
    )

    await query.message.reply_text(
        "❌ Reject Withdraw\n\n"
        f"🆔 Request ID: {request['id']}\n"
        f"🏦 Method: {request['method']}\n"
        f"📂 Type: {request['withdraw_type'] or 'N/A'}\n"
        f"💵 Request Amount: ৳ {float(request['amount']):.2f}\n"
        f"💳 Account / Wallet: {request['account_number']}\n\n"
        "এখন reject reason লিখে পাঠান。\n\n"
        "Dynamic variables use করতে পারবেন:\n"
        "{name}\n{balance}\n{withdraw_amount}\n{withdraw_method}\n{withdraw_number}"
    )

async def process_admin_withdraw_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_id = update.effective_user.id

    if telegram_id not in ADMIN_IDS:
        return False

    session = get_admin_action_session(telegram_id)
    if not session:
        return False

    action_type = session["action_type"]
    if action_type not in {"withdraw_admin_approve_message", "withdraw_admin_reject_reason"}:
        return False

    text = (update.message.text or "").strip()
    request_id = int(session["target_username"])
    request = get_withdraw_request_by_id(request_id)

    if not request:
        clear_admin_action_session(telegram_id)
        await update.message.reply_text(
            "❌ Request not found",
            reply_markup=get_admin_menu_keyboard()
        )
        return True

    extra_data = build_request_extra_data(request, text)

    if action_type == "withdraw_admin_approve_message":
        rendered_message = render_dynamic_text(
            text=text,
            user_id=request["user_id"],
            extra_data=extra_data
        )

        result = approve_withdraw_request(
            request_id=request_id,
            admin_id=telegram_id,
            admin_message=rendered_message,
            trx_id=extra_data["trx_id"]
        )

        clear_admin_action_session(telegram_id)

        if "error" in result:
            await update.message.reply_text(
                "❌ Withdraw approve failed",
                reply_markup=get_admin_menu_keyboard()
            )
            return True

        user_message = (
            "✅ Withdraw Approved\n\n"
            f"🆔 Request ID: {result['request_id']}\n"
            f"🏦 Method: {result['method']}\n"
            f"📂 Type: {result['withdraw_type'] or 'N/A'}\n"
            f"💵 Request Amount: ৳ {result['amount']:.2f}\n"
            f"💸 Fee: ৳ {result['fee_amount']:.2f}\n"
            f"✅ Net Payout: ৳ {result['net_amount']:.2f}\n"
            f"💰 Balance Before: ৳ {result['balance_before']:.2f}\n"
            f"💰 Balance After: ৳ {result['balance_after']:.2f}\n"
            f"💳 Account / Wallet: `{result['account_number']}`\n"
        )

        if result["usdt_amount"] is not None:
            user_message += f"💎 USDT Amount: {result['usdt_amount']:.8f} USDT\n"

        if result["trx_id"]:
            user_message += f"🔖 TRX ID: {result['trx_id']}\n"

        if rendered_message:
            user_message += f"\n📝 Message:\n{rendered_message}"

        try:
            await context.bot.send_message(
                chat_id=request["telegram_id"],
                text=user_message,
                parse_mode="Markdown"
            )
        except Exception:
            pass

        await send_withdraw_log(context, request, result, "Approved", telegram_id)

        await update.message.reply_text(
            "✅ Withdraw Approved Successfully",
            reply_markup=get_admin_menu_keyboard()
        )
        return True

    if action_type == "withdraw_admin_reject_reason":
        rendered_reason = render_dynamic_text(
            text=text,
            user_id=request["user_id"],
            extra_data=extra_data
        )

        result = reject_withdraw_request(
            request_id=request_id,
            admin_id=telegram_id,
            reject_reason=rendered_reason
        )

        clear_admin_action_session(telegram_id)

        if "error" in result:
            await update.message.reply_text(
                "❌ Withdraw reject failed",
                reply_markup=get_admin_menu_keyboard()
            )
            return True

        user_message = (
            "❌ Withdraw Rejected\n\n"
            f"🆔 Request ID: {result['request_id']}\n"
            f"🏦 Method: {result['method']}\n"
            f"📂 Type: {result['withdraw_type'] or 'N/A'}\n"
            f"💵 Request Amount: ৳ {result['amount']:.2f}\n"
            f"💸 Fee: ৳ {result['fee_amount']:.2f}\n"
            f"✅ Net Payout: ৳ {result['net_amount']:.2f}\n"
            f"💰 Balance Before: ৳ {result['balance_before']:.2f}\n"
            f"💰 Balance After: ৳ {result['balance_after']:.2f}\n"
            f"💳 Account / Wallet: `{result['account_number']}`\n"
        )

        if result["usdt_amount"] is not None:
            user_message += f"💎 USDT Amount: {result['usdt_amount']:.8f} USDT\n"

        if rendered_reason:
            user_message += f"\n📌 Reason:\n{rendered_reason}"

        try:
            await context.bot.send_message(
                chat_id=request["telegram_id"],
                text=user_message,
                parse_mode="Markdown"
            )
        except Exception:
            pass

        await send_withdraw_log(context, request, result, "Rejected", telegram_id)

        await update.message.reply_text(
            "✅ Withdraw Rejected Successfully",
            reply_markup=get_admin_menu_keyboard()
        )
        return True

    return False