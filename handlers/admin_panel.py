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
        f"👥 Total Users: {report['total_users']}\n"
        f"✅ Active Users: {report['active_users']}\n\n"
        f"📥 Pending Accounts: {report['pending_accounts']}\n"
        f"📦 Open Batches: {report['open_batches']}\n"
        f"✅ Reviewed Batches: {report['reviewed_batches']}\n\n"
        f"💰 Total Main Balance: ৳ {report['total_main_balance']:.2f}\n"
        f"🕓 Total Hold Balance: ৳ {report['total_hold_balance']:.2f}\n"
        f"📈 Total Earned: ৳ {report['total_earned']:.2f}\n\n"
        f"📅 Today Submitted: {report['today_submitted']}\n"
        f"✅ Today Valid: {report['today_valid']}\n"
        f"❌ Today Rejected: {report['today_rejected']}\n"
        f"💵 Today Payout: ৳ {report['today_payout']:.2f}"
    )

    await update.message.reply_text(
        text,
        reply_markup=get_admin_menu_keyboard()
    )