from telegram import Update
from telegram.ext import ContextTypes
from database import get_user_by_telegram_id, get_rank_progress_details
from handlers.menu import get_main_menu_keyboard


async def profile_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user
    telegram_id = telegram_user.id

    user = get_user_by_telegram_id(telegram_id)

    if not user:
        await update.message.reply_text("❌ User not found. Use /start")
        return

    cookie_valid = user["cookie_valid_count"] or 0
    twofa_valid = user["twofa_valid_count"] or 0
    total_valid = cookie_valid + twofa_valid
    effective_valid = (cookie_valid * 2) + twofa_valid

    progress = get_rank_progress_details(user["id"])

    text = (
        "👤 User Profile\n\n"
        f"🆔 User ID: {user['id']}\n"
        f"👤 Name: {user['full_name']}\n"
        f"📛 Username: @{user['username'] if user['username'] else 'None'}\n"
        f"🏅 Rank: {user['rank']}\n\n"

        "📊 Valid Statistics\n"
        f"🍪 Cookie Valid: {cookie_valid}\n"
        f"🔐 2FA Valid: {twofa_valid}\n"
        f"📈 Total Valid: {total_valid}\n"
        f"⚖️ Effective Valid Count: {effective_valid}\n\n"
    )

    if progress and not progress.get("is_max_or_special_rank"):
        text += (
            "🏅 Rank Progress\n"
            f"🚀 Next Rank: {progress['next_rank']}\n"
            f"⚖️ Effective Valid Count: {progress['effective_valid_count']} / {progress['required_effective_valid']}\n"
            f"👥 Valid Referrals: {progress['valid_referral_count']} / {progress['required_valid_referrals']}\n"
            f"📌 Remaining Effective Valid Needed: {progress['remaining_valid_needed']}\n"
            f"📌 Remaining Valid Referrals Needed: {progress['remaining_referrals_needed']}\n\n"
        )

        benefits = progress.get("next_rank_benefits", [])
        if benefits:
            text += "🎁 Next Rank Benefits\n"
            for b in benefits:
                text += f"• {b}\n"
            text += "\n"

    elif progress and progress.get("is_max_or_special_rank"):
        text += "🏆 You are at highest rank or special rank\n\n"

    text += "📌 Status: Active"

    await update.message.reply_text(
        text,
        reply_markup=get_main_menu_keyboard(telegram_id)
    )