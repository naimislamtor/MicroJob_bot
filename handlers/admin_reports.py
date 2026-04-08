from telegram import Update
from telegram.ext import ContextTypes
from config import ADMIN_IDS
from database import update_user_rank, get_batch_report, get_system_report


async def set_rank_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user

    if telegram_user.id not in ADMIN_IDS:
        await update.message.reply_text(
            "❌ Access Denied\n\nOnly admin can use this command."
        )
        return

    if len(context.args) != 2:
        await update.message.reply_text(
            "⚠️ Rank Update Format\n\n"
            "Use this format:\n"
            "/set_rank USER_ID RANK\n\n"
            "Example:\n"
            "/set_rank 5 Gold"
        )
        return

    try:
        user_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("❌ Invalid User ID")
        return

    new_rank = context.args[1].strip().title()

    result = update_user_rank(
        user_id=user_id,
        new_rank=new_rank,
        changed_by=telegram_user.id,
        reason="manual"
    )

    if "error" in result:
        if result["error"] == "user_not_found":
            await update.message.reply_text("❌ User not found")
            return

        if result["error"] == "invalid_rank":
            await update.message.reply_text(
                "❌ Invalid Rank\n\nAllowed ranks:\nBronze, Silver, Gold, VIP"
            )
            return

        await update.message.reply_text("❌ Rank update failed")
        return

    await update.message.reply_text(
        "✅ Rank Updated Successfully\n\n"
        f"🆔 User ID: {result['user_id']}\n"
        f"🏅 Old Rank: {result['old_rank']}\n"
        f"🌟 New Rank: {result['new_rank']}\n"
        "💵 New rate will apply to future submissions."
    )


async def batch_report_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user

    if telegram_user.id not in ADMIN_IDS:
        await update.message.reply_text(
            "❌ Access Denied\n\nOnly admin can use this command."
        )
        return

    if len(context.args) != 1:
        await update.message.reply_text(
            "⚠️ Batch Report Format\n\n"
            "Use this format:\n"
            "/batch_report BATCH-CODE"
        )
        return

    batch_code = context.args[0].strip()
    report = get_batch_report(batch_code)

    if not report:
        await update.message.reply_text(
            "❌ Batch not found\n\nPlease check the batch code and try again."
        )
        return

    text = (
        "📦 Batch Report\n\n"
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

    await update.message.reply_text(text)


async def system_report_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user

    if telegram_user.id not in ADMIN_IDS:
        await update.message.reply_text(
            "❌ Access Denied\n\nOnly admin can use this command."
        )
        return

    report = get_system_report()

    text = (
        "📊 System Report\n\n"
        f"👥 Total Users: {report['total_users']}\n"
        f"✅ Active Users: {report['active_users']}\n\n"
        f"📥 Pending Accounts: {report['pending_accounts']}\n"
        f"📦 Open Batches: {report['open_batches']}\n"
        f"✅ Reviewed Batches: {report['reviewed_batches']}\n\n"
        f"💰 Total Main Balance: ৳ {report['total_main_balance']:.2f}\n"
        f"🕓 Total Hold Balance: ৳ {report['total_hold_balance']:.2f}\n"
        f"📈 Total Earned: ৳ {report['total_earned']:.2f}\n\n"
        f"📅 Today Submitted: {report['today_submitted']}\n"
        f"✅ Today Valid: {report['today_valid']}\n"
        f"❌ Today Rejected: {report['today_rejected']}\n"
        f"💵 Today Payout: ৳ {report['today_payout']:.2f}"
    )

    await update.message.reply_text(text)