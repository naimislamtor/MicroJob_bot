from telegram import Update
from telegram.ext import ContextTypes
from database import get_user_by_telegram_id, get_connection
from handlers.menu import get_main_menu_keyboard
from config import REFERRAL_FIXED_REWARD


async def referral_panel_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user
    telegram_id = telegram_user.id

    user = get_user_by_telegram_id(telegram_id)

    if not user:
        await update.message.reply_text(
            "❌ You are not registered yet.\n\nPlease use /start first."
        )
        return

    bot_info = await context.bot.get_me()
    username = bot_info.username or "YourBot"

    referral_link = f"https://t.me/{username}?start=ref_{user['id']}"

    conn = get_connection()
    cursor = conn.cursor()

    # pending referrals
    cursor.execute(
        """
        SELECT COUNT(*) AS total_pending
        FROM referrals
        WHERE referrer_user_id = ?
          AND is_valid = 0
        """,
        (user["id"],),
    )
    pending_referrals = cursor.fetchone()["total_pending"] or 0

    # fixed reward count
    cursor.execute(
        """
        SELECT COUNT(*) AS total_fixed
        FROM referrals
        WHERE referrer_user_id = ?
          AND reward_type = 'fixed'
          AND fixed_reward_paid = 1
        """,
        (user["id"],),
    )
    fixed_reward_count = cursor.fetchone()["total_fixed"] or 0

    # lifetime active
    cursor.execute(
        """
        SELECT COUNT(*) AS total_lifetime
        FROM referrals
        WHERE referrer_user_id = ?
          AND reward_type = 'lifetime'
          AND lifetime_enabled = 1
        """,
        (user["id"],),
    )
    lifetime_active_count = cursor.fetchone()["total_lifetime"] or 0

    # lifetime earned total
    cursor.execute(
        """
        SELECT COALESCE(SUM(amount),0) as total
        FROM referral_commission_logs
        WHERE referrer_user_id = ?
        """,
        (user["id"],),
    )
    lifetime_earned = cursor.fetchone()["total"] or 0

    conn.close()

    valid_referrals = user["valid_referral_count"] or 0
    fixed_reward_earned = fixed_reward_count * REFERRAL_FIXED_REWARD
    total_referral_earned = fixed_reward_earned + lifetime_earned

    text = (
        "👥 Referral System\n\n"
        "🔗 Your Referral Link:\n"
        f"`{referral_link}`\n\n"
        f"🆔 Your User ID: {user['id']}\n\n"
        "📊 Referral Stats\n"
        f"✅ Valid Referrals: {valid_referrals}\n"
        f"🕓 Pending Referrals: {pending_referrals}\n"
        f"♾ Lifetime Active: {lifetime_active_count}\n\n"
        "💰 Referral Earn Summary\n"
        f"💵 Fixed Reward Earned: ৳ {fixed_reward_earned:.2f}\n"
        f"♾ Lifetime Commission: ৳ {lifetime_earned:.2f}\n"
        f"📈 Total Referral Earned: ৳ {total_referral_earned:.2f}\n\n"
        "📌 Rule\n"
        "100 effective valid = 1 valid referral\n"
        "🍪 1 Cookie = 2\n"
        "🔐 1 2FA = 1\n\n"
        "🎁 Reward Choice\n"
        "💵 Fixed Reward = ৳ 50\n"
        "♾ Lifetime Commission = rank based\n\n"
        "⚠️ One referral can use only one reward type."
    )

    await update.message.reply_text(
        text,
        reply_markup=get_main_menu_keyboard(telegram_id),
        parse_mode="Markdown"
    )