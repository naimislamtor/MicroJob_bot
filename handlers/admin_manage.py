from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from config import ADMIN_IDS, RANKS, VIP_ALLOWED_DURATIONS
from database import (
    get_user_by_id,
    get_user_by_username,
    update_user_rank,
    get_rank_rate,
    update_rank_rate,
    set_admin_action_session,
    get_admin_action_session,
    clear_admin_action_session,
    apply_vip_membership,
    get_referral_rate,
    update_referral_rate,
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
            InlineKeyboardButton("Diamond", callback_data=f"rank_select:{target_user_id}:Diamond"),
        ],
        [
            InlineKeyboardButton("VIP", callback_data=f"rank_select:{target_user_id}:VIP"),
        ],
        [
            InlineKeyboardButton("❌ Cancel", callback_data="admin_cancel")
        ]
    ])


def rank_rate_type_inline_keyboard():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🍪 Cookie Rate", callback_data="rate_type:cookie"),
            InlineKeyboardButton("🔐 2FA Rate", callback_data="rate_type:2fa"),
        ],
        [
            InlineKeyboardButton("❌ Cancel", callback_data="admin_cancel")
        ]
    ])


def referral_rate_type_inline_keyboard():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🍪 Cookie Referral", callback_data="ref_rate_type:cookie"),
            InlineKeyboardButton("🔐 2FA Referral", callback_data="ref_rate_type:2fa"),
        ],
        [
            InlineKeyboardButton("❌ Cancel", callback_data="admin_cancel")
        ]
    ])


def rank_rate_inline_keyboard(work_type):
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("Bronze", callback_data=f"rate_pick:{work_type}:Bronze"),
            InlineKeyboardButton("Silver", callback_data=f"rate_pick:{work_type}:Silver"),
        ],
        [
            InlineKeyboardButton("Gold", callback_data=f"rate_pick:{work_type}:Gold"),
            InlineKeyboardButton("Diamond", callback_data=f"rate_pick:{work_type}:Diamond"),
        ],
        [
            InlineKeyboardButton("VIP", callback_data=f"rate_pick:{work_type}:VIP"),
        ],
        [
            InlineKeyboardButton("❌ Cancel", callback_data="admin_cancel")
        ]
    ])


def referral_rate_inline_keyboard(work_type):
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("Bronze", callback_data=f"ref_rate_pick:{work_type}:Bronze"),
            InlineKeyboardButton("Silver", callback_data=f"ref_rate_pick:{work_type}:Silver"),
        ],
        [
            InlineKeyboardButton("Gold", callback_data=f"ref_rate_pick:{work_type}:Gold"),
            InlineKeyboardButton("Diamond", callback_data=f"ref_rate_pick:{work_type}:Diamond"),
        ],
        [
            InlineKeyboardButton("VIP", callback_data=f"ref_rate_pick:{work_type}:VIP"),
        ],
        [
            InlineKeyboardButton("❌ Cancel", callback_data="admin_cancel")
        ]
    ])


def vip_duration_inline_keyboard(target_user_id):
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("15 Days", callback_data=f"vip_apply:{target_user_id}:15_days"),
            InlineKeyboardButton("30 Days", callback_data=f"vip_apply:{target_user_id}:30_days"),
        ],
        [
            InlineKeyboardButton("❌ Cancel", callback_data="admin_cancel")
        ]
    ])


def get_work_type_label(work_type):
    return "Cookie" if work_type == "cookie" else "2FA"


async def notify_user_rank_changed(
    bot,
    user_telegram_id,
    old_rank,
    new_rank,
    change_type="manual",
):
    if not user_telegram_id:
        return

    if change_type == "auto":
        text = (
            "🎉 Congratulations!\n\n"
            "🚀 Your rank has been upgraded automatically.\n"
            f"🏅 Old Rank: {old_rank}\n"
            f"🌟 New Rank: {new_rank}\n\n"
            "💡 Keep working to unlock the next level."
        )
    else:
        text = (
            "🎉 Rank Updated\n\n"
            f"🏅 Old Rank: {old_rank}\n"
            f"🌟 New Rank: {new_rank}\n\n"
            "💡 Your new rank is now active for future submissions."
        )

    try:
        await bot.send_message(chat_id=user_telegram_id, text=text)
    except Exception:
        pass


async def notify_user_vip_applied(
    bot,
    user_telegram_id,
    old_rank,
    vip_expires_at,
    duration_key,
):
    if not user_telegram_id:
        return

    duration_text = "15 Days" if duration_key == "15_days" else "30 Days"

    text = (
        "👑 VIP Membership Activated\n\n"
        f"🏅 Previous Rank: {old_rank}\n"
        "🌟 New Rank: VIP\n"
        f"⏳ Duration: {duration_text}\n"
        f"📅 Expires At: {vip_expires_at}\n\n"
        "💡 After expiry, your rank will return automatically to your previous rank."
    )

    try:
        await bot.send_message(chat_id=user_telegram_id, text=text)
    except Exception:
        pass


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

    await notify_user_rank_changed(
        bot=context.bot,
        user_telegram_id=target_user["telegram_id"],
        old_rank=result["old_rank"],
        new_rank=result["new_rank"],
        change_type="manual",
    )


async def start_rank_rate_update_flow(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user

    if telegram_user.id not in ADMIN_IDS:
        await update.message.reply_text("❌ Access Denied")
        return

    clear_admin_action_session(telegram_user.id)

    await update.message.reply_text(
        "💵 Rank Rate Update\n\n"
        "Select which work type rate you want to update:",
        reply_markup=rank_rate_type_inline_keyboard()
    )


async def start_referral_rate_update_flow(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user

    if telegram_user.id not in ADMIN_IDS:
        await update.message.reply_text("❌ Access Denied")
        return

    clear_admin_action_session(telegram_user.id)

    await update.message.reply_text(
        "💸 Referral Rate Update\n\n"
        "Select which referral rate type you want to update:",
        reply_markup=referral_rate_type_inline_keyboard()
    )


async def rate_type_pick_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    telegram_user = query.from_user

    if telegram_user.id not in ADMIN_IDS:
        await query.message.reply_text("❌ Access Denied")
        return

    data = query.data or ""
    parts = data.split(":")
    if len(parts) != 2:
        await query.message.reply_text("❌ Invalid rate type action")
        return

    _, work_type = parts

    if work_type not in {"cookie", "2fa"}:
        await query.message.reply_text("❌ Invalid work type")
        return

    set_admin_action_session(
        admin_telegram_id=telegram_user.id,
        action_type="awaiting_rate_rank_pick",
        temp_value=work_type
    )

    await query.message.reply_text(
        "💵 Rank Rate Update\n\n"
        f"📂 Selected Type: {get_work_type_label(work_type)}\n\n"
        "Now select a rank:",
        reply_markup=rank_rate_inline_keyboard(work_type)
    )


async def referral_rate_type_pick_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    telegram_user = query.from_user

    if telegram_user.id not in ADMIN_IDS:
        await query.message.reply_text("❌ Access Denied")
        return

    data = query.data or ""
    parts = data.split(":")
    if len(parts) != 2:
        await query.message.reply_text("❌ Invalid referral rate type action")
        return

    _, work_type = parts

    if work_type not in {"cookie", "2fa"}:
        await query.message.reply_text("❌ Invalid work type")
        return

    set_admin_action_session(
        admin_telegram_id=telegram_user.id,
        action_type="awaiting_referral_rate_rank_pick",
        temp_value=work_type
    )

    await query.message.reply_text(
        "💸 Referral Rate Update\n\n"
        f"📂 Selected Type: {get_work_type_label(work_type)} Referral\n\n"
        "Now select a rank:",
        reply_markup=referral_rate_inline_keyboard(work_type)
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
    if len(parts) != 3:
        await query.message.reply_text("❌ Invalid rate action")
        return

    _, work_type, rank_name = parts

    if work_type not in {"cookie", "2fa"}:
        await query.message.reply_text("❌ Invalid work type")
        return

    if rank_name not in set(RANKS):
        await query.message.reply_text("❌ Invalid rank")
        return

    current_rate = get_rank_rate(rank_name, work_type)
    if current_rate is None:
        current_rate = 0.0

    set_admin_action_session(
        admin_telegram_id=telegram_user.id,
        action_type="awaiting_rate_value",
        selected_rank=rank_name,
        temp_value=work_type
    )

    await query.message.reply_text(
        "💵 Rank Rate Update\n\n"
        f"📂 Selected Type: {get_work_type_label(work_type)}\n"
        f"🏅 Selected Rank: {rank_name}\n"
        f"💰 Current Rate: ৳ {current_rate:.2f}\n\n"
        "Now send the new rate.\n"
        "Example:\n"
        "`2.60`",
        parse_mode="Markdown",
        reply_markup=get_admin_cancel_keyboard()
    )


async def referral_rate_pick_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    telegram_user = query.from_user

    if telegram_user.id not in ADMIN_IDS:
        await query.message.reply_text("❌ Access Denied")
        return

    data = query.data or ""
    parts = data.split(":")
    if len(parts) != 3:
        await query.message.reply_text("❌ Invalid referral rate action")
        return

    _, work_type, rank_name = parts

    if work_type not in {"cookie", "2fa"}:
        await query.message.reply_text("❌ Invalid work type")
        return

    if rank_name not in set(RANKS):
        await query.message.reply_text("❌ Invalid rank")
        return

    current_rate = get_referral_rate(rank_name, work_type)
    if current_rate is None:
        current_rate = 0.0

    set_admin_action_session(
        admin_telegram_id=telegram_user.id,
        action_type="awaiting_referral_rate_value",
        selected_rank=rank_name,
        temp_value=work_type
    )

    await query.message.reply_text(
        "💸 Referral Rate Update\n\n"
        f"📂 Selected Type: {get_work_type_label(work_type)} Referral\n"
        f"🏅 Selected Rank: {rank_name}\n"
        f"💰 Current Referral Rate: ৳ {current_rate:.2f}\n\n"
        "Now send the new referral rate.\n"
        "Example:\n"
        "`0.10`",
        parse_mode="Markdown",
        reply_markup=get_admin_cancel_keyboard()
    )


async def process_rate_value_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user
    raw_text = (update.message.text or "").strip()

    if telegram_user.id not in ADMIN_IDS:
        return

    session = get_admin_action_session(telegram_user.id)
    if not session:
        return

    action_type = session["action_type"]
    selected_rank = session["selected_rank"]
    work_type = session["temp_value"] or "cookie"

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

    if action_type == "awaiting_rate_value":
        result = update_rank_rate(selected_rank, new_rate, work_type)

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
            f"📂 Type: {get_work_type_label(result['work_type'])}\n"
            f"🏅 Rank: {result['rank_name']}\n"
            f"💰 Old Rate: {old_rate_text}\n"
            f"🌟 New Rate: ৳ {result['new_rate']:.2f}\n"
            "📌 Future submissions will use this rate.",
            reply_markup=get_admin_menu_keyboard()
        )
        return

    if action_type == "awaiting_referral_rate_value":
        result = update_referral_rate(selected_rank, new_rate, work_type)

        if "error" in result:
            await update.message.reply_text(
                "❌ Referral rate update failed",
                reply_markup=get_admin_menu_keyboard()
            )
            clear_admin_action_session(telegram_user.id)
            return

        clear_admin_action_session(telegram_user.id)

        old_rate_text = f"৳ {result['old_rate']:.2f}" if result["old_rate"] is not None else "Not Set"

        await update.message.reply_text(
            "✅ Referral Rate Updated Successfully\n\n"
            f"📂 Type: {get_work_type_label(result['work_type'])} Referral\n"
            f"🏅 Rank: {result['rank_name']}\n"
            f"💰 Old Referral Rate: {old_rate_text}\n"
            f"🌟 New Referral Rate: ৳ {result['new_rate']:.2f}",
            reply_markup=get_admin_menu_keyboard()
        )
        return


async def start_vip_membership_flow(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user

    if telegram_user.id not in ADMIN_IDS:
        await update.message.reply_text("❌ Access Denied")
        return

    set_admin_action_session(
        admin_telegram_id=telegram_user.id,
        action_type="awaiting_vip_target"
    )

    await update.message.reply_text(
        "👑 VIP Membership\n\n"
        "🆔 Send User ID or Username\n\n"
        "Example:\n"
        "12\n"
        "or\n"
        "@username",
        reply_markup=get_admin_cancel_keyboard()
    )


async def process_vip_target_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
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

    username_text = f"@{target_user['username']}" if target_user["username"] else "Not Set"
    status_text = "Active" if target_user["is_active"] == 1 else "Inactive"

    set_admin_action_session(
        admin_telegram_id=telegram_user.id,
        action_type="awaiting_vip_duration",
        target_user_id=target_user["id"],
        target_username=target_user["username"]
    )

    await update.message.reply_text(
        "👤 User Found for VIP Membership\n\n"
        f"🆔 User ID: {target_user['id']}\n"
        f"🔗 Username: {username_text}\n"
        f"🏅 Current Rank: {target_user['rank']}\n"
        f"✅ Status: {status_text}\n\n"
        "Select VIP duration:",
        reply_markup=vip_duration_inline_keyboard(target_user["id"])
    )


async def vip_apply_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    telegram_user = query.from_user

    if telegram_user.id not in ADMIN_IDS:
        await query.message.reply_text("❌ Access Denied")
        return

    data = query.data or ""
    parts = data.split(":")
    if len(parts) != 3:
        await query.message.reply_text("❌ Invalid VIP action")
        return

    _, user_id_text, duration_key = parts

    try:
        user_id = int(user_id_text)
    except ValueError:
        await query.message.reply_text("❌ Invalid user ID")
        return

    if duration_key not in VIP_ALLOWED_DURATIONS:
        await query.message.reply_text("❌ Invalid VIP duration")
        return

    target_user = get_user_by_id(user_id)
    if not target_user:
        await query.message.reply_text("❌ User not found")
        clear_admin_action_session(telegram_user.id)
        return

    result = apply_vip_membership(
        user_id=user_id,
        duration_key=duration_key,
        changed_by=telegram_user.id,
    )

    if "error" in result:
        await query.message.reply_text(
            "❌ VIP membership apply failed",
            reply_markup=get_admin_menu_keyboard()
        )
        clear_admin_action_session(telegram_user.id)
        return

    clear_admin_action_session(telegram_user.id)

    duration_text = "15 Days" if duration_key == "15_days" else "30 Days"

    await query.message.reply_text(
        "✅ VIP Membership Applied Successfully\n\n"
        f"🆔 User ID: {result['user_id']}\n"
        f"🏅 Old Rank: {result['old_rank']}\n"
        f"🌟 New Rank: {result['new_rank']}\n"
        f"⏳ Duration: {duration_text}\n"
        f"📅 Expires At: {result['vip_expires_at']}",
        reply_markup=get_admin_menu_keyboard()
    )

    await notify_user_vip_applied(
        bot=context.bot,
        user_telegram_id=target_user["telegram_id"],
        old_rank=result["old_rank"],
        vip_expires_at=result["vip_expires_at"],
        duration_key=duration_key,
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