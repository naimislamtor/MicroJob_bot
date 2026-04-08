from telegram import ReplyKeyboardMarkup
from config import ADMIN_IDS


def get_main_menu_keyboard(telegram_id=None):
    keyboard = [
        ["👤 Profile", "💰 Balance"],
        ["📥 Submit Account", "📊 My Report"],
        ["ℹ️ Help"]
    ]

    if telegram_id in ADMIN_IDS:
        keyboard.append(["🛠️ Admin"])

    return ReplyKeyboardMarkup(
        keyboard,
        resize_keyboard=True,
        one_time_keyboard=False
    )


def get_submit_menu_keyboard():
    keyboard = [
        ["🛑 Stop Submit", "🏠 Main Menu"]
    ]
    return ReplyKeyboardMarkup(
        keyboard,
        resize_keyboard=True,
        one_time_keyboard=False
    )


def get_admin_menu_keyboard():
    keyboard = [
        ["📦 Batch List", "📈 System Report"],
        ["🏅 Rank", "💵 Rank Rate Update"],
        ["🏠 Main Menu"]
    ]
    return ReplyKeyboardMarkup(
        keyboard,
        resize_keyboard=True,
        one_time_keyboard=False
    )


def get_admin_cancel_keyboard():
    keyboard = [
        ["❌ Cancel", "🛠️ Admin"]
    ]
    return ReplyKeyboardMarkup(
        keyboard,
        resize_keyboard=True,
        one_time_keyboard=False
    )