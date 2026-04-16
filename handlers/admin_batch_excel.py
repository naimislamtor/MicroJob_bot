import os
import tempfile
from openpyxl import load_workbook
from telegram import Update
from telegram.ext import ContextTypes

from config import ADMIN_IDS
from database import (
    get_batch_by_code,
    set_admin_review_session,
    get_admin_review_session,
    clear_admin_review_session,
    review_batch_by_valid_usernames,
)
from handlers.admin_batch import (
    get_batch_type_label,
    notify_users_after_review,
    process_rank_updates_after_review,
    process_referrals_after_review,
    process_weekly_ranking_after_review,
    build_referral_commission_payload,
)
from handlers.referral_commission import process_referral_commission_after_review


def extract_valid_usernames_from_excel(file_path: str):
    workbook = load_workbook(filename=file_path, read_only=True, data_only=True)
    worksheet = workbook.worksheets[0]

    usernames = []
    seen = set()

    for row in worksheet.iter_rows(min_row=1, max_col=1, values_only=True):
        value = row[0]

        if value is None:
            continue

        username = str(value).strip()
        if not username:
            continue

        lowered = username.lower()

        if lowered in {
            "username",
            "usernames",
            "valid username",
            "valid usernames",
            "account username",
            "account usernames",
        }:
            continue

        username = username.lstrip("@").strip()

        if not username:
            continue

        lowered = username.lower()
        if lowered in seen:
            continue

        seen.add(lowered)
        usernames.append(username)

    workbook.close()
    return usernames


async def review_excel_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user

    if telegram_user.id not in ADMIN_IDS:
        await update.message.reply_text(
            "❌ Access Denied\n\nOnly admin can use this command."
        )
        return

    if not context.args:
        await update.message.reply_text(
            "⚠️ Review Excel Format\n\n"
            "Use this command:\n\n"
            "/review_excel BATCH-CODE\n\n"
            "Then send the Excel file.\n\n"
            "Excel rule:\n"
            "• First sheet will be used\n"
            "• Column A must contain valid usernames"
        )
        return

    batch_code = " ".join(context.args).strip()
    batch = get_batch_by_code(batch_code)

    if not batch:
        await update.message.reply_text(
            "❌ Invalid Batch Code\n\nNo batch found with this code."
        )
        return

    if batch["status"] != "open":
        await update.message.reply_text(
            "⚠️ This batch is already reviewed or closed."
        )
        return

    set_admin_review_session(
        admin_telegram_id=telegram_user.id,
        batch_code=batch_code,
        status="awaiting_excel_file"
    )

    await update.message.reply_text(
        "📥 Excel Review Mode Started\n\n"
        f"📂 Type: {get_batch_type_label(batch['batch_type'])}\n"
        f"🧾 Selected Batch:\n`{batch_code}`\n\n"
        "Now send the Excel file.\n\n"
        "Excel file rules:\n"
        "• First sheet will be used\n"
        "• Column A = valid usernames\n"
        "• Duplicate usernames will be ignored\n"
        "• Empty rows will be ignored",
        parse_mode="Markdown"
    )


async def excel_review_document_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user

    if telegram_user.id not in ADMIN_IDS:
        return

    session = get_admin_review_session(telegram_user.id)
    if not session:
        return

    if session["status"] != "awaiting_excel_file":
        return

    document = update.message.document
    if not document:
        return

    file_name = (document.file_name or "").lower()
    if not file_name.endswith(".xlsx"):
        await update.message.reply_text(
            "❌ Invalid File Type\n\nPlease send an `.xlsx` Excel file only.",
            parse_mode="Markdown"
        )
        return

    temp_file_path = None

    try:
        telegram_file = await document.get_file()

        with tempfile.NamedTemporaryFile(delete=False, suffix=".xlsx") as tmp_file:
            temp_file_path = tmp_file.name

        await telegram_file.download_to_drive(custom_path=temp_file_path)

        valid_usernames = extract_valid_usernames_from_excel(temp_file_path)

        if not valid_usernames:
            await update.message.reply_text(
                "❌ No valid usernames found in Column A.\n\n"
                "Please check the Excel file and send again."
            )
            return

        result = review_batch_by_valid_usernames(
            session["selected_batch_code"],
            valid_usernames
        )

        if "error" in result:
            error_map = {
                "batch_not_found": "❌ Batch not found.",
                "batch_already_reviewed": "⚠️ This batch has already been reviewed.",
                "no_pending_accounts_in_batch": "📭 No pending accounts found in this batch."
            }
            await update.message.reply_text(
                error_map.get(result["error"], "❌ Excel review failed.")
            )
            clear_admin_review_session(telegram_user.id)
            return

        clear_admin_review_session(telegram_user.id)

        text = (
            "✅ Excel Batch Review Completed\n\n"
            f"📂 Type: {get_batch_type_label(result['batch_type'])}\n"
            f"🧾 Batch Code:\n`{result['batch_code']}`\n\n"
            f"📄 Excel Valid Usernames Read: {len(valid_usernames)}\n"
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

    except Exception as e:
        await update.message.reply_text(
            f"❌ Excel review failed.\n\nError: {e}"
        )
    finally:
        if temp_file_path and os.path.exists(temp_file_path):
            try:
                os.remove(temp_file_path)
            except Exception:
                pass