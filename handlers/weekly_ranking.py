from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from database import (
    get_weekly_top_rankings,
    get_user_weekly_rank_position,
    get_current_week_key,
    get_user_by_telegram_id,
)
from handlers.menu import get_main_menu_keyboard
from config import WEEKLY_RANKING_BONUS


def get_weekly_ranking_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📍 Find My Place", callback_data="weekly_find_me")]
    ])


def build_weekly_ranking_text(rows, week_key):
    text = (
        "🏆 Weekly Competition Leaderboard\n\n"
        f"📅 Competition Week: {week_key}\n"
        "📌 Ranking updates whenever your valid work report is processed after batch review.\n"
        "💡 So when your valid/review report updates, your weekly ranking also updates.\n\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "Sl | Full Name | Score | Prize\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
    )

    for index, row in enumerate(rows, start=1):
        full_name = row["full_name"] or f"User {row['user_id']}"
        score = int(row["score"] or 0)
        prize = WEEKLY_RANKING_BONUS.get(index, 0)
        text += f"{index} | {full_name} | {score} | ৳ {int(prize)}\n"

    return text


async def weekly_ranking_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user
    telegram_id = telegram_user.id

    week_key = get_current_week_key()
    rows = get_weekly_top_rankings(limit=10, week_key=week_key)

    if not rows:
        text = (
            "🏆 Weekly Competition\n\n"
            f"📅 Competition Week: {week_key}\n"
            "📌 Ranking updates whenever your valid work report is processed after batch review.\n"
            "💡 Keep submitting valid work to enter this week's top 10."
        )
        await update.message.reply_text(
            text,
            reply_markup=get_main_menu_keyboard(telegram_id)
        )
        return

    text = build_weekly_ranking_text(rows, week_key)

    await update.message.reply_text(
        text,
        reply_markup=get_weekly_ranking_keyboard()
    )


async def weekly_find_me_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    telegram_user = query.from_user
    telegram_id = telegram_user.id

    user = get_user_by_telegram_id(telegram_id)
    if not user:
        await query.message.reply_text(
            "❌ User not found.\n\nPlease use /start first."
        )
        return

    week_key = get_current_week_key()
    position_data = get_user_weekly_rank_position(user["id"], week_key=week_key)

    if not position_data["position"]:
        await query.message.reply_text(
            "🏆 Weekly Competition\n\n"
            f"📅 Competition Week: {week_key}\n"
            "📌 Ranking updates whenever your valid work report is processed after batch review.\n"
            "💡 You are not ranked yet this week.\n\n"
            "Keep submitting valid accounts to enter the top 10."
        )
        return

    position = position_data["position"]
    total_users = position_data["total_ranked_users"]
    score = int(position_data["score"] or 0)
    prize = WEEKLY_RANKING_BONUS.get(position, 0)

    if position <= 10:
        text = (
            "🏆 Weekly Competition\n\n"
            f"📅 Competition Week: {week_key}\n"
            "📌 Ranking updates whenever your valid work report is processed after batch review.\n\n"
            f"🎉 You are currently inside the Top 10.\n"
            f"📍 Position: {position}\n"
            f"⚖️ Score: {score}\n"
            f"🎁 Prize: ৳ {int(prize)}\n"
            f"👥 Total Ranked Users: {total_users}"
        )
    else:
        text = (
            "🏆 Weekly Competition\n\n"
            f"📅 Competition Week: {week_key}\n"
            "📌 Ranking updates whenever your valid work report is processed after batch review.\n\n"
            f"📍 Your Current Position: {position}\n"
            f"⚖️ Score: {score}\n"
            f"👥 Total Ranked Users: {total_users}\n\n"
            "Keep going to reach the Top 10."
        )

    await query.message.reply_text(text)