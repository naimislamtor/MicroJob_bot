from telegram import Update
from telegram.ext import ContextTypes
from config import ADMIN_IDS
from database import (
    get_user_by_telegram_id,
    update_user_mode,
    get_balance_by_user_id,
    get_today_report_by_user_id,
    get_admin_review_session,
    clear_admin_review_session,
    review_batch_by_valid_usernames,
    get_admin_action_session,
)
from handlers.menu import get_main_menu_keyboard, get_submit_menu_keyboard, get_admin_menu_keyboard
from handlers.profile import profile_command
from handlers.submit import process_single_account_submission
from handlers.admin_batch import notify_users_after_review, list_batches_command
from handlers.admin_panel import admin_panel_handler, system_report_button_handler
from handlers.admin_manage import (
    start_rank_change_flow,
    start_rank_rate_update_flow,
    process_rank_target_input,
    process_rate_value_input,
    admin_cancel_text_handler,
)


async def text_message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user
    telegram_id = telegram_user.id
    text = (update.message.text or "").strip()

    user = get_user_by_telegram_id(telegram_id)

    if not user:
        await update.message.reply_text(
            "👋 Welcome!\n\nPlease use /start to begin."
        )
        return

    # Batch review session
    if telegram_id in ADMIN_IDS:
        admin_review_session = get_admin_review_session(telegram_id)

        if admin_review_session and admin_review_session["status"] == "awaiting_valid_usernames":
            valid_usernames = [item.strip() for item in text.replace("\n", "|").split("|") if item.strip()]

            if not valid_usernames:
                await update.message.reply_text(
                    "❌ No valid usernames found.\n\n"
                    "Please send like this:\n"
                    "`user1|user2|user3`",
                    parse_mode="Markdown"
                )
                return

            result = review_batch_by_valid_usernames(
                admin_review_session["selected_batch_code"],
                valid_usernames
            )

            if "error" in result:
                error_map = {
                    "batch_not_found": "❌ Batch not found.",
                    "batch_already_reviewed": "⚠️ This batch has already been reviewed.",
                    "no_pending_accounts_in_batch": "📭 No pending accounts found in this batch."
                }
                await update.message.reply_text(error_map.get(result["error"], "❌ Review failed."))
                clear_admin_review_session(telegram_id)
                return

            clear_admin_review_session(telegram_id)

            text_response = (
                "✅ Batch Review Completed\n\n"
                f"🧾 Batch Code:\n`{result['batch_code']}`\n\n"
                f"📦 Reviewed Accounts: {result['total_accounts']}\n"
                f"✅ Valid: {result['total_valid']}\n"
                f"❌ Rejected: {result['total_rejected']}\n\n"
                "💡 Only this batch was reviewed. New submissions remain safe."
            )

            await update.message.reply_text(text_response, parse_mode="Markdown")
            await notify_users_after_review(context.bot, result["per_user"])
            return

    # Admin action session
    if telegram_id in ADMIN_IDS:
        admin_action_session = get_admin_action_session(telegram_id)

        if text == "❌ Cancel":
            await admin_cancel_text_handler(update, context)
            return

        if admin_action_session:
            action_type = admin_action_session["action_type"]

            if action_type == "awaiting_rank_target":
                await process_rank_target_input(update, context)
                return

            if action_type == "awaiting_rate_value":
                await process_rate_value_input(update, context)
                return

    if text == "👤 Profile":
        await profile_command(update, context)
        return

    if text == "💰 Balance":
        balance = get_balance_by_user_id(user["id"])

        await update.message.reply_text(
            "💰 Balance Summary\n\n"
            f"💵 Main Balance: ৳ {balance['main_balance']:.2f}\n"
            f"🕓 Hold Balance: ৳ {balance['hold_balance']:.2f}\n"
            f"📈 Total Earned: ৳ {balance['total_earned']:.2f}\n"
            f"📤 Total Withdrawn: ৳ {balance['total_withdrawn']:.2f}",
            reply_markup=get_main_menu_keyboard(telegram_id)
        )
        return

    if text == "📥 Submit Account":
        update_user_mode(user["id"], "submit_mode")

        await update.message.reply_text(
            "📥 Submit Mode Activated\n\n"
            "Supported formats:\n\n"
            "1️⃣ `username|password`\n"
            "2️⃣ `username|password|cookie`\n"
            "3️⃣ `username|password|extra|cookie`\n\n"
            "📝 Rules:\n"
            "• 2-part input = normal save only\n"
            "• 3/4-part input = auto convert + auto push\n"
            "• If push fails, account will NOT be saved\n\n"
            "🛑 When finished, tap 'Stop Submit'.",
            reply_markup=get_submit_menu_keyboard(),
            parse_mode="Markdown"
        )
        return

    if text == "🛑 Stop Submit":
        update_user_mode(user["id"], "idle")

        await update.message.reply_text(
            "🛑 Submit Mode Stopped\n\n"
            "✅ You are back in the main menu.",
            reply_markup=get_main_menu_keyboard(telegram_id)
        )
        return

    if text == "🏠 Main Menu":
        update_user_mode(user["id"], "idle")

        await update.message.reply_text(
            "🏠 Main Menu\n\n"
            "👇 Please choose an option below.",
            reply_markup=get_main_menu_keyboard(telegram_id)
        )
        return

    if text == "📊 My Report":
        balance = get_balance_by_user_id(user["id"])
        report = get_today_report_by_user_id(user["id"])

        await update.message.reply_text(
            "📊 Daily Report\n\n"
            f"📥 Submitted Today: {report['submitted_today']}\n"
            f"✅ Valid Today: {report['valid_today']}\n"
            f"❌ Rejected Today: {report['rejected_today']}\n\n"
            f"💵 Earned Today: ৳ {report['earned_today']:.2f}\n"
            f"🕓 Hold Balance: ৳ {balance['hold_balance']:.2f}\n"
            f"💰 Main Balance: ৳ {balance['main_balance']:.2f}\n"
            f"🏅 Rank: {user['rank']}",
            reply_markup=get_main_menu_keyboard(telegram_id)
        )
        return

    if text == "ℹ️ Help":
        await update.message.reply_text(
            "ℹ️ Help Center\n\n"
            "📥 Supported submit formats:\n"
            "`username|password`\n"
            "`username|password|cookie`\n"
            "`username|password|extra|cookie`\n\n"
            "📝 Notes:\n"
            "• 2-part input = normal pending save\n"
            "• 3/4-part input = auto convert + auto push\n"
            "• If push fails, nothing will be saved\n\n"
            "👤 Use Profile to see your account details.\n"
            "💰 Use Balance to see your balances.\n"
            "📊 Use My Report to see today's summary.\n"
            "🛑 Use Stop Submit to exit submit mode.",
            reply_markup=get_main_menu_keyboard(telegram_id),
            parse_mode="Markdown"
        )
        return

    # Admin Panel
    if text == "🛠️ Admin":
        await admin_panel_handler(update, context)
        return

    if text == "📦 Batch List":
        await list_batches_command(update, context)
        return

    if text == "📈 System Report":
        await system_report_button_handler(update, context)
        return

    if text == "🏅 Rank":
        await start_rank_change_flow(update, context)
        return

    if text == "💵 Rank Rate Update":
        await start_rank_rate_update_flow(update, context)
        return

    if user["current_mode"] == "submit_mode":
        await process_single_account_submission(update, context)
        return

    if telegram_id in ADMIN_IDS:
        await update.message.reply_text(
            "⚠️ Unknown admin action.\n\n👇 Please use the admin buttons below.",
            reply_markup=get_admin_menu_keyboard()
        )
        return

    await update.message.reply_text(
        "⚠️ I did not understand that message.\n\n"
        "👇 Please use the buttons below.",
        reply_markup=get_main_menu_keyboard(telegram_id)
    )