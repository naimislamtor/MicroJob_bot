from telegram import Update, ReplyKeyboardMarkup
from telegram.ext import ContextTypes

from config import ADMIN_IDS
from database import (
    get_user_by_telegram_id,
    get_balance_by_user_id,
    has_pending_withdraw_request,
    create_withdraw_request,
    get_withdraw_history_by_user_id,
    set_admin_action_session,
    get_admin_action_session,
    clear_admin_action_session,
    calculate_withdraw_preview,
    is_user_banned,
)
from handlers.menu import get_main_menu_keyboard


def get_withdraw_menu_keyboard():
    keyboard = [
        ["💸 New Withdraw", "📜 Withdraw History"],
        ["🏠 Main Menu"]
    ]
    return ReplyKeyboardMarkup(
        keyboard,
        resize_keyboard=True,
        one_time_keyboard=False
    )


def get_withdraw_method_keyboard():
    keyboard = [
        ["Bkash", "Nagad"],
        ["Rocket", "Binance"],
        ["❌ Cancel Withdraw"]
    ]
    return ReplyKeyboardMarkup(
        keyboard,
        resize_keyboard=True,
        one_time_keyboard=False
    )


def get_withdraw_type_keyboard(method, main_balance=0.0):
    if method == "Binance":
        keyboard = [
            ["USDT"],
            ["❌ Cancel Withdraw"]
        ]
    else:
        first_row = ["Mobile Recharge"]
        if main_balance >= 100:
            first_row.append("Send Money")

        keyboard = [
            first_row,
            ["❌ Cancel Withdraw"]
        ]

    return ReplyKeyboardMarkup(
        keyboard,
        resize_keyboard=True,
        one_time_keyboard=False
    )


async def withdraw_panel_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user
    telegram_id = telegram_user.id

    user = get_user_by_telegram_id(telegram_id)
    if not user:
        await update.message.reply_text(
            "❌ User not found. Please use /start"
        )
        return

    # Check if user is banned
    if is_user_banned(user["id"]):
        await update.message.reply_text(
            "🚫 Account Restricted\n\n"
            "Your account is currently banned.\n"
            "You cannot use withdraw right now.",
            reply_markup=get_main_menu_keyboard(telegram_id)
        )
        return

    balance = get_balance_by_user_id(user["id"])
    main_balance = float(balance["main_balance"] or 0) if balance else 0.0
    pending_exists = has_pending_withdraw_request(user["id"])

    if main_balance < 20:
        await update.message.reply_text(
            "💸 Withdraw Center\n\n"
            f"💵 Available Main Balance: ৳ {main_balance:.2f}\n"
            "⚠️ Withdraw এখন available না।\n\n"
            "📌 Minimum needed: ৳ 20.00\n"
            "আরও balance জমা হলে withdraw করতে পারবে।",
            reply_markup=get_main_menu_keyboard(telegram_id)
        )
        return

    text = (
        "💸 Withdraw Center\n\n"
        "নিচে available withdraw methods দেওয়া হলো:\n\n"
        "📱 Bkash / Nagad\n"
        "• Mobile Recharge → Minimum ৳20\n"
        "• Fee → No Fee\n"
        "• Send Money → Minimum ৳100\n"
        "• Fee → ৳10 only\n\n"
        "🚀 Rocket\n"
        "• Mobile Recharge → Minimum ৳20\n"
        "• Fee → No Fee\n"
        "• Send Money → Minimum ৳100\n"
        "• Fee → ৳5 only\n\n"
        "💎 Binance\n"
        "• USDT only\n"
        "• No Fee\n"
        "• Rate → 1 USDT = ৳115\n\n"
        f"💵 Available Main Balance: ৳ {main_balance:.2f}\n\n"
        "📌 Important Notes\n"
        "• Withdraw শুধুমাত্র Main Balance থেকে করা যাবে\n"
        "• Hold Balance withdraw করা যাবে না\n"
        "• Pending request থাকলে নতুন request করা যাবে না\n"
        "• Admin review করে approve/reject করবে"
    )

    if pending_exists:
        text += "\n\n⚠️ You already have a pending withdraw request."

    text += "\n\n👇 নিচের option থেকে পছন্দ করুন।"

    await update.message.reply_text(
        text,
        reply_markup=get_withdraw_menu_keyboard()
    )


async def withdraw_start_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user
    telegram_id = telegram_user.id

    user = get_user_by_telegram_id(telegram_id)
    if not user:
        await update.message.reply_text(
            "❌ User not found. Please use /start"
        )
        return

    # Check if user is banned
    if is_user_banned(user["id"]):
        await update.message.reply_text(
            "🚫 Account Restricted\n\n"
            "Your account is currently banned.\n"
            "You cannot create a withdraw request.",
            reply_markup=get_main_menu_keyboard(telegram_id)
        )
        return

    balance = get_balance_by_user_id(user["id"])
    main_balance = float(balance["main_balance"] or 0) if balance else 0.0

    if main_balance < 20:
        await update.message.reply_text(
            "⚠️ Withdraw Not Available\n\n"
            f"💵 Available Main Balance: ৳ {main_balance:.2f}\n"
            "📌 Minimum required: ৳ 20.00",
            reply_markup=get_main_menu_keyboard(telegram_id)
        )
        return

    if has_pending_withdraw_request(user["id"]):
        await update.message.reply_text(
            "⚠️ Withdraw Blocked\n\n"
            "You already have a pending withdraw request.\n"
            "Please wait until it is approved or rejected.",
            reply_markup=get_main_menu_keyboard(telegram_id)
        )
        return

    set_admin_action_session(
        admin_telegram_id=telegram_id,
        action_type="withdraw_awaiting_method",
        target_user_id=user["id"]
    )

    await update.message.reply_text(
        "💸 New Withdraw Request\n\n"
        "প্রথমে withdraw method নির্বাচন করুন:",
        reply_markup=get_withdraw_method_keyboard()
    )


async def process_withdraw_text_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user
    telegram_id = telegram_user.id
    text = (update.message.text or "").strip()

    user = get_user_by_telegram_id(telegram_id)
    if not user:
        return False

    session = get_admin_action_session(telegram_id)
    if not session:
        return False

    action_type = session["action_type"]

    balance = get_balance_by_user_id(user["id"])
    main_balance = float(balance["main_balance"] or 0) if balance else 0.0

    if text == "❌ Cancel Withdraw":
        clear_admin_action_session(telegram_id)
        await update.message.reply_text(
            "❌ Withdraw Cancelled\n\nYou are back in main menu.",
            reply_markup=get_main_menu_keyboard(telegram_id)
        )
        return True

    if action_type == "withdraw_awaiting_method":
        method = text.strip()

        if method not in {"Bkash", "Nagad", "Rocket", "Binance"}:
            await update.message.reply_text(
                "❌ Invalid Method\n\n"
                "Please choose one of these:\n"
                "Bkash / Nagad / Rocket / Binance",
                reply_markup=get_withdraw_method_keyboard()
            )
            return True

        set_admin_action_session(
            admin_telegram_id=telegram_id,
            action_type="withdraw_awaiting_type",
            target_user_id=user["id"],
            selected_rank=method
        )

        await update.message.reply_text(
            "🏦 Withdraw Type\n\n"
            f"Selected Method: {method}\n\n"
            "এখন withdraw type নির্বাচন করুন:",
            reply_markup=get_withdraw_type_keyboard(method, main_balance)
        )
        return True

    if action_type == "withdraw_awaiting_type":
        method = session["selected_rank"]
        withdraw_type = text.strip()

        valid_types = {"USDT"} if method == "Binance" else {"Mobile Recharge", "Send Money"}

        if withdraw_type not in valid_types:
            clear_admin_action_session(telegram_id)
            await update.message.reply_text(
                "❌ Invalid Withdraw Type\n\n"
                "Withdraw request বন্ধ করা হয়েছে।\n"
                "আবার নতুন করে শুরু করুন।",
                reply_markup=get_main_menu_keyboard(telegram_id)
            )
            return True

        if withdraw_type == "Send Money" and main_balance < 100:
            clear_admin_action_session(telegram_id)
            await update.message.reply_text(
                "⚠️ Send Money Not Available\n\n"
                f"💵 Available Main Balance: ৳ {main_balance:.2f}\n"
                "📌 Send Money minimum required: ৳ 100.00\n\n"
                "You are now back to main menu.",
                reply_markup=get_main_menu_keyboard(telegram_id)
            )
            return True

        set_admin_action_session(
            admin_telegram_id=telegram_id,
            action_type="withdraw_awaiting_amount",
            target_user_id=user["id"],
            selected_rank=method,
            temp_value=withdraw_type
        )

        preview_hint = ""
        if method == "Binance":
            preview_hint = "📌 Binance uses rate: 1 USDT = ৳115\n• No fee\n"
        elif method in {"Bkash", "Nagad"} and withdraw_type == "Mobile Recharge":
            preview_hint = "📌 Minimum ৳20 • No fee\n"
        elif method in {"Bkash", "Nagad"} and withdraw_type == "Send Money":
            preview_hint = "📌 Minimum ৳100 • Fee ৳10\n"
        elif method == "Rocket" and withdraw_type == "Mobile Recharge":
            preview_hint = "📌 Minimum ৳20 • No fee\n"
        elif method == "Rocket" and withdraw_type == "Send Money":
            preview_hint = "📌 Minimum ৳100 • Fee ৳5\n"

        await update.message.reply_text(
            "💵 Withdraw Amount\n\n"
            f"🏦 Method: {method}\n"
            f"📂 Type: {withdraw_type}\n"
            f"{preview_hint}\n"
            "এখন amount পাঠান।\n"
            "Example:\n"
            "`200`",
            parse_mode="Markdown"
        )
        return True

    if action_type == "withdraw_awaiting_amount":
        method = session["selected_rank"]
        withdraw_type = session["temp_value"]

        try:
            amount = float(text)
        except ValueError:
            clear_admin_action_session(telegram_id)
            await update.message.reply_text(
                "❌ Invalid Amount\n\n"
                "Withdraw request বন্ধ করা হয়েছে।\n"
                "আবার নতুন করে শুরু করুন।",
                reply_markup=get_main_menu_keyboard(telegram_id)
            )
            return True

        if amount > main_balance:
            clear_admin_action_session(telegram_id)
            await update.message.reply_text(
                "⚠️ Insufficient Balance\n\n"
                f"💵 Available Main Balance: ৳ {main_balance:.2f}\n"
                f"📝 You entered: ৳ {amount:.2f}\n\n"
                "You are now back to main menu.",
                reply_markup=get_main_menu_keyboard(telegram_id)
            )
            return True

        preview = calculate_withdraw_preview(method, withdraw_type, amount)
        if "error" in preview:
            clear_admin_action_session(telegram_id)

            if preview["error"] == "minimum_not_met":
                await update.message.reply_text(
                    "⚠️ Minimum Withdraw Not Met\n\n"
                    f"📌 Required Minimum: ৳ {preview['minimum_amount']:.2f}\n"
                    f"📝 You entered: ৳ {amount:.2f}\n\n"
                    "You are now back to main menu.",
                    reply_markup=get_main_menu_keyboard(telegram_id)
                )
                return True

            await update.message.reply_text(
                "❌ Invalid Withdraw Request\n\n"
                "You are now back to main menu.",
                reply_markup=get_main_menu_keyboard(telegram_id)
            )
            return True

        set_admin_action_session(
            admin_telegram_id=telegram_id,
            action_type="withdraw_awaiting_account",
            target_user_id=user["id"],
            selected_rank=method,
            temp_value=f"{withdraw_type}|||{amount}"
        )

        preview_text = (
            "📋 Withdraw Preview\n\n"
            f"🏦 Method: {method}\n"
            f"📂 Type: {withdraw_type}\n"
            f"💵 Request Amount: ৳ {preview['amount']:.2f}\n"
            f"💸 Fee: ৳ {preview['fee_amount']:.2f}\n"
            f"✅ Net Payout: ৳ {preview['net_amount']:.2f}\n"
        )

        if method == "Binance":
            preview_text += f"💎 USDT You Will Receive: {preview['usdt_amount']:.8f} USDT\n"

        preview_text += "\nএখন account / number / wallet address পাঠান।"

        await update.message.reply_text(preview_text)
        return True

    if action_type == "withdraw_awaiting_account":
        account_number = text.strip()

        if not account_number.isdigit():
            clear_admin_action_session(telegram_id)
            await update.message.reply_text(
                "❌ Invalid Number / Wallet ID\n\n"
                "শুধু numeric number / Binance User ID গ্রহণ করা হবে.\n"
                "Withdraw request বন্ধ করা হয়েছে।",
                reply_markup=get_main_menu_keyboard(telegram_id)
            )
            return True

        method = session["selected_rank"]
        withdraw_type, amount_text = session["temp_value"].split("|||", 1)
        amount = float(amount_text)

        result = create_withdraw_request(
            user_id=user["id"],
            amount=amount,
            method=method,
            account_number=account_number,
            withdraw_type=withdraw_type
        )

        clear_admin_action_session(telegram_id)

        if "error" in result:
            if result["error"] == "minimum_not_met":
                await update.message.reply_text(
                    "⚠️ Minimum Withdraw Not Met\n\n"
                    f"📌 Required Minimum: ৳ {result['minimum_amount']:.2f}",
                    reply_markup=get_main_menu_keyboard(telegram_id)
                )
            elif result["error"] == "insufficient_balance":
                await update.message.reply_text(
                    "⚠️ Insufficient Balance\n\n"
                    f"💵 Available Main Balance: ৳ {result['main_balance']:.2f}",
                    reply_markup=get_main_menu_keyboard(telegram_id)
                )
            elif result["error"] == "pending_request_exists":
                await update.message.reply_text(
                    "⚠️ You already have a pending withdraw request.",
                    reply_markup=get_main_menu_keyboard(telegram_id)
                )
            else:
                await update.message.reply_text(
                    "❌ Withdraw request failed.\n\nYou are now back to main menu.",
                    reply_markup=get_main_menu_keyboard(telegram_id)
                )
            return True

        admin_alert = (
            "💳 New Withdraw Request\n\n"
            f"🆔 Request ID: {result['request_id']}\n"
            f"👤 User ID: {user['id']}\n"
            f"👤 Name: {user['full_name']}\n"
            f"🏦 Method: {result['method']}\n"
            f"📂 Type: {result['withdraw_type']}\n"
            f"💵 Request Amount: ৳ {result['amount']:.2f}\n"
            f"💸 Fee: ৳ {result['fee_amount']:.2f}\n"
            f"✅ Net Payout: ৳ {result['net_amount']:.2f}\n"
            f"💰 Balance Before: ৳ {result['balance_before']:.2f}\n"
            f"💰 Balance After: ৳ {result['balance_after']:.2f}\n"
            f"💳 Account / Wallet: `{result['account_number']}`"
        )

        for admin_id in ADMIN_IDS:
            try:
                await context.bot.send_message(
                    chat_id=admin_id,
                    text=admin_alert,
                    parse_mode="Markdown"
                )
            except Exception:
                pass

        success_text = (
            "✅ Withdraw Request Submitted\n\n"
            f"🆔 Request ID: {result['request_id']}\n"
            f"🏦 Method: {result['method']}\n"
            f"📂 Type: {result['withdraw_type']}\n"
            f"💵 Request Amount: ৳ {result['amount']:.2f}\n"
            f"💸 Fee: ৳ {result['fee_amount']:.2f}\n"
            f"✅ Net Payout: ৳ {result['net_amount']:.2f}\n"
            f"💰 Balance Before: ৳ {result['balance_before']:.2f}\n"
            f"💰 Balance After: ৳ {result['balance_after']:.2f}\n"
            f"💳 Account / Wallet: `{result['account_number']}`\n"
        )

        if result["usdt_amount"] is not None:
            success_text += f"💎 USDT Amount: {result['usdt_amount']:.8f} USDT\n"

        success_text += "\nYour request is now pending admin review."

        await update.message.reply_text(
            success_text,
            reply_markup=get_withdraw_menu_keyboard(),
            parse_mode="Markdown"
        )
        return True

    return False


async def withdraw_history_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user
    telegram_id = telegram_user.id

    user = get_user_by_telegram_id(telegram_id)
    if not user:
        await update.message.reply_text("❌ User not found. Please use /start")
        return

    rows = get_withdraw_history_by_user_id(user["id"], limit=5)

    if not rows:
        await update.message.reply_text(
            "📜 Withdraw History\n\nNo withdraw history found yet.",
            reply_markup=get_withdraw_menu_keyboard()
        )
        return

    text = "📜 Last 5 Withdraw History\n\n"

    for row in rows:
        text += (
            f"🆔 ID: {row['id']}\n"
            f"🏦 Method: {row['method']}\n"
            f"📂 Type: {row['withdraw_type'] or 'N/A'}\n"
            f"💵 Request Amount: ৳ {float(row['amount']):.2f}\n"
            f"💸 Fee: ৳ {float(row['fee_amount'] or 0):.2f}\n"
            f"✅ Net Payout: ৳ {float(row['net_amount'] or 0):.2f}\n"
            f"💰 Balance Before: ৳ {float(row['balance_before'] or 0):.2f}\n"
            f"💰 Balance After: ৳ {float(row['balance_after'] or 0):.2f}\n"
            f"💳 Account / Wallet: {row['account_number']}\n"
            f"📌 Status: {row['status'].title()}\n"
            f"📅 Created: {row['created_at']}\n"
        )

        if row["usdt_amount"] is not None:
            text += f"💎 USDT Amount: {float(row['usdt_amount']):.8f} USDT\n"

        if row["status"] == "approved":
            if row["trx_id"]:
                text += f"🔖 TRX ID: {row['trx_id']}\n"
            if row["admin_message"]:
                text += f"📝 Note: {row['admin_message']}\n"

        if row["status"] == "rejected" and row["admin_note"]:
            text += f"❌ Reason: {row['admin_note']}\n"

        text += "\n"

    await update.message.reply_text(
        text,
        reply_markup=get_withdraw_menu_keyboard()
    )