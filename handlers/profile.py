from telegram import Update
from telegram.ext import ContextTypes
from database import get_user_by_telegram_id, get_balance_by_user_id
from handlers.menu import get_main_menu_keyboard


async def profile_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user
    telegram_id = telegram_user.id

    user = get_user_by_telegram_id(telegram_id)

    if not user:
        await update.message.reply_text(
            "❌ You are not registered yet.\n\nPlease use /start first."
        )
        return

    balance = get_balance_by_user_id(user["id"])
    username_text = f"@{user['username']}" if user["username"] else "Not Set"
    status_text = "Active" if user["is_active"] == 1 else "Inactive"

    text = (
        "👤 Profile Overview\n\n"
        f"🆔 Name: {user['full_name']}\n"
        f"🔗 Username: {username_text}\n"
        f"🏅 Rank: {user['rank']}\n"
        f"💰 Main Balance: ৳ {balance['main_balance']:.2f}\n"
        f"🕓 Hold Balance: ৳ {balance['hold_balance']:.2f}\n"
        f"📈 Total Earned: ৳ {balance['total_earned']:.2f}\n"
        f"📤 Total Withdrawn: ৳ {balance['total_withdrawn']:.2f}\n"
        f"✅ Status: {status_text}"
    )

    await update.message.reply_text(
        text,
        reply_markup=get_main_menu_keyboard(telegram_id)
    )