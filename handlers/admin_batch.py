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
    process_user_rank_updates_after_review,
    check_and_mark_referral_valid_for_user,
    get_user_by_id,
    update_weekly_ranking_after_review,
    apply_weekly_bonus_if_needed,
)
from handlers.admin_manage import notify_user_rank_changed
from handlers.referral import build_referral_reward_choice_keyboard
from handlers.referral_commission import process_referral_commission_after_review

BATCHES_PER_PAGE = 5


def get_batch_type_label(batch_type: str):
    return "🍪 Cookie" if batch_type == "cookie" else "🔐 2FA"


def get_batch_type_value_from_mode(mode: str):
    if mode.startswith("cookie_"):
        return "cookie"
    if mode.startswith("twofa_"):
        return "2fa"
    return "cookie"


def get_status_value_from_mode(mode: str):
    if mode.endswith("_reviewed"):
        return "reviewed"
    return "pending"


def build_batch_type_keyboard():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🍪 Cookie Pending", callback_data="batch_page:cookie_pending:1"),
            InlineKeyboardButton("🔐 2FA Pending", callback_data="batch_page:twofa_pending:1"),
        ],
        [
            InlineKeyboardButton("🍪 Cookie Reviewed", callback_data="batch_page:cookie_reviewed:1"),
            InlineKeyboardButton("🔐 2FA Reviewed", callback_data="batch_page:twofa_reviewed:1"),
        ]
    ])


def export_batch_to_excel(batch_code: str):
    batch = get_batch_by_code(batch_code)

    if not batch:
        return {"error": "batch_not_found"}

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT sa.id,
               sa.user_id,
               sa.submit_type,
               sa.account_username,
               sa.account_password,
               sa.account_extra,
               sa.account_2fa_key,
               sa.status,
               sa.created_at,
               sa.reviewed_at,
               u.full_name,
               u.username AS telegram_username
        FROM submission_accounts sa
        JOIN users u ON sa.user_id = u.id
        WHERE sa.review_batch_id = ?
        ORDER BY sa.id ASC
        """,
        (batch["id"],),
    )
    rows = cursor.fetchall()
    conn.close()

    if not rows:
        return {"error": "no_accounts_in_batch"}

    export_dir = "exports"
    os.makedirs(export_dir, exist_ok=True)

    file_path = os.path.join(export_dir, f"{batch_code}.xlsx")

    wb = Workbook()
    ws = wb.active
    ws.title = "Batch Accounts"

    if batch["batch_type"] == "cookie":
        headers = [
            "Serial",
            "Username",
            "Password",
            "Extra",
            "Status",
            "User Full Name",
            "Telegram Username",
            "Submitted At",
            "Reviewed At",
        ]
    else:
        headers = [
            "Serial",
            "Username",
            "Password",
            "2FA Key",
            "Status",
            "User Full Name",
            "Telegram Username",
            "Submitted At",
            "Reviewed At",
        ]

    ws.append(headers)

    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for index, row in enumerate(rows, start=1):
        telegram_username = f"@{row['telegram_username']}" if row["telegram_username"] else ""

        if batch["batch_type"] == "cookie":
            ws.append([
                index,
                row["account_username"],
                row["account_password"],
                row["account_extra"] or "",
                row["status"],
                row["full_name"],
                telegram_username,
                row["created_at"],
                row["reviewed_at"] or "",
            ])
        else:
            ws.append([
                index,
                row["account_username"],
                row["account_password"],
                row["account_2fa_key"] or "",
                row["status"],
                row["full_name"],
                telegram_username,
                row["created_at"],
                row["reviewed_at"] or "",
            ])

    column_widths = {
        "A": 10,
        "B": 25,
        "C": 25,
        "D": 35,
        "E": 14,
        "F": 25,
        "G": 22,
        "H": 22,
        "I": 22,
    }

    for col, width in column_widths.items():
        ws.column_dimensions[col].width = width

    wb.save(file_path)

    return {
        "success": True,
        "file_path": file_path,
        "batch_code": batch["batch_code"],
        "batch_type": batch["batch_type"],
        "status": batch["status"],
        "total_accounts": len(rows),
    }


async def download_batch_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user

    if telegram_user.id not in ADMIN_IDS:
        await update.message.reply_text(
            "❌ Access Denied\n\nOnly admin can use this command."
        )
        return

    if not context.args:
        await update.message.reply_text(
            "⚠️ Download Format\n\n"
            "Use this command:\n\n"
            "`/download_batch BATCH-CODE`\n\n"
            "Example:\n"
            "`/download_batch COOKIE-BATCH-20260411-101500`",
            parse_mode="Markdown"
        )
        return

    batch_code = " ".join(context.args).strip()
    result = export_batch_to_excel(batch_code)

    if "error" in result:
        error_map = {
            "batch_not_found": "❌ Batch not found.\n\nPlease check the batch code.",
            "no_accounts_in_batch": "📭 No accounts found in this batch."
        }
        await update.message.reply_text(error_map.get(result["error"], "❌ Export failed."))
        return

    caption = (
        "📥 Batch File Download Ready\n\n"
        f"🧾 Batch Code:\n`{result['batch_code']}`\n\n"
        f"📂 Type: {get_batch_type_label(result['batch_type'])}\n"
        f"📌 Status: {result['status'].title()}\n"
        f"📊 Total Accounts: {result['total_accounts']}\n"
        "📄 File Format: Excel (.xlsx)"
    )

    with open(result["file_path"], "rb") as f:
        await update.message.reply_document(
            document=f,
            filename=f"{result['batch_code']}.xlsx",
            caption=caption,
            parse_mode="Markdown"
        )


async def export_pending_batch_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user

    if telegram_user.id not in ADMIN_IDS:
        await update.message.reply_text(
            "❌ Access Denied\n\nOnly admin can use this command."
        )
        return

    batch_type = "cookie"

    if context.args:
        raw_type = (context.args[0] or "").strip().lower()
        if raw_type in {"cookie", "cookies"}:
            batch_type = "cookie"
        elif raw_type in {"2fa", "twofa"}:
            batch_type = "2fa"
        else:
            await update.message.reply_text(
                "⚠️ Export Format\n\n"
                "Use this command:\n\n"
                "`/export_pending_batch cookie`\n"
                "or\n"
                "`/export_pending_batch 2fa`",
                parse_mode="Markdown"
            )
            return
    else:
        await update.message.reply_text(
            "⚠️ Export Format\n\n"
            "Use this command:\n\n"
            "`/export_pending_batch cookie`\n"
            "or\n"
            "`/export_pending_batch 2fa`",
            parse_mode="Markdown"
        )
        return

    batch_info = create_pending_review_batch(batch_type=batch_type)

    if not batch_info:
        await update.message.reply_text(
            f"📭 No Pending {get_batch_type_label(batch_type)} Accounts\n\n"
            "There are no new pending accounts available for export."
        )
        return

    result = export_batch_to_excel(batch_info["batch_code"])

    if "error" in result:
        await update.message.reply_text("❌ Batch export failed.")
        return

    caption = (
        "📦 Pending Batch Export Ready\n\n"
        f"📂 Type: {get_batch_type_label(result['batch_type'])}\n"
        f"🧾 Batch Code:\n`{result['batch_code']}`\n\n"
        f"📊 Total Accounts: {result['total_accounts']}\n"
        f"📄 File Format: Excel (.xlsx)\n\n"
        f"⚡ Ready Review Command:\n`/review_valid {result['batch_code']}`"
    )

    with open(result["file_path"], "rb") as f:
        await update.message.reply_document(
            document=f,
            filename=f"{result['batch_code']}.xlsx",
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

    if mode == "cookie_pending":
        buttons.append([
            InlineKeyboardButton("🔄 Cookie Reviewed", callback_data="batch_page:cookie_reviewed:1"),
            InlineKeyboardButton("🔁 2FA Pending", callback_data="batch_page:twofa_pending:1"),
        ])
    elif mode == "cookie_reviewed":
        buttons.append([
            InlineKeyboardButton("🔄 Cookie Pending", callback_data="batch_page:cookie_pending:1"),
            InlineKeyboardButton("🔁 2FA Reviewed", callback_data="batch_page:twofa_reviewed:1"),
        ])
    elif mode == "twofa_pending":
        buttons.append([
            InlineKeyboardButton("🔄 2FA Reviewed", callback_data="batch_page:twofa_reviewed:1"),
            InlineKeyboardButton("🔁 Cookie Pending", callback_data="batch_page:cookie_pending:1"),
        ])
    elif mode == "twofa_reviewed":
        buttons.append([
            InlineKeyboardButton("🔄 2FA Pending", callback_data="batch_page:twofa_pending:1"),
            InlineKeyboardButton("🔁 Cookie Reviewed", callback_data="batch_page:cookie_reviewed:1"),
        ])

    buttons.append([
        InlineKeyboardButton("📂 All Batch Sections", callback_data="batch_page:selector:1")
    ])

    return InlineKeyboardMarkup(buttons)


async def send_batch_selector(chat):
    await chat.send_message(
        "📦 Batch Sections\n\nPlease choose which batch section you want to view.",
        reply_markup=build_batch_type_keyboard()
    )


async def send_batch_page(chat, mode: str, page: int):
    if mode == "selector":
        await send_batch_selector(chat)
        return

    batch_type = get_batch_type_value_from_mode(mode)
    status_mode = get_status_value_from_mode(mode)

    type_label = "🍪 Cookie" if batch_type == "cookie" else "🔐 2FA"

    if status_mode == "pending":
        all_batches = list(get_open_batches(limit=1000, batch_type=batch_type))
        title = f"{type_label} Pending Batches"
    else:
        all_batches = [b for b in get_recent_batches(limit=1000, batch_type=batch_type) if b["status"] == "reviewed"]
        title = f"{type_label} Reviewed Batches"

    total_batches = len(all_batches)

    if total_batches == 0:
        empty_text = (
            f"{title}\n\n"
            "📭 No batches found in this section."
        )

        await chat.send_message(
            empty_text,
            reply_markup=build_batch_nav_keyboard(mode, 1, 1)
        )
        return

    total_pages = max(1, math.ceil(total_batches / BATCHES_PER_PAGE))
    page = max(1, min(page, total_pages))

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
        batch_type_text = get_batch_type_label(batch["batch_type"])

        if status_mode == "pending":
            text = (
                "📦 Pending Batch\n\n"
                f"📂 Type: {batch_type_text}\n"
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
                f"📂 Type: {batch_type_text}\n"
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
        await update.message.reply_text("❌ Access Denied\n\nOnly admin can use this command.")
        return

    await send_batch_selector(update.effective_chat)


async def batch_page_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    telegram_user = query.from_user

    if telegram_user.id not in ADMIN_IDS:
        await query.message.reply_text("❌ Access Denied\n\nOnly admin can use this action.")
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

    valid_modes = {"selector", "cookie_pending", "cookie_reviewed", "twofa_pending", "twofa_reviewed"}
    if mode not in valid_modes:
        mode = "selector"

    await send_batch_page(query.message.chat, mode=mode, page=page)


async def review_batch_button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    telegram_user = query.from_user

    if telegram_user.id not in ADMIN_IDS:
        await query.edit_message_text("❌ Access Denied\n\nOnly admin can use this action.")
        return

    data = query.data or ""
    prefix = "review_batch:"
    if not data.startswith(prefix):
        await query.answer("Invalid action.")
        return

    batch_code = data[len(prefix):].strip()
    batch = get_batch_by_code(batch_code)

    if not batch:
        await query.message.reply_text("❌ Invalid Batch Code\n\nNo batch found with this code.")
        return

    if batch["status"] != "open":
        await query.message.reply_text("⚠️ This batch is already reviewed or closed.")
        return

    set_admin_review_session(
        admin_telegram_id=telegram_user.id,
        batch_code=batch_code,
        status="awaiting_valid_usernames"
    )

    await query.message.reply_text(
        "✅ Batch Selected for Review\n\n"
        f"📂 Type: {get_batch_type_label(batch['batch_type'])}\n"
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
        await query.message.reply_text("❌ Access Denied\n\nOnly admin can use this action.")
        return

    data = query.data or ""
    prefix = "batch_report:"
    if not data.startswith(prefix):
        await query.answer("Invalid action.")
        return

    batch_code = data[len(prefix):].strip()
    report = get_batch_report(batch_code)

    if not report:
        await query.message.reply_text("❌ Batch not found\n\nPlease check the batch code.")
        return

    text = (
        "📊 Batch Report\n\n"
        f"📂 Type: {get_batch_type_label(report['batch_type'])}\n"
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

    await query.message.reply_text(text)


async def review_valid_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user

    if telegram_user.id not in ADMIN_IDS:
        await update.message.reply_text("❌ Access Denied\n\nOnly admin can use this command.")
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
            "/review_valid COOKIE-BATCH-20260406-210000\n"
            "user1|user2|user3"
        )
        return

    batch_code = first_line_parts[1].strip()

    batch = get_batch_by_code(batch_code)
    if not batch:
        await update.message.reply_text("❌ Invalid Batch Code\n\nNo batch found with this code.")
        return

    raw_valid_text = "\n".join(lines[1:]).replace("\n", "|")
    valid_usernames = [item.strip() for item in raw_valid_text.split("|") if item.strip()]

    if not valid_usernames:
        await update.message.reply_text("❌ No valid usernames found in your input.")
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
        f"📂 Type: {get_batch_type_label(result['batch_type'])}\n"
        f"🧾 Batch Code:\n`{result['batch_code']}`\n\n"
        f"📦 Reviewed Accounts: {result['total_accounts']}\n"
        f"✅ Valid: {result['total_valid']}\n"
        f"❌ Rejected: {result['total_rejected']}\n\n"
        "💡 Only this batch was reviewed. New submissions remain safe."
    )

    await update.message.reply_text(text, parse_mode="Markdown")

    await notify_users_after_review(context.bot, result["per_user"])
    await process_rank_updates_after_review(context.bot, result["per_user"])
    await process_referrals_after_review(context.bot, result["per_user"])
    await process_referral_commission_after_review(
        context.bot,
        build_referral_commission_payload(result["per_user"], result["batch_type"])
    )
    await process_weekly_ranking_after_review(result["per_user"], result["batch_type"])


def build_referral_commission_payload(per_user, batch_type):
    payload = {}

    for user_id, summary in per_user.items():
        payload[user_id] = {
            "approved_amount": summary.get("approved_amount", 0.0),
            "valid_count": summary.get("valid_count", 0),
            "work_type": batch_type,
        }

    return payload


async def process_weekly_ranking_after_review(per_user, batch_type):
    if not per_user:
        return

    for user_id, summary in per_user.items():
        valid_count = summary.get("valid_count", 0)
        if valid_count > 0:
            update_weekly_ranking_after_review(
                user_id=user_id,
                batch_type=batch_type,
                valid_count=valid_count
            )

    apply_weekly_bonus_if_needed()


async def process_rank_updates_after_review(bot, per_user):
    if not per_user:
        return

    conn = get_connection()
    cursor = conn.cursor()

    for user_id in per_user.keys():
        cursor.execute("SELECT telegram_id FROM users WHERE id = ?", (user_id,))
        user = cursor.fetchone()

        if not user:
            continue

        rank_process_result = process_user_rank_updates_after_review(user_id)

        vip_result = rank_process_result.get("vip_result", {})
        auto_result = rank_process_result.get("auto_result", {})

        if vip_result.get("expired"):
            await notify_user_rank_changed(
                bot=bot,
                user_telegram_id=user["telegram_id"],
                old_rank=vip_result["old_rank"],
                new_rank=vip_result["new_rank"],
                change_type="manual",
            )

        if auto_result.get("upgraded"):
            await notify_user_rank_changed(
                bot=bot,
                user_telegram_id=user["telegram_id"],
                old_rank=auto_result["old_rank"],
                new_rank=auto_result["new_rank"],
                change_type="auto",
            )

    conn.close()


async def process_referrals_after_review(bot, per_user):
    if not per_user:
        return

    for referred_user_id in per_user.keys():
        referral_result = check_and_mark_referral_valid_for_user(referred_user_id)

        if not referral_result.get("became_valid"):
            continue

        referrer_user_id = referral_result["referrer_user_id"]
        referred_user = get_user_by_id(referred_user_id)
        referrer_user = get_user_by_id(referrer_user_id)

        if not referrer_user:
            continue

        referred_name = referred_user["full_name"] if referred_user else "Your referral"

        text = (
            "🎉 Referral Became Valid\n\n"
            f"👤 Referral User: {referred_name}\n"
            "✅ Status: Valid Referral Counted\n\n"
            "Now choose your reward option:"
        )

        try:
            await bot.send_message(
                chat_id=referrer_user["telegram_id"],
                text=text,
                reply_markup=build_referral_reward_choice_keyboard(referral_result["referral_id"])
            )
        except Exception:
            pass


async def notify_users_after_review(bot, per_user):
    if not per_user:
        return

    conn = get_connection()
    cursor = conn.cursor()

    for user_id, summary in per_user.items():
        cursor.execute("SELECT telegram_id FROM users WHERE id = ?", (user_id,))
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