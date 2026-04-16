from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes

from config import ADMIN_IDS
from database import (
    find_user_by_id_or_username,
    ban_user_by_id,
    unban_user_by_id,
    get_user_by_id,
    set_admin_action_session,
    get_admin_action_session,
    clear_admin_action_session,
)
from handlers.menu import get_admin_menu_keyboard
from handlers.dynamic_text import render_dynamic_text


def build_user_moderation_keyboard(user_id: int, is_banned: int):
    buttons = []

    if is_banned:
        buttons.append([
            InlineKeyboardButton("✅ Unban", callback_data=f"user_unban:{user_id}")
        ])
    else:
        buttons.append([
            InlineKeyboardButton("🚫 Ban", callback_data=f"user_ban:{user_id}")
        ])

    buttons.append([
        InlineKeyboardButton("📩 Notice", callback_data=f"user_notice:{user_id}")
    ])

    return InlineKeyboardMarkup(buttons)


def build_user_moderation_text(result: dict):
    username_text = f"@{result['username']}" if result["username"] else "Not Set"
    status_text = "Banned 🚫" if result["is_banned"] else "Active ✅"

    text = (
        "👤 User Moderation Panel\n\n"
        f"🆔 User ID: {result['id']}\n"
        f"👤 Name: {result['full_name']}\n"
        f"🔗 Username: {username_text}\n"
        f"🏅 Rank: {result['rank']}\n"
        f"📌 Status: {status_text}\n"
        f"💵 Main Balance: ৳ {result['main_balance']:.2f}\n"
        f"🕓 Hold Balance: ৳ {result['hold_balance']:.2f}\n"
    )

    if result["is_banned"]:
        text += f"\n❌ Ban Reason: {result['ban_reason'] or 'Not Provided'}\n"
        if result["banned_at"]:
            text += f"📅 Banned At: {result['banned_at']}\n"

    return text


async def find_user_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_id = update.effective_user.id

    if telegram_id not in ADMIN_IDS:
        await update.message.reply_text("❌ Access Denied")
        return

    if not context.args:
        await update.message.reply_text(
            "Usage:\n"
            "/find_user user_id\n"
            "/find_user username",
            reply_markup=get_admin_menu_keyboard()
        )
        return

    value = " ".join(context.args).strip().lstrip("@")
    result = find_user_by_id_or_username(value)

    if "error" in result:
        await update.message.reply_text(
            "❌ User not found.",
            reply_markup=get_admin_menu_keyboard()
        )
        return

    await update.message.reply_text(
        build_user_moderation_text(result),
        reply_markup=build_user_moderation_keyboard(result["id"], result["is_banned"])
    )


async def user_ban_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    telegram_id = query.from_user.id
    if telegram_id not in ADMIN_IDS:
        await query.message.reply_text("❌ Access Denied")
        return

    data = query.data or ""
    parts = data.split(":")
    if len(parts) != 2:
        await query.message.reply_text("❌ Invalid action")
        return

    user_id = int(parts[1])
    user = get_user_by_id(user_id)

    if not user:
        await query.message.reply_text("❌ User not found")
        return

    set_admin_action_session(
        admin_telegram_id=telegram_id,
        action_type="user_ban_reason",
        target_user_id=user_id
    )

    await query.message.reply_text(
        "🚫 Ban User\n\n"
        f"👤 Target User ID: {user_id}\n\n"
        "Now send ban reason.\n\n"
        "Example:\n"
        "Multiple suspicious activity"
    )


async def user_unban_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    telegram_id = query.from_user.id
    if telegram_id not in ADMIN_IDS:
        await query.message.reply_text("❌ Access Denied")
        return

    data = query.data or ""
    parts = data.split(":")
    if len(parts) != 2:
        await query.message.reply_text("❌ Invalid action")
        return

    user_id = int(parts[1])
    user = get_user_by_id(user_id)

    if not user:
        await query.message.reply_text("❌ User not found")
        return

    ok = unban_user_by_id(user_id)

    if not ok:
        await query.message.reply_text(
            "❌ Unban failed.",
            reply_markup=get_admin_menu_keyboard()
        )
        return

    try:
        await context.bot.send_message(
            chat_id=user["telegram_id"],
            text=(
                "✅ Account Restored\n\n"
                "Your account has been unbanned.\n"
                "You can now use submit and withdraw again."
            )
        )
    except Exception:
        pass

    result = find_user_by_id_or_username(str(user_id))

    await query.message.reply_text(
        "✅ User Unbanned Successfully\n\n" + build_user_moderation_text(result),
        reply_markup=build_user_moderation_keyboard(result["id"], result["is_banned"])
    )


async def user_notice_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    telegram_id = query.from_user.id
    if telegram_id not in ADMIN_IDS:
        await query.message.reply_text("❌ Access Denied")
        return

    data = query.data or ""
    parts = data.split(":")
    if len(parts) != 2:
        await query.message.reply_text("❌ Invalid action")
        return

    user_id = int(parts[1])
    user = get_user_by_id(user_id)

    if not user:
        await query.message.reply_text("❌ User not found")
        return

    set_admin_action_session(
        admin_telegram_id=telegram_id,
        action_type="user_notice_message",
        target_user_id=user_id
    )

    await query.message.reply_text(
        "📩 Send Notice\n\n"
        f"👤 Target User ID: {user_id}\n\n"
        "Now send the notice message.\n\n"
        "Dynamic variables you can use:\n"
        "{name}\n{balance}\n{rank}"
    )


async def process_admin_user_moderation_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_id = update.effective_user.id

    if telegram_id not in ADMIN_IDS:
        return False

    session = get_admin_action_session(telegram_id)
    if not session:
        return False

    action_type = session["action_type"]
    if action_type not in {"user_ban_reason", "user_notice_message"}:
        return False

    text = (update.message.text or "").strip()
    target_user_id = session["target_user_id"]

    user = get_user_by_id(target_user_id)
    if not user:
        clear_admin_action_session(telegram_id)
        await update.message.reply_text(
            "❌ User not found.",
            reply_markup=get_admin_menu_keyboard()
        )
        return True

    if action_type == "user_ban_reason":
        ok = ban_user_by_id(target_user_id, text)
        clear_admin_action_session(telegram_id)

        if not ok:
            await update.message.reply_text(
                "❌ Ban failed.",
                reply_markup=get_admin_menu_keyboard()
            )
            return True

        try:
            await context.bot.send_message(
                chat_id=user["telegram_id"],
                text=(
                    "🚫 Account Restricted\n\n"
                    "Your account has been banned.\n"
                    f"Reason: {text}\n\n"
                    "You cannot submit accounts or withdraw at this time."
                )
            )
        except Exception:
            pass

        result = find_user_by_id_or_username(str(target_user_id))

        await update.message.reply_text(
            "✅ User Banned Successfully\n\n" + build_user_moderation_text(result),
            reply_markup=build_user_moderation_keyboard(result["id"], result["is_banned"])
        )
        return True

    if action_type == "user_notice_message":
        rendered_message = render_dynamic_text(
            text=text,
            user_id=target_user_id
        )

        clear_admin_action_session(telegram_id)

        try:
            await context.bot.send_message(
                chat_id=user["telegram_id"],
                text=rendered_message
            )
        except Exception:
            await update.message.reply_text(
                "❌ Notice send failed.",
                reply_markup=get_admin_menu_keyboard()
            )
            return True

        result = find_user_by_id_or_username(str(target_user_id))

        await update.message.reply_text(
            "✅ Notice Sent Successfully\n\n" + build_user_moderation_text(result),
            reply_markup=build_user_moderation_keyboard(result["id"], result["is_banned"])
        )
        return True

    return False