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
from handlers.menu import (
    get_main_menu_keyboard,
    get_submit_type_keyboard,
)
from handlers.profile import profile_command
from handlers.referral_panel import referral_panel_handler
from handlers.submit import (
    activate_cookie_submit_mode,
    activate_2fa_submit_mode,
    process_cookie_account_submission,
    process_2fa_account_submission,
)
from handlers.admin_batch import notify_users_after_review, list_batches_command
from handlers.admin_panel import admin_panel_handler, system_report_button_handler
from handlers.admin_manage import (
    start_rank_change_flow,
    start_rank_rate_update_flow,
    start_referral_rate_update_flow,
    start_vip_membership_flow,
    process_rank_target_input,
    process_rate_value_input,
    process_vip_target_input,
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

    # ---------------- ADMIN ACTION SESSION ----------------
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

            # FIX — referral rate support
            if action_type == "awaiting_referral_rate_value":
                await process_rate_value_input(update, context)
                return

            if action_type == "awaiting_vip_target":
                await process_vip_target_input(update, context)
                return

    # ---------------- SUBMIT ROUTING ----------------
    if user["current_mode"] == "submit_cookie_mode":
        if text not in {"🛑 Stop Submit", "🏠 Main Menu"}:
            await process_cookie_account_submission(update, context)
            return

    if user["current_mode"] == "submit_2fa_mode":
        if text not in {"🛑 Stop Submit", "🏠 Main Menu"}:
            await process_2fa_account_submission(update, context)
            return

    # ---------------- PROFILE ----------------
    if text == "👤 Profile":
        await profile_command(update, context)
        return

    # ---------------- BALANCE ----------------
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

    # ---------------- SUBMIT ----------------
    if text == "📥 Submit Account":
        update_user_mode(user["id"], "choose_submit_type")

        await update.message.reply_text(
            "📥 Submit Account\n\n"
            "Please choose submit type first.\n\n"
            "🍪 Cookie Submit\n"
            "🔐 2FA Submit",
            reply_markup=get_submit_type_keyboard()
        )
        return

    if text == "🍪 Cookie Submit":
        await activate_cookie_submit_mode(update, context)
        return

    if text == "🔐 2FA Submit":
        await activate_2fa_submit_mode(update, context)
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

    # ---------------- REPORT ----------------
    if text == "📊 My Report":
        balance = get_balance_by_user_id(user["id"])
        report = get_today_report_by_user_id(user["id"])

        await update.message.reply_text(
            "📊 Daily Report\n\n"
            "🍪 Cookie Section\n"
            f"📥 Submitted Today: {report['cookie_submitted_today']}\n"
            f"✅ Valid Today: {report['cookie_valid_today']}\n"
            f"❌ Rejected Today: {report['cookie_rejected_today']}\n"
            f"💵 Earned Today: ৳ {report['cookie_earned_today']:.2f}\n\n"
            "🔐 2FA Section\n"
            f"📥 Submitted Today: {report['twofa_submitted_today']}\n"
            f"✅ Valid Today: {report['twofa_valid_today']}\n"
            f"❌ Rejected Today: {report['twofa_rejected_today']}\n"
            f"💵 Earned Today: ৳ {report['twofa_earned_today']:.2f}\n\n"
            "📈 Total Summary\n"
            f"📥 Total Submitted Today: {report['submitted_today']}\n"
            f"✅ Total Valid Today: {report['valid_today']}\n"
            f"❌ Total Rejected Today: {report['rejected_today']}\n"
            f"💵 Total Earned Today: ৳ {report['earned_today']:.2f}\n\n"
            f"🏅 Rank: {user['rank']}",
            reply_markup=get_main_menu_keyboard(telegram_id)
        )
        return

    # ---------------- REFERRAL ----------------
    if text == "👥 Referral":
        await referral_panel_handler(update, context)
        return

    # ---------------- HELP ----------------
    if text == "ℹ️ Help":
        await update.message.reply_text(
            "ℹ️ Help Center\n\n"
            "Use menu buttons to navigate.",
            reply_markup=get_main_menu_keyboard(telegram_id)
        )
        return

    # ---------------- ADMIN PANEL ----------------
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

    if text == "💸 Referral Rate Update":
        await start_referral_rate_update_flow(update, context)
        return

    if text == "👑 VIP Membership":
        await start_vip_membership_flow(update, context)
        return