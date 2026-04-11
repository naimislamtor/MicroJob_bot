from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
)

from config import BOT_TOKEN

# handlers
from handlers.start import start_command
from handlers.text_input import text_message_handler

from handlers.admin_batch import (
    export_pending_batch_command,
    list_batches_command,
    batch_page_callback,
    review_batch_button_callback,
    review_valid_command,
    batch_report_button_callback,
)

from handlers.referral import referral_reward_choice_callback

from handlers.admin_manage import (
    rank_select_callback,
    rate_type_pick_callback,
    rate_pick_callback,
    referral_rate_type_pick_callback,
    referral_rate_pick_callback,
    vip_apply_callback,
    admin_cancel_callback,
)


def main():
    app = Application.builder().token(BOT_TOKEN).build()

    # start
    app.add_handler(CommandHandler("start", start_command))

    # text handler
    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            text_message_handler
        )
    )

    # admin batch commands
    app.add_handler(CommandHandler("export_pending_batch", export_pending_batch_command))
    app.add_handler(CommandHandler("list_batches", list_batches_command))
    app.add_handler(CommandHandler("review_valid", review_valid_command))

    # batch callbacks
    app.add_handler(CallbackQueryHandler(
        batch_page_callback,
        pattern="^batch_page:"
    ))

    app.add_handler(CallbackQueryHandler(
        review_batch_button_callback,
        pattern="^review_batch:"
    ))

    app.add_handler(CallbackQueryHandler(
        batch_report_button_callback,
        pattern="^batch_report:"
    ))

    # referral reward
    app.add_handler(CallbackQueryHandler(
        referral_reward_choice_callback,
        pattern="^ref_reward:"
    ))

    # rank change
    app.add_handler(CallbackQueryHandler(
        rank_select_callback,
        pattern="^rank_select:"
    ))

    # rate update
    app.add_handler(CallbackQueryHandler(
        rate_type_pick_callback,
        pattern="^rate_type:"
    ))

    app.add_handler(CallbackQueryHandler(
        rate_pick_callback,
        pattern="^rate_pick:"
    ))

    # referral rate update
    app.add_handler(CallbackQueryHandler(
        referral_rate_type_pick_callback,
        pattern="^ref_rate_type:"
    ))

    app.add_handler(CallbackQueryHandler(
        referral_rate_pick_callback,
        pattern="^ref_rate_pick:"
    ))

    # vip
    app.add_handler(CallbackQueryHandler(
        vip_apply_callback,
        pattern="^vip_apply:"
    ))

    # cancel
    app.add_handler(CallbackQueryHandler(
        admin_cancel_callback,
        pattern="^admin_cancel"
    ))

    app.run_polling()


if __name__ == "__main__":
    main()