from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
)

from config import BOT_TOKEN
from handlers.admin_batch_excel import (
    review_excel_command,
    excel_review_document_handler,
)
from handlers.start import start_command
from handlers.text_input import text_message_handler, check_balance_command

from handlers.admin_batch import (
    export_pending_batch_command,
    download_batch_command,
    list_batches_command,
    batch_page_callback,
    review_batch_button_callback,
    review_valid_command,
    batch_report_button_callback,
)

from handlers.referral import referral_reward_choice_callback
from handlers.weekly_ranking import weekly_find_me_callback
from handlers.admin_withdraw import (
    withdraw_approve_callback,
    withdraw_reject_callback,
)
from handlers.admin_user_moderation import (
    find_user_command,
    user_ban_callback,
    user_unban_callback,
    user_notice_callback,
)
from handlers.admin_broadcast import (
    broadcast_rank_callback,
)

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

    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("check_balance", check_balance_command))
    app.add_handler(CommandHandler("find_user", find_user_command))

    app.add_handler(
        MessageHandler(
            filters.Document.ALL,
            excel_review_document_handler
        )
    )
    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            text_message_handler
        )
    )

    app.add_handler(CommandHandler("export_pending_batch", export_pending_batch_command))
    app.add_handler(CommandHandler("download_batch", download_batch_command))
    app.add_handler(CommandHandler("list_batches", list_batches_command))
    app.add_handler(CommandHandler("review_valid", review_valid_command))
    app.add_handler(CommandHandler("review_excel", review_excel_command))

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

    app.add_handler(CallbackQueryHandler(
        referral_reward_choice_callback,
        pattern="^ref_reward:"
    ))

    app.add_handler(CallbackQueryHandler(
        weekly_find_me_callback,
        pattern="^weekly_find_me$"
    ))

    app.add_handler(CallbackQueryHandler(
        withdraw_approve_callback,
        pattern="^wd_approve:"
    ))

    app.add_handler(CallbackQueryHandler(
        withdraw_reject_callback,
        pattern="^wd_reject:"
    ))

    app.add_handler(CallbackQueryHandler(
        user_ban_callback,
        pattern="^user_ban:"
    ))

    app.add_handler(CallbackQueryHandler(
        user_unban_callback,
        pattern="^user_unban:"
    ))

    app.add_handler(CallbackQueryHandler(
        user_notice_callback,
        pattern="^user_notice:"
    ))

    app.add_handler(CallbackQueryHandler(
        broadcast_rank_callback,
        pattern="^broadcast_rank:"
    ))

    app.add_handler(CallbackQueryHandler(
        rank_select_callback,
        pattern="^rank_select:"
    ))

    app.add_handler(CallbackQueryHandler(
        rate_type_pick_callback,
        pattern="^rate_type:"
    ))

    app.add_handler(CallbackQueryHandler(
        rate_pick_callback,
        pattern="^rate_pick:"
    ))

    app.add_handler(CallbackQueryHandler(
        referral_rate_type_pick_callback,
        pattern="^ref_rate_type:"
    ))

    app.add_handler(CallbackQueryHandler(
        referral_rate_pick_callback,
        pattern="^ref_rate_pick:"
    ))

    app.add_handler(CallbackQueryHandler(
        vip_apply_callback,
        pattern="^vip_apply:"
    ))

    app.add_handler(CallbackQueryHandler(
        admin_cancel_callback,
        pattern="^admin_cancel"
    ))

    app.run_polling()


if __name__ == "__main__":
    main()