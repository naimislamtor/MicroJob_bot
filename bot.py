from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, filters
from config import BOT_TOKEN
from handlers.start import start_command
from handlers.profile import profile_command
from handlers.submit import submit_command
from handlers.text_input import text_message_handler
from handlers.admin_batch import (
    export_pending_batch_command,
    list_batches_command,
    review_valid_command,
    review_batch_button_callback,
    batch_report_button_callback,
    batch_page_callback,
)
from handlers.admin_manage import (
    rank_select_callback,
    rate_pick_callback,
    admin_cancel_callback,
)


def main():
    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("profile", profile_command))
    app.add_handler(CommandHandler("submit", submit_command))

    app.add_handler(CommandHandler("export_pending_batch", export_pending_batch_command))
    app.add_handler(CommandHandler("list_batches", list_batches_command))
    app.add_handler(CommandHandler("review_valid", review_valid_command))

    app.add_handler(CallbackQueryHandler(review_batch_button_callback, pattern=r"^review_batch:"))
    app.add_handler(CallbackQueryHandler(batch_report_button_callback, pattern=r"^batch_report:"))
    app.add_handler(CallbackQueryHandler(batch_page_callback, pattern=r"^batch_page:"))

    app.add_handler(CallbackQueryHandler(rank_select_callback, pattern=r"^rank_select:"))
    app.add_handler(CallbackQueryHandler(rate_pick_callback, pattern=r"^rate_pick:"))
    app.add_handler(CallbackQueryHandler(admin_cancel_callback, pattern=r"^admin_cancel$"))

    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_message_handler))

    print("Bot is running...")
    app.run_polling()


if __name__ == "__main__":
    main()