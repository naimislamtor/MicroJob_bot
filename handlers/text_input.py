from telegram import Update
from telegram.ext import ContextTypes
from handlers.admin_batch import (
    notify_users_after_review,
    list_batches_command,
    process_rank_updates_after_review,
    process_referrals_after_review,
    process_weekly_ranking_after_review,
    build_referral_commission_payload,
)
from handlers.referral_commission import process_referral_commission_after_review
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
    get_user_balance_by_id_or_username,
)

from handlers.menu import (
    get_main_menu_keyboard,
    get_submit_type_keyboard,
)

from handlers.profile import profile_command
from handlers.referral_panel import referral_panel_handler
from handlers.weekly_ranking import weekly_ranking_handler

from handlers.withdraw import (
    withdraw_panel_handler,
    withdraw_start_handler,
    withdraw_history_handler,
    process_withdraw_text_input,
)

from handlers.admin_withdraw import (
    withdraw_requests_panel_handler,
    process_admin_withdraw_text,
)

from handlers.admin_user_moderation import (
    process_admin_user_moderation_text,
)

from handlers.admin_broadcast import (
    broadcast_panel_handler,
    process_broadcast_text,
)

from handlers.submit import (
    activate_cookie_submit_mode,
    activate_2fa_submit_mode,
    process_cookie_account_submission,
    process_2fa_account_submission,
)


from handlers.admin_panel import (
    admin_panel_handler,
    system_report_button_handler,
)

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


async def check_balance_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_id = update.effective_user.id

    if telegram_id not in ADMIN_IDS:
        await update.message.reply_text("❌ Access Denied")
        return

    if not context.args:
        await update.message.reply_text(
            "Usage:\n"
            "/check_balance user_id\n"
            "/check_balance username"
        )
        return

    value = " ".join(context.args).strip().lstrip("@")

    result = get_user_balance_by_id_or_username(value)

    if "error" in result:
        await update.message.reply_text("❌ User not found.")
        return

    username_text = f"@{result['username']}" if result["username"] else "Not Set"

    await update.message.reply_text(
        "💰 User Balance Check\n\n"
        f"🆔 User ID: {result['user_id']}\n"
        f"👤 Name: {result['full_name']}\n"
        f"🔗 Username: {username_text}\n"
        f"💵 Main Balance: ৳ {result['main_balance']:.2f}\n"
        f"🕓 Hold Balance: ৳ {result['hold_balance']:.2f}\n"
        f"📈 Total Earned: ৳ {result['total_earned']:.2f}\n"
        f"📤 Total Withdrawn: ৳ {result['total_withdrawn']:.2f}",
        reply_markup=get_main_menu_keyboard(telegram_id)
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

    handled_withdraw = await process_withdraw_text_input(update, context)
    if handled_withdraw:
        return

    handled_admin_withdraw = await process_admin_withdraw_text(update, context)
    if handled_admin_withdraw:
        return

    handled_user_moderation = await process_admin_user_moderation_text(update, context)
    if handled_user_moderation:
        return

    handled_broadcast = await process_broadcast_text(update, context)
    if handled_broadcast:
        return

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
                    "no_pending_accounts_in_batch": "📭 No pending accounts found in this batch.",
                }
                await update.message.reply_text(
                    error_map.get(result["error"], "❌ Review failed.")
                )
                clear_admin_review_session(telegram_id)
                return

            clear_admin_review_session(telegram_id)

            text_response = (
                "✅ Batch Review Completed\n\n"
                f"📂 Type: {'🍪 Cookie' if result['batch_type'] == 'cookie' else '🔐 2FA'}\n"
                f"🧾 Batch Code:\n`{result['batch_code']}`\n\n"
                f"📦 Reviewed Accounts: {result['total_accounts']}\n"
                f"✅ Valid: {result['total_valid']}\n"
                f"❌ Rejected: {result['total_rejected']}\n\n"
                "💡 Only this batch was reviewed. New submissions remain safe."
            )

            await update.message.reply_text(
                text_response,
                parse_mode="Markdown"
            )
            await notify_users_after_review(context.bot, result["per_user"])
            await process_rank_updates_after_review(context.bot, result["per_user"])
            await process_referrals_after_review(context.bot, result["per_user"])
            await process_referral_commission_after_review(
                context.bot,
                build_referral_commission_payload(result["per_user"], result["batch_type"])
            )
            await process_weekly_ranking_after_review(result["per_user"], result["batch_type"])
            return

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

            if action_type == "awaiting_referral_rate_value":
                await process_rate_value_input(update, context)
                return

            if action_type == "awaiting_vip_target":
                await process_vip_target_input(update, context)
                return

    if user["current_mode"] == "submit_cookie_mode":
        if text not in {"🛑 Stop Submit", "🏠 Main Menu"}:
            await process_cookie_account_submission(update, context)
            return

    if user["current_mode"] == "submit_2fa_mode":
        if text not in {"🛑 Stop Submit", "🏠 Main Menu"}:
            await process_2fa_account_submission(update, context)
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

    if text == "💸 Withdraw":
        await withdraw_panel_handler(update, context)
        return

    if text == "💸 New Withdraw":
        await withdraw_start_handler(update, context)
        return

    if text == "📜 Withdraw History":
        await withdraw_history_handler(update, context)
        return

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
            "💰 Current Balance Snapshot\n"
            f"🕓 Hold Balance: ৳ {balance['hold_balance']:.2f}\n"
            f"💵 Main Balance: ৳ {balance['main_balance']:.2f}\n"
            f"🏅 Rank: {user['rank']}",
            reply_markup=get_main_menu_keyboard(telegram_id)
        )
        return

    if text == "👥 Referral":
        await referral_panel_handler(update, context)
        return

    if text == "🏆 Weekly Ranking":
        await weekly_ranking_handler(update, context)
        return

    if text == "ℹ️ Help":
        await update.message.reply_text(
            "ℹ️ Help Center\n\n"
            "📥 Supported submit formats:\n"
            "`username|password`\n"
            "`username|password|cookie`\n"
            "`username|password|extra|cookie`\n"
            "`username|password|2fa_key`\n\n"
            "📝 Notes:\n"
            "• Cookie 2-part input = normal pending save\n"
            "• Cookie 3/4-part input = auto convert + auto push\n"
            "• If cookie push fails, nothing will be saved\n"
            "• 2FA input = direct pending save\n\n"
            "👤 Use Profile to see your account details.\n"
            "💰 Use Balance to see your balances.\n"
            "📊 Use My Report to see today's summary.\n"
            "🛑 Use Stop Submit to exit submit mode.",
            reply_markup=get_main_menu_keyboard(telegram_id),
            parse_mode="Markdown"
        )
        return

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

    if text == "💳 Withdraw Requests":
        await withdraw_requests_panel_handler(update, context)
        return

    if text == "📢 Broadcast":
        await broadcast_panel_handler(update, context)
        return