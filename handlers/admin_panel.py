from telegram import Update
from telegram.ext import ContextTypes
from config import ADMIN_IDS
from database import get_system_report
from handlers.menu import get_admin_menu_keyboard


async def admin_panel_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user

    if telegram_user.id not in ADMIN_IDS:
        await update.message.reply_text(
            "❌ Access Denied\n\nThis section is only for admin."
        )
        return

    text = (
        "🛠️ Admin Control Panel\n\n"
        "Choose an admin action below."
    )

    await update.message.reply_text(
        text,
        reply_markup=get_admin_menu_keyboard()
    )


async def system_report_button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user

    if telegram_user.id not in ADMIN_IDS:
        await update.message.reply_text(
            "❌ Access Denied\n\nThis section is only for admin."
        )
        return

    report = get_system_report()

    text = (
        "📈 System Report\n\n"

        "👥 User Summary\n"
        f"👥 Total Users: {report['total_users']}\n"
        f"✅ Active Users: {report['active_users']}\n\n"

        "📥 Pending Account Summary\n"
        f"🍪 Pending Cookie Accounts: {report['pending_cookie_accounts']}\n"
        f"🔐 Pending 2FA Accounts: {report['pending_twofa_accounts']}\n"
        f"📦 Total Pending Accounts: {report['pending_accounts']}\n\n"

        "📚 Batch Summary\n"
        f"🍪 Open Cookie Batches: {report['open_cookie_batches']}\n"
        f"🔐 Open 2FA Batches: {report['open_twofa_batches']}\n"
        f"✅ Reviewed Cookie Batches: {report['reviewed_cookie_batches']}\n"
        f"✅ Reviewed 2FA Batches: {report['reviewed_twofa_batches']}\n"
        f"📦 Total Open Batches: {report['open_batches']}\n"
        f"📚 Total Reviewed Batches: {report['reviewed_batches']}\n\n"

        "💰 Balance Summary\n"
        f"💵 Total Main Balance: ৳ {report['total_main_balance']:.2f}\n"
        f"🕓 Total Hold Balance: ৳ {report['total_hold_balance']:.2f}\n"
        f"📈 Total Earned: ৳ {report['total_earned']:.2f}\n\n"

        "📅 Today's Cookie Statistics\n"
        f"📥 Submitted: {report['today_cookie_submitted']}\n"
        f"✅ Valid: {report['today_cookie_valid']}\n"
        f"❌ Rejected: {report['today_cookie_rejected']}\n"
        f"💵 Payout: ৳ {report['today_cookie_payout']:.2f}\n\n"

        "📅 Today's 2FA Statistics\n"
        f"📥 Submitted: {report['today_twofa_submitted']}\n"
        f"✅ Valid: {report['today_twofa_valid']}\n"
        f"❌ Rejected: {report['today_twofa_rejected']}\n"
        f"💵 Payout: ৳ {report['today_twofa_payout']:.2f}\n\n"

        "📊 Today's Total Statistics\n"
        f"📥 Total Submitted: {report['today_submitted']}\n"
        f"✅ Total Valid: {report['today_valid']}\n"
        f"❌ Total Rejected: {report['today_rejected']}\n"
        f"💵 Total Payout: ৳ {report['today_payout']:.2f}"
    )

    await update.message.reply_text(
        text,
        reply_markup=get_admin_menu_keyboard()
    )