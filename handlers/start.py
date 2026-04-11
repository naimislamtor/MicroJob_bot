from telegram import Update
from telegram.ext import ContextTypes
from database import (
    get_user_by_telegram_id,
    create_user,
    get_user_by_id,
    create_referral_record,
)
from handlers.menu import get_main_menu_keyboard


def parse_referrer_id_from_start_args(args):
    if not args:
        return None

    raw = (args[0] or "").strip()

    if not raw:
        return None

    if raw.startswith("ref_"):
        raw = raw[4:].strip()

    if not raw.isdigit():
        return None

    return int(raw)


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user
    telegram_id = telegram_user.id
    full_name = telegram_user.full_name or "Unknown User"
    username = telegram_user.username

    existing_user = get_user_by_telegram_id(telegram_id)

    if existing_user:
        await update.message.reply_text(
            "👋 Welcome Back!\n\n"
            "✅ Your account is already registered.\n"
            "👇 Please choose an option from the menu below.",
            reply_markup=get_main_menu_keyboard(telegram_id)
        )
        return

    referrer_user_id = parse_referrer_id_from_start_args(context.args)

    if referrer_user_id:
        referrer_user = get_user_by_id(referrer_user_id)

        if not referrer_user or referrer_user["telegram_id"] == telegram_id:
            referrer_user_id = None

    new_user_id = create_user(
        telegram_id=telegram_id,
        full_name=full_name,
        username=username,
        referrer_id=referrer_user_id,
    )

    if referrer_user_id:
        create_referral_record(
            referrer_user_id=referrer_user_id,
            referred_user_id=new_user_id,
        )

    welcome_text = (
        "🎉 Registration Successful\n\n"
        f"👤 Name: {full_name}\n"
        f"🆔 User ID: {new_user_id}\n"
        "🏅 Rank: Bronze\n\n"
        "✅ Your account has been created successfully.\n"
        "👇 Please choose an option from the menu below."
    )

    if referrer_user_id:
        welcome_text = (
            "🎉 Registration Successful\n\n"
            f"👤 Name: {full_name}\n"
            f"🆔 User ID: {new_user_id}\n"
            "🏅 Rank: Bronze\n"
            "🤝 Referral: Connected Successfully\n\n"
            "✅ Your account has been created successfully.\n"
            "👇 Please choose an option from the menu below."
        )

    await update.message.reply_text(
        welcome_text,
        reply_markup=get_main_menu_keyboard(telegram_id)
    )