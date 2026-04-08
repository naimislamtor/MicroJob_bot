from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from config import ADMIN_IDS
from database import (
    get_user_by_id,
    get_user_by_username,
    update_user_rank,
    get_rank_rate,
    update_rank_rate,
    set_admin_action_session,
    get_admin_action_session,
    clear_admin_action_session,
)
from handlers.menu import get_admin_menu_keyboard, get_admin_cancel_keyboard


def rank_inline_keyboard(target_user_id):
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("Bronze", callback_data=f"rank_select:{target_user_id}:Bronze"),
            InlineKeyboardButton("Silver", callback_data=f"rank_select:{target_user_id}:Silver"),
        ],
        [
            InlineKeyboardButton("Gold", callback_data=f"rank_select:{target_user_id}:Gold"),
            InlineKeyboardButton("VIP", callback_data=f"rank_select:{target_user_id}:VIP"),
        ],
        [
            InlineKeyboardButton("❌ Cancel", callback_data="admin_cancel")
        ]
    ])


def rank_rate_inline_keyboard():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("Bronze", callback_data="rate_pick:Bronze"),
            InlineKeyboardButton("Silver", callback_data="rate_pick:Silver"),
        ],
        [
            InlineKeyboardButton("Gold", callback_data="rate_pick:Gold"),
            InlineKeyboardButton("VIP", callback_data="rate_pick:VIP"),
        ],
        [
            InlineKeyboardButton("❌ Cancel", callback_data="admin_cancel")
        ]
    ])


async def start_rank_change_flow(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user

    if telegram_user.id not in ADMIN_IDS:
        await update.message.reply_text("❌ Access Denied")
        return

    set_admin_action_session(
        admin_telegram_id=telegram_user.id,
        action_type="awaiting_rank_target"
    )

    await update.message.reply_text(
        "🏅 Rank Change\n\n"
        "🆔 Send User ID or Username\n\n"
        "Example:\n"
        "12\n"
        "or\n"
        "@username",
        reply_markup=get_admin_cancel_keyboard()
    )


async def process_rank_target_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user
    raw_text = (update.message.text or "").strip()

    if telegram_user.id not in ADMIN_IDS:
        return

    target_user = None

    if raw_text.isdigit():
        target_user = get_user_by_id(int(raw_text))
    else:
        target_user = get_user_by_username(raw_text)

    if not target_user:
        await update.message.reply_text(
            "❌ User not found\n\n"
            "Please send a valid User ID or Username.\n"
            "Or tap Cancel.",
            reply_markup=get_admin_cancel_keyboard()
        )
        return

    status_text = "Active" if target_user["is_active"] == 1 else "Inactive"
    username_text = f"@{target_user['username']}" if target_user["username"] else "Not Set"

    set_admin_action_session(
        admin_telegram_id=telegram_user.id,
        action_type="awaiting_rank_choice",
        target_user_id=target_user["id"],
        target_username=target_user["username"]
    )

    text = (
        "👤 User Found\n\n"
        f"🆔 User ID: {target_user['id']}\n"
        f"🔗 Username: {username_text}\n"
        f"🏅 Current Rank: {target_user['rank']}\n"
        f"✅ Status: {status_text}\n\n"
        "Select new rank:"
    )

    await update.message.reply_text(
        text,
        reply_markup=rank_inline_keyboard(target_user["id"])
    )


async def rank_select_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    telegram_user = query.from_user

    if telegram_user.id not in ADMIN_IDS:
        await query.message.reply_text("❌ Access Denied")
        return

    data = query.data or ""
    parts = data.split(":")
    if len(parts) != 3:
        await query.message.reply_text("❌ Invalid rank action")
        return

    _, user_id_text, new_rank = parts

    try:
        user_id = int(user_id_text)
    except ValueError:
        await query.message.reply_text("❌ Invalid user ID")
        return

    target_user = get_user_by_id(user_id)
    if not target_user:
        await query.message.reply_text("❌ User not found")
        clear_admin_action_session(telegram_user.id)
        return

    if target_user["rank"] == new_rank:
        await query.message.reply_text(
            "ℹ️ No Change Needed\n\n"
            f"👤 User ID: {target_user['id']}\n"
            f"🏅 Current Rank is already: {new_rank}",
            reply_markup=get_admin_menu_keyboard()
        )
        clear_admin_action_session(telegram_user.id)
        return

    result = update_user_rank(
        user_id=user_id,
        new_rank=new_rank,
        changed_by=telegram_user.id,
        reason="manual"
    )

    if "error" in result:
        await query.message.reply_text("❌ Rank update failed")
        clear_admin_action_session(telegram_user.id)
        return

    clear_admin_action_session(telegram_user.id)

    await query.message.reply_text(
        "✅ Rank Updated Successfully\n\n"
        f"🆔 User ID: {result['user_id']}\n"
        f"🏅 Old Rank: {result['old_rank']}\n"
        f"🌟 New Rank: {result['new_rank']}\n"
        "💵 New rate will apply to future submissions.",
        reply_markup=get_admin_menu_keyboard()
    )


async def start_rank_rate_update_flow(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user

    if telegram_user.id not in ADMIN_IDS:
        await update.message.reply_text("❌ Access Denied")
        return

    clear_admin_action_session(telegram_user.id)

    await update.message.reply_text(
        "💵 Rank Rate Update\n\n"
        "Select a rank to update its rate:",
        reply_markup=rank_rate_inline_keyboard()
    )


async def rate_pick_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    telegram_user = query.from_user

    if telegram_user.id not in ADMIN_IDS:
        await query.message.reply_text("❌ Access Denied")
        return

    data = query.data or ""
    parts = data.split(":")
    if len(parts) != 2:
        await query.message.reply_text("❌ Invalid rate action")
        return

    _, rank_name = parts
    current_rate = get_rank_rate(rank_name)

    set_admin_action_session(
        admin_telegram_id=telegram_user.id,
        action_type="awaiting_rate_value",
        selected_rank=rank_name
    )

    await query.message.reply_text(
        "💵 Rank Rate Update\n\n"
        f"🏅 Selected Rank: {rank_name}\n"
        f"💰 Current Rate: ৳ {current_rate:.2f}\n\n"
        "Now send the new rate.\n"
        "Example:\n"
        "`2.60`",
        parse_mode="Markdown",
        reply_markup=get_admin_cancel_keyboard()
    )


async def process_rate_value_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user
    raw_text = (update.message.text or "").strip()

    if telegram_user.id not in ADMIN_IDS:
        return

    session = get_admin_action_session(telegram_user.id)
    if not session or session["action_type"] != "awaiting_rate_value":
        return

    selected_rank = session["selected_rank"]

    try:
        new_rate = float(raw_text)
    except ValueError:
        await update.message.reply_text(
            "❌ Invalid rate\n\n"
            "Please send a numeric value.\n"
            "Example:\n"
            "`2.60`",
            parse_mode="Markdown",
            reply_markup=get_admin_cancel_keyboard()
        )
        return

    if new_rate <= 0:
        await update.message.reply_text(
            "❌ Invalid rate\n\nRate must be greater than 0.",
            reply_markup=get_admin_cancel_keyboard()
        )
        return

    result = update_rank_rate(selected_rank, new_rate)

    if "error" in result:
        await update.message.reply_text(
            "❌ Rate update failed",
            reply_markup=get_admin_menu_keyboard()
        )
        clear_admin_action_session(telegram_user.id)
        return

    clear_admin_action_session(telegram_user.id)

    old_rate_text = f"৳ {result['old_rate']:.2f}" if result["old_rate"] is not None else "Not Set"

    await update.message.reply_text(
        "✅ Rate Updated Successfully\n\n"
        f"🏅 Rank: {result['rank_name']}\n"
        f"💰 Old Rate: {old_rate_text}\n"
        f"🌟 New Rate: ৳ {result['new_rate']:.2f}\n"
        "📌 Future submissions will use this rate.",
        reply_markup=get_admin_menu_keyboard()
    )


async def admin_cancel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    telegram_user = query.from_user
    clear_admin_action_session(telegram_user.id)

    await query.message.reply_text(
        "❌ Action Cancelled\n\nYou are back in Admin Menu.",
        reply_markup=get_admin_menu_keyboard()
    )


async def admin_cancel_text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user
    clear_admin_action_session(telegram_user.id)

    await update.message.reply_text(
        "❌ Action Cancelled\n\nYou are back in Admin Menu.",
        reply_markup=get_admin_menu_keyboard()
    )