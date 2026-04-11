from database import (
    get_lifetime_referrals_for_user,
    get_referral_commission_rate,
    add_main_balance,
    get_user_by_id,
    get_connection,
)


async def process_referral_commission_after_review(bot, per_user):
    if not per_user:
        return

    conn = get_connection()
    cursor = conn.cursor()

    for referred_user_id, summary in per_user.items():

        referrals = get_lifetime_referrals_for_user(referred_user_id)
        if not referrals:
            continue

        work_type = summary.get("work_type", "cookie")
        valid_count = summary.get("valid_count", 0)

        if valid_count <= 0:
            continue

        for ref in referrals:
            referrer_user_id = ref["referrer_user_id"]
            referral_id = ref["id"]

            rate = get_referral_commission_rate(
                referrer_user_id,
                work_type
            )

            commission = valid_count * rate

            if commission <= 0:
                continue

            add_main_balance(
                user_id=referrer_user_id,
                amount=commission
            )

            cursor.execute(
                """
                INSERT INTO referral_commission_logs (
                    referrer_user_id,
                    referred_user_id,
                    referral_id,
                    work_type,
                    valid_count,
                    rate,
                    amount
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    referrer_user_id,
                    referred_user_id,
                    referral_id,
                    work_type,
                    valid_count,
                    rate,
                    commission
                )
            )

            referrer = get_user_by_id(referrer_user_id)
            referred = get_user_by_id(referred_user_id)

            if not referrer:
                continue

            referred_name = referred["full_name"] if referred else "Referral User"

            text = (
                "💰 Referral Commission Earned\n\n"
                f"👤 From: {referred_name}\n"
                f"📊 Valid: {valid_count}\n"
                f"💵 Commission: ৳ {commission:.2f}\n\n"
                "♾ Lifetime referral income"
            )

            try:
                await bot.send_message(
                    chat_id=referrer["telegram_id"],
                    text=text
                )
            except Exception:
                pass

    conn.commit()
    conn.close()