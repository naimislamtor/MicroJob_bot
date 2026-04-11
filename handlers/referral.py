from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from database import (
    get_referral_record_by_id,
    set_referral_reward_type,
    add_fixed_referral_reward,
    get_user_by_id,
)
from config import REFERRAL_FIXED_REWARD


def build_referral_reward_choice_keyboard(referral_id):
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                f"💵 Fixed Reward (৳ {REFERRAL_FIXED_REWARD:.0f})",
                callback_data=f"ref_reward:{referral_id}:fixed"
            )
        ],
        [
            InlineKeyboardButton(
                "♾️ Lifetime Commission",
                callback_data=f"ref_reward:{referral_id}:lifetime"
            )
        ]
    ])


async def referral_reward_choice_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    data = query.data or ""
    parts = data.split(":")

    if len(parts) != 3:
        await query.message.reply_text(
            "❌ Invalid referral reward action."
        )
        return

    _, referral_id_text, reward_type = parts

    try:
        referral_id = int(referral_id_text)
    except ValueError:
        await query.message.reply_text(
            "❌ Invalid referral ID."
        )
        return

    referral = get_referral_record_by_id(referral_id)

    if not referral:
        await query.message.reply_text(
            "❌ Referral record not found."
        )
        return

    current_user = update.effective_user
    referrer_user = get_user_by_id(referral["referrer_user_id"])

    if not referrer_user or referrer_user["telegram_id"] != current_user.id:
        await query.message.reply_text(
            "❌ You are not allowed to choose reward for this referral."
        )
        return

    result = set_referral_reward_type(referral_id, reward_type)

    if "error" in result:
        if result["error"] == "reward_already_selected":
            current_type = result.get("current_reward_type", "unknown")
            await query.message.reply_text(
                "⚠️ Reward Already Selected\n\n"
                f"Current Reward Type: {current_type}\n"
                "This referral reward can only be selected once."
            )
            return

        await query.message.reply_text(
            "❌ Failed to save referral reward choice."
        )
        return

    if reward_type == "fixed":
        reward_result = add_fixed_referral_reward(
            referrer_user_id=referral["referrer_user_id"],
            amount=REFERRAL_FIXED_REWARD,
        )

        await query.edit_message_text(
            "✅ Referral Reward Selected\n\n"
            "💵 Reward Type: Fixed Reward\n"
            f"💰 Added to Main Balance: ৳ {reward_result['amount']:.2f}\n\n"
            "📌 Lifetime commission has been disabled for this referral."
        )

    elif reward_type == "lifetime":
        await query.edit_message_text(
            "✅ Referral Reward Selected\n\n"
            "♾️ Reward Type: Lifetime Commission\n"
            "📌 Fixed reward has been disabled for this referral.\n"
            "💰 Future valid work from this referral will generate commission for you."
        )

    else:
        await query.message.reply_text(
            "❌ Invalid reward type."
        )