import math
import os
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from config import ADMIN_IDS
from database import (
    create_pending_review_batch,
    get_batch_accounts,
    get_batch_by_code,
    get_open_batches,
    get_recent_batches,
    set_admin_review_session,
    clear_admin_review_session,
    review_batch_by_valid_usernames,
    get_connection,
    get_batch_report,
)
from handlers.menu import get_admin_menu_keyboard


BATCHES_PER_PAGE = 5


async def export_pending_batch_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user

    if telegram_user.id not in ADMIN_IDS:
        await update.message.reply_text(
            "❌ Access Denied\n\nOnly admin can use this command."
        )
        return

    batch_info = create_pending_review_batch()

    if not batch_info:
        await update.message.reply_text(
            "📭 No Pending Accounts\n\nThere are no new pending accounts available for export."
        )
        return

    batch_id = batch_info["batch_id"]
    batch_code = batch_info["batch_code"]
    total_accounts = batch_info["total_accounts"]

    rows = get_batch_accounts(batch_id)

    export_dir = "exports"
    os.makedirs(export_dir, exist_ok=True)

    file_path = os.path.join(export_dir, f"{batch_code}.xlsx")

    wb = Workbook()
    ws = wb.active
    ws.title = "Pending Accounts"

    headers = [
        "Serial",
        "Username",
        "Password",
        "User Full Name",
        "Telegram Username",
        "Submitted At"
    ]

    ws.append(headers)

    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for index, row in enumerate(rows, start=1):
        telegram_username = f"@{row['telegram_username']}" if row["telegram_username"] else ""
        ws.append([
            index,
            row["account_username"],
            row["account_password"],
            row["full_name"],
            telegram_username,
            row["created_at"]
        ])

    column_widths = {
        "A": 10,
        "B": 25,
        "C": 25,
        "D": 25,
        "E": 20,
        "F": 22,
    }

    for col, width in column_widths.items():
        ws.column_dimensions[col].width = width

    wb.save(file_path)

    caption = (
        "📦 Pending Batch Export Ready\n\n"
        f"🧾 Batch Code:\n`{batch_code}`\n\n"
        f"📊 Total Accounts: {total_accounts}\n"
        f"📄 File Format: Excel (.xlsx)\n\n"
        f"⚡ Ready Review Command:\n`/review_valid {batch_code}`"
    )

    with open(file_path, "rb") as f:
        await update.message.reply_document(
            document=f,
            filename=f"{batch_code}.xlsx",
            caption=caption,
            parse_mode="Markdown"
        )


def build_batch_nav_keyboard(mode: str, page: int, total_pages: int):
    buttons = []

    row = []
    if page > 1:
        row.append(
            InlineKeyboardButton(
                "⬅️ Prev",
                callback_data=f"batch_page:{mode}:{page - 1}"
            )
        )
    if page < total_pages:
        row.append(
            InlineKeyboardButton(
                "➡️ Next",
                callback_data=f"batch_page:{mode}:{page + 1}"
            )
        )
    if row:
        buttons.append(row)

    toggle_mode = "reviewed" if mode == "pending" else "pending"
    toggle_label = "🔄 Reviewed" if mode == "pending" else "🔄 Pending"
    buttons.append([
        InlineKeyboardButton(
            toggle_label,
            callback_data=f"batch_page:{toggle_mode}:1"
        )
    ])

    return InlineKeyboardMarkup(buttons)


async def send_batch_page(chat, mode: str, page: int):
    if mode == "pending":
        all_batches = list(get_open_batches(limit=1000))
        title = "📦 Pending Batches"
    else:
        all_batches = [b for b in get_recent_batches(limit=1000) if b["status"] == "reviewed"]
        title = "✅ Reviewed Batches"

    total_batches = len(all_batches)

    if total_batches == 0:
        empty_text = (
            f"{title}\n\n"
            "📭 No batches found in this section."
        )

        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "🔄 Reviewed" if mode == "pending" else "🔄 Pending",
                    callback_data=f"batch_page:{'reviewed' if mode == 'pending' else 'pending'}:1"
                )
            ]
        ])

        await chat.send_message(empty_text, reply_markup=keyboard)
        return

    total_pages = max(1, math.ceil(total_batches / BATCHES_PER_PAGE))
    if page < 1:
        page = 1
    if page > total_pages:
        page = total_pages

    start_index = (page - 1) * BATCHES_PER_PAGE
    end_index = start_index + BATCHES_PER_PAGE
    page_batches = all_batches[start_index:end_index]

    header_text = (
        f"{title}\n\n"
        f"📄 Page: {page}/{total_pages}\n"
        f"📚 Total Batches: {total_batches}"
    )
    await chat.send_message(header_text)

    for batch in page_batches:
        if mode == "pending":
            text = (
                "📦 Pending Batch\n\n"
                f"🧾 Batch Code:\n`{batch['batch_code']}`\n\n"
                f"📊 Accounts: {batch['total_accounts']}\n"
                f"📌 Status: Open"
            )

            keyboard = InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "✅ Review This Batch",
                        callback_data=f"review_batch:{batch['batch_code']}"
                    )
                ]
            ])
        else:
            text = (
                "✅ Reviewed Batch\n\n"
                f"🧾 Batch Code:\n`{batch['batch_code']}`\n\n"
                f"📊 Accounts: {batch['total_accounts']}\n"
                f"📌 Status: Reviewed"
            )

            keyboard = InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "📊 Batch Report",
                        callback_data=f"batch_report:{batch['batch_code']}"
                    )
                ]
            ])

        await chat.send_message(
            text,
            reply_markup=keyboard,
            parse_mode="Markdown"
        )

    await chat.send_message(
        "📌 Batch Navigation",
        reply_markup=build_batch_nav_keyboard(mode, page, total_pages)
    )


async def list_batches_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user

    if telegram_user.id not in ADMIN_IDS:
        await update.message.reply_text(
            "❌ Access Denied\n\nOnly admin can use this command."
        )
        return

    await send_batch_page(update.effective_chat, mode="pending", page=1)


async def batch_page_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    telegram_user = query.from_user

    if telegram_user.id not in ADMIN_IDS:
        await query.message.reply_text(
            "❌ Access Denied\n\nOnly admin can use this action."
        )
        return

    data = query.data or ""
    prefix = "batch_page:"
    if not data.startswith(prefix):
        return

    payload = data[len(prefix):]
    parts = payload.split(":")

    if len(parts) != 2:
        await query.message.reply_text("❌ Invalid batch page action.")
        return

    mode = parts[0].strip()
    try:
        page = int(parts[1])
    except ValueError:
        page = 1

    if mode not in {"pending", "reviewed"}:
        mode = "pending"

    await send_batch_page(query.message.chat, mode=mode, page=page)


async def review_batch_button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    telegram_user = query.from_user

    if telegram_user.id not in ADMIN_IDS:
        await query.edit_message_text(
            "❌ Access Denied\n\nOnly admin can use this action."
        )
        return

    data = query.data or ""
    prefix = "review_batch:"
    if not data.startswith(prefix):
        await query.answer("Invalid action.")
        return

    batch_code = data[len(prefix):].strip()
    batch = get_batch_by_code(batch_code)

    if not batch:
        await query.message.reply_text(
            "❌ Invalid Batch Code\n\nNo batch found with this code."
        )
        return

    if batch["status"] != "open":
        await query.message.reply_text(
            "⚠️ This batch is already reviewed or closed."
        )
        return

    set_admin_review_session(
        admin_telegram_id=telegram_user.id,
        batch_code=batch_code,
        status="awaiting_valid_usernames"
    )

    await query.message.reply_text(
        "✅ Batch Selected for Review\n\n"
        f"🧾 Selected Batch:\n`{batch_code}`\n\n"
        "✍️ Now send valid usernames in this format:\n\n"
        "`username1|username2|username3`\n\n"
        "💡 You only need to send valid usernames.\n"
        "The rest of this batch will be auto rejected.",
        parse_mode="Markdown"
    )


async def batch_report_button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    telegram_user = query.from_user

    if telegram_user.id not in ADMIN_IDS:
        await query.message.reply_text(
            "❌ Access Denied\n\nOnly admin can use this action."
        )
        return

    data = query.data or ""
    prefix = "batch_report:"
    if not data.startswith(prefix):
        await query.answer("Invalid action.")
        return

    batch_code = data[len(prefix):].strip()
    report = get_batch_report(batch_code)

    if not report:
        await query.message.reply_text(
            "❌ Batch not found\n\nPlease check the batch code."
        )
        return

    text = (
        "📊 Batch Report\n\n"
        f"🧾 Batch Code: {report['batch_code']}\n"
        f"📌 Status: {report['status'].title()}\n"
        f"📥 Total Reviewed: {report['total_reviewed']}\n"
        f"✅ Valid: {report['valid_count']}\n"
        f"❌ Rejected: {report['rejected_count']}\n\n"
        f"💰 Total Added to Main Balance: ৳ {report['total_added']:.2f}\n"
        f"🕓 Total Hold Cleared: ৳ {report['total_hold_cleared']:.2f}\n\n"
        f"👥 Users Affected: {report['users_affected']}\n"
        f"📅 Created At: {report['created_at']}\n"
        f"🧮 Reviewed At: {report['reviewed_at'] or 'Not Reviewed Yet'}"
    )

    if report["top_users"]:
        text += "\n\n🏆 Top 5 Users in This Batch\n"
        for index, user in enumerate(report["top_users"], start=1):
            text += (
                f"{index}. {user['full_name']} "
                f"(ID: {user['user_id']}) → ৳ {user['approved_amount']:.2f}\n"
            )

    await query.message.reply_text(text)


async def review_valid_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user

    if telegram_user.id not in ADMIN_IDS:
        await update.message.reply_text(
            "❌ Access Denied\n\nOnly admin can use this command."
        )
        return

    message_text = update.message.text or ""
    lines = message_text.splitlines()

    if len(lines) < 2:
        await update.message.reply_text(
            "⚠️ Review Format\n\n"
            "Use this format:\n\n"
            "/review_valid BATCH-CODE\n"
            "user1|user2|user3"
        )
        return

    first_line_parts = lines[0].split(maxsplit=1)
    if len(first_line_parts) < 2:
        await update.message.reply_text(
            "❌ Batch Code Missing\n\n"
            "Example:\n"
            "/review_valid BATCH-20260406-210000\n"
            "user1|user2|user3"
        )
        return

    batch_code = first_line_parts[1].strip()

    batch = get_batch_by_code(batch_code)
    if not batch:
        await update.message.reply_text(
            "❌ Invalid Batch Code\n\nNo batch found with this code."
        )
        return

    raw_valid_text = "\n".join(lines[1:]).replace("\n", "|")
    valid_usernames = [item.strip() for item in raw_valid_text.split("|") if item.strip()]

    if not valid_usernames:
        await update.message.reply_text(
            "❌ No valid usernames found in your input."
        )
        return

    result = review_batch_by_valid_usernames(batch_code, valid_usernames)

    if "error" in result:
        error_map = {
            "batch_not_found": "❌ Batch not found.",
            "batch_already_reviewed": "⚠️ This batch has already been reviewed.",
            "no_pending_accounts_in_batch": "📭 No pending accounts found in this batch."
        }
        await update.message.reply_text(error_map.get(result["error"], "❌ Review failed."))
        return

    clear_admin_review_session(telegram_user.id)

    text = (
        "✅ Batch Review Completed\n\n"
        f"🧾 Batch Code:\n`{result['batch_code']}`\n\n"
        f"📦 Reviewed Accounts: {result['total_accounts']}\n"
        f"✅ Valid: {result['total_valid']}\n"
        f"❌ Rejected: {result['total_rejected']}\n\n"
        "💡 Only this batch was reviewed. New submissions remain safe."
    )

    await update.message.reply_text(text, parse_mode="Markdown")
    await notify_users_after_review(context.bot, result["per_user"])


async def notify_users_after_review(bot, per_user):
    if not per_user:
        return

    conn = get_connection()
    cursor = conn.cursor()

    for user_id, summary in per_user.items():
        cursor.execute("""
            SELECT telegram_id
            FROM users
            WHERE id = ?
        """, (user_id,))
        user = cursor.fetchone()

        if not user:
            continue

        rejected_text = "None"
        if summary["rejected_usernames"]:
            rejected_text = "\n".join(summary["rejected_usernames"][:20])

        text = (
            "📊 Review Update\n\n"
            f"✅ Valid Accounts: {summary['valid_count']}\n"
            f"❌ Rejected Accounts: {summary['rejected_count']}\n"
            f"💰 Added to Main Balance: ৳ {summary['approved_amount']:.2f}\n"
            f"🕓 Removed from Hold Balance: ৳ {summary['hold_deduct']:.2f}\n\n"
            f"❌ Rejected Usernames:\n{rejected_text}"
        )

        try:
            await bot.send_message(chat_id=user["telegram_id"], text=text)
        except Exception:
            pass

    conn.close()