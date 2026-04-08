from telegram import Update
from telegram.ext import ContextTypes
from database import get_user_by_telegram_id, create_user, update_user_mode
from handlers.menu import get_main_menu_keyboard


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tg_user = update.effective_user
    telegram_id = tg_user.id
    full_name = tg_user.full_name
    username = tg_user.username

    existing_user = get_user_by_telegram_id(telegram_id)

    if existing_user:
        update_user_mode(existing_user["id"], "idle")

        text = (
            f"✨ Welcome back, {full_name}!\n\n"
            f"🎯 Your account is already active.\n"
            f"🏅 Rank: {existing_user['rank']}\n\n"
            f"👇 Please choose an option from the menu below."
        )
    else:
        create_user(
            telegram_id=telegram_id,
            full_name=full_name,
            username=username
        )

        text = (
            f"🎉 Registration Successful!\n\n"
            f"👤 Name: {full_name}\n"
        )

        if username:
            text += f"🔗 Username: @{username}\n"

        text += (
            f"🏅 Rank: Bronze\n"
            f"✅ Status: Active\n\n"
            f"🌟 Welcome to your Micro Job Dashboard.\n"
            f"👇 Please choose an option from the menu below."
        )

    await update.message.reply_text(
        text,
        reply_markup=get_main_menu_keyboard(telegram_id)
    )