from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes

from config import ADMIN_IDS
from database import (
    get_rank_list_for_broadcast,
    get_active_users_for_broadcast,
    set_admin_action_session,
    get_admin_action_session,
    clear_admin_action_session,
)
from handlers.menu import get_admin_menu_keyboard
from handlers.dynamic_text import render_dynamic_text


def build_broadcast_rank_keyboard():
    rank_buttons = []

    for rank in get_rank_list_for_broadcast():
        rank_buttons.append([
            InlineKeyboardButton(rank, callback_data=f"broadcast_rank:{rank}")
        ])

    rank_buttons.insert(0, [
        InlineKeyboardButton("All Users", callback_data="broadcast_rank:ALL")
    ])

    return InlineKeyboardMarkup(rank_buttons)


async def broadcast_panel_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_id = update.effective_user.id

    if telegram_id not in ADMIN_IDS:
        await update.message.reply_text("❌ Access Denied")
        return

    await update.message.reply_text(
        "📢 Broadcast Panel\n\n"
        "প্রথমে কোন group-এ message পাঠাতে চান সেটা নির্বাচন করুন:",
        reply_markup=build_broadcast_rank_keyboard()
    )


async def broadcast_rank_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    telegram_id = query.from_user.id

    if telegram_id not in ADMIN_IDS:
        await query.message.reply_text("❌ Access Denied")
        return

    data = query.data or ""
    parts = data.split(":", 1)

    if len(parts) != 2:
        await query.message.reply_text("❌ Invalid action")
        return

    selected_rank = parts[1]

    users = get_active_users_for_broadcast(selected_rank)
    total_users = len(users)

    set_admin_action_session(
        admin_telegram_id=telegram_id,
        action_type="broadcast_message_input",
        selected_rank=selected_rank
    )

    target_label = "All Active Users" if selected_rank == "ALL" else f"{selected_rank} Users"

    await query.message.reply_text(
        "📢 Broadcast Target Selected\n\n"
        f"🎯 Target: {target_label}\n"
        f"👥 Total Users: {total_users}\n\n"
        "এখন broadcast message পাঠান।\n\n"
        "Dynamic variables use করতে পারবেন:\n"
        "{name}\n{first_name}\n{username}\n{rank}\n{balance}"
    )


async def process_broadcast_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_id = update.effective_user.id

    if telegram_id not in ADMIN_IDS:
        return False

    session = get_admin_action_session(telegram_id)
    if not session:
        return False

    if session["action_type"] != "broadcast_message_input":
        return False

    raw_message = (update.message.text or "").strip()
    selected_rank = session["selected_rank"]

    users = get_active_users_for_broadcast(selected_rank)

    success_count = 0
    failed_count = 0

    for user in users:
        try:
            rendered_message = render_dynamic_text(
                text=raw_message,
                user_id=user["id"]
            )

            await context.bot.send_message(
                chat_id=user["telegram_id"],
                text=rendered_message
            )
            success_count += 1
        except Exception:
            failed_count += 1

    clear_admin_action_session(telegram_id)

    target_label = "All Active Users" if selected_rank == "ALL" else f"{selected_rank} Users"

    await update.message.reply_text(
        "✅ Broadcast Completed\n\n"
        f"🎯 Target: {target_label}\n"
        f"✅ Success: {success_count}\n"
        f"❌ Failed: {failed_count}",
        reply_markup=get_admin_menu_keyboard()
    )

    return True