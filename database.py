import sqlite3
from datetime import datetime, timedelta
from config import (
    DB_PATH,
    COOKIE_RANK_RATES,
    TWOFA_RANK_RATES,
    RANKS,
    AUTO_RANK_RULES,
    VIP_ALLOWED_DURATIONS,
    REFERRAL_VALIDATION_EFFECTIVE_COUNT,
    REFERRAL_FIXED_REWARD,
    COOKIE_REFERRAL_RATES,
    TWOFA_REFERRAL_RATES,
)


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def normalize_account_username(username):
    return username.strip().lower()


def get_user_by_telegram_id(telegram_id):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        "SELECT * FROM users WHERE telegram_id = ?",
        (telegram_id,),
    )
    user = cursor.fetchone()
    conn.close()
    return user


def get_user_by_id(user_id):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM users WHERE id = ?", (user_id,))
    user = cursor.fetchone()
    conn.close()
    return user


def get_user_by_username(username):
    clean_username = username.strip().lstrip("@").lower()

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT *
        FROM users
        WHERE LOWER(COALESCE(username, '')) = ?
        """,
        (clean_username,),
    )
    user = cursor.fetchone()

    conn.close()
    return user


def create_user(telegram_id, full_name, username=None, referrer_id=None):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        INSERT INTO users (
            telegram_id, full_name, username, rank, referrer_id, is_active, current_mode,
            cookie_valid_count, twofa_valid_count, valid_referral_count, vip_previous_rank, vip_expires_at
        )
        VALUES (?, ?, ?, 'Bronze', ?, 1, 'idle', 0, 0, 0, NULL, NULL)
        """,
        (telegram_id, full_name, username, referrer_id),
    )

    user_id = cursor.lastrowid

    cursor.execute(
        """
        INSERT INTO balances (user_id, main_balance, hold_balance, total_earned, total_withdrawn)
        VALUES (?, 0, 0, 0, 0)
        """,
        (user_id,),
    )

    conn.commit()
    conn.close()
    return user_id


def get_balance_by_user_id(user_id):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        "SELECT * FROM balances WHERE user_id = ?",
        (user_id,),
    )
    balance = cursor.fetchone()
    conn.close()
    return balance


def get_default_rate_by_rank(rank, work_type="cookie"):
    if work_type == "2fa":
        return TWOFA_RANK_RATES.get(rank, 1.85)
    return COOKIE_RANK_RATES.get(rank, 2.60)


def get_rate_by_rank(rank, work_type="cookie"):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT rate
        FROM rank_rates
        WHERE rank_name = ? AND work_type = ?
        """,
        (rank, work_type),
    )
    row = cursor.fetchone()

    conn.close()

    if row:
        return float(row["rate"])

    return get_default_rate_by_rank(rank, work_type)


def get_rank_rate(rank_name, work_type="cookie"):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT rate
        FROM rank_rates
        WHERE rank_name = ? AND work_type = ?
        """,
        (rank_name, work_type),
    )
    row = cursor.fetchone()

    conn.close()

    if row:
        return float(row["rate"])

    return None


def update_rank_rate(rank_name, new_rate, work_type="cookie"):
    valid_work_types = {"cookie", "2fa"}
    if rank_name not in set(RANKS):
        return {"error": "invalid_rank"}

    if work_type not in valid_work_types:
        return {"error": "invalid_work_type"}

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT rate
        FROM rank_rates
        WHERE rank_name = ? AND work_type = ?
        """,
        (rank_name, work_type),
    )
    existing = cursor.fetchone()

    old_rate = float(existing["rate"]) if existing else None

    cursor.execute(
        """
        INSERT INTO rank_rates (rank_name, work_type, rate)
        VALUES (?, ?, ?)
        ON CONFLICT(rank_name, work_type)
        DO UPDATE SET rate = excluded.rate
        """,
        (rank_name, work_type, new_rate),
    )

    conn.commit()
    conn.close()

    return {
        "rank_name": rank_name,
        "work_type": work_type,
        "old_rate": old_rate,
        "new_rate": float(new_rate),
    }


def update_user_mode(user_id, mode):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        UPDATE users
        SET current_mode = ?
        WHERE id = ?
        """,
        (mode, user_id),
    )

    conn.commit()
    conn.close()


def update_user_rank(user_id, new_rank, changed_by=None, reason="manual"):
    if new_rank not in set(RANKS):
        return {"error": "invalid_rank"}

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM users WHERE id = ?", (user_id,))
    user = cursor.fetchone()

    if not user:
        conn.close()
        return {"error": "user_not_found"}

    old_rank = user["rank"]

    cursor.execute(
        """
        UPDATE users
        SET rank = ?
        WHERE id = ?
        """,
        (new_rank, user_id),
    )

    cursor.execute(
        """
        INSERT INTO rank_logs (user_id, old_rank, new_rank, reason, changed_by)
        VALUES (?, ?, ?, ?, ?)
        """,
        (user_id, old_rank, new_rank, reason, changed_by),
    )

    conn.commit()
    conn.close()

    return {
        "user_id": user_id,
        "old_rank": old_rank,
        "new_rank": new_rank,
    }


def get_effective_valid_count_from_user_row(user_row):
    cookie_valid = user_row["cookie_valid_count"] or 0
    twofa_valid = user_row["twofa_valid_count"] or 0
    return (cookie_valid * 2) + twofa_valid


def get_effective_valid_count_by_user_id(user_id):
    user = get_user_by_id(user_id)
    if not user:
        return 0
    return get_effective_valid_count_from_user_row(user)


def get_next_auto_rank(current_rank):
    rank_order = ["Bronze", "Silver", "Gold", "Diamond"]
    if current_rank not in rank_order:
        return None

    current_index = rank_order.index(current_rank)
    if current_index + 1 >= len(rank_order):
        return None

    return rank_order[current_index + 1]


def get_rank_progress_details(user_id):
    user = get_user_by_id(user_id)
    if not user:
        return None

    current_rank = user["rank"]
    valid_referrals = user["valid_referral_count"] or 0
    effective_valid_count = get_effective_valid_count_from_user_row(user)

    if current_rank == "VIP":
        return {
            "current_rank": current_rank,
            "next_rank": None,
            "effective_valid_count": effective_valid_count,
            "valid_referral_count": valid_referrals,
            "remaining_valid_needed": 0,
            "remaining_referrals_needed": 0,
            "next_rank_benefits": [],
            "is_max_or_special_rank": True,
        }

    next_rank = get_next_auto_rank(current_rank)
    if not next_rank:
        return {
            "current_rank": current_rank,
            "next_rank": None,
            "effective_valid_count": effective_valid_count,
            "valid_referral_count": valid_referrals,
            "remaining_valid_needed": 0,
            "remaining_referrals_needed": 0,
            "next_rank_benefits": [],
            "is_max_or_special_rank": True,
        }

    rule = AUTO_RANK_RULES.get(next_rank, {})
    required_valid = rule.get("required_effective_valid", 0)
    required_referrals = rule.get("required_valid_referrals", 0)

    remaining_valid_needed = max(0, required_valid - effective_valid_count)
    remaining_referrals_needed = max(0, required_referrals - valid_referrals)

    return {
        "current_rank": current_rank,
        "next_rank": next_rank,
        "effective_valid_count": effective_valid_count,
        "valid_referral_count": valid_referrals,
        "required_effective_valid": required_valid,
        "required_valid_referrals": required_referrals,
        "remaining_valid_needed": remaining_valid_needed,
        "remaining_referrals_needed": remaining_referrals_needed,
        "next_rank_benefits": rule.get("benefits", []),
        "is_max_or_special_rank": False,
    }


def check_auto_rank_upgrade_eligibility(user_id):
    user = get_user_by_id(user_id)
    if not user:
        return {"error": "user_not_found"}

    current_rank = user["rank"]

    if current_rank == "VIP":
        return {
            "eligible": False,
            "reason": "vip_is_manual_only",
            "current_rank": current_rank,
        }

    next_rank = get_next_auto_rank(current_rank)
    if not next_rank:
        return {
            "eligible": False,
            "reason": "no_next_rank",
            "current_rank": current_rank,
        }

    rule = AUTO_RANK_RULES.get(next_rank)
    if not rule:
        return {
            "eligible": False,
            "reason": "missing_rule",
            "current_rank": current_rank,
        }

    effective_valid_count = get_effective_valid_count_from_user_row(user)
    valid_referrals = user["valid_referral_count"] or 0

    if (
        effective_valid_count >= rule["required_effective_valid"]
        and valid_referrals >= rule["required_valid_referrals"]
    ):
        return {
            "eligible": True,
            "current_rank": current_rank,
            "next_rank": next_rank,
            "effective_valid_count": effective_valid_count,
            "valid_referral_count": valid_referrals,
        }

    return {
        "eligible": False,
        "reason": "requirements_not_met",
        "current_rank": current_rank,
        "next_rank": next_rank,
        "effective_valid_count": effective_valid_count,
        "valid_referral_count": valid_referrals,
        "required_effective_valid": rule["required_effective_valid"],
        "required_valid_referrals": rule["required_valid_referrals"],
    }


def apply_auto_rank_upgrade(user_id):
    eligibility = check_auto_rank_upgrade_eligibility(user_id)

    if "error" in eligibility:
        return eligibility

    if not eligibility["eligible"]:
        return {
            "upgraded": False,
            **eligibility,
        }

    result = update_user_rank(
        user_id=user_id,
        new_rank=eligibility["next_rank"],
        changed_by=None,
        reason="auto_upgrade"
    )

    if "error" in result:
        return {"upgraded": False, **result}

    return {
        "upgraded": True,
        "user_id": user_id,
        "old_rank": result["old_rank"],
        "new_rank": result["new_rank"],
        "effective_valid_count": eligibility["effective_valid_count"],
        "valid_referral_count": eligibility["valid_referral_count"],
    }


def process_user_rank_updates_after_review(user_id):
    """
    Safe post-review rank processing helper.

    Steps:
    1. If VIP expired, revert to previous rank.
    2. If user is eligible for auto rank upgrade, upgrade.
    3. Return a structured result so handler side can send notification.
    """
    vip_result = check_and_process_vip_expiry(user_id)
    auto_result = apply_auto_rank_upgrade(user_id)

    return {
        "vip_result": vip_result,
        "auto_result": auto_result,
    }


def increment_valid_referral_count(user_id, amount=1):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        UPDATE users
        SET valid_referral_count = valid_referral_count + ?
        WHERE id = ?
        """,
        (amount, user_id),
    )

    conn.commit()
    conn.close()


def set_valid_referral_count(user_id, new_value):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        UPDATE users
        SET valid_referral_count = ?
        WHERE id = ?
        """,
        (new_value, user_id),
    )

    conn.commit()
    conn.close()


def apply_vip_membership(user_id, duration_key, changed_by=None):
    if duration_key not in VIP_ALLOWED_DURATIONS:
        return {"error": "invalid_duration"}

    user = get_user_by_id(user_id)
    if not user:
        return {"error": "user_not_found"}

    current_rank = user["rank"]
    now = datetime.now()
    expires_at = now + timedelta(days=VIP_ALLOWED_DURATIONS[duration_key])

    conn = get_connection()
    cursor = conn.cursor()

    vip_previous_rank = user["vip_previous_rank"] or current_rank
    if current_rank == "VIP" and user["vip_previous_rank"]:
        vip_previous_rank = user["vip_previous_rank"]

    cursor.execute(
        """
        UPDATE users
        SET rank = 'VIP',
            vip_previous_rank = ?,
            vip_expires_at = ?
        WHERE id = ?
        """,
        (vip_previous_rank, expires_at.strftime("%Y-%m-%d %H:%M:%S"), user_id),
    )

    cursor.execute(
        """
        INSERT INTO rank_logs (user_id, old_rank, new_rank, reason, changed_by)
        VALUES (?, ?, ?, ?, ?)
        """,
        (user_id, current_rank, "VIP", f"vip_{duration_key}", changed_by),
    )

    conn.commit()
    conn.close()

    return {
        "success": True,
        "user_id": user_id,
        "old_rank": current_rank,
        "new_rank": "VIP",
        "vip_previous_rank": vip_previous_rank,
        "vip_expires_at": expires_at.strftime("%Y-%m-%d %H:%M:%S"),
        "duration_key": duration_key,
    }


def check_and_process_vip_expiry(user_id):
    user = get_user_by_id(user_id)
    if not user:
        return {"error": "user_not_found"}

    if user["rank"] != "VIP":
        return {"expired": False, "reason": "not_vip"}

    vip_expires_at = user["vip_expires_at"]
    vip_previous_rank = user["vip_previous_rank"]

    if not vip_expires_at or not vip_previous_rank:
        return {"expired": False, "reason": "missing_vip_data"}

    try:
        expires_at_dt = datetime.strptime(vip_expires_at, "%Y-%m-%d %H:%M:%S")
    except Exception:
        return {"expired": False, "reason": "invalid_vip_datetime"}

    if datetime.now() < expires_at_dt:
        return {"expired": False, "reason": "still_active", "vip_expires_at": vip_expires_at}

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        UPDATE users
        SET rank = ?,
            vip_previous_rank = NULL,
            vip_expires_at = NULL
        WHERE id = ?
        """,
        (vip_previous_rank, user_id),
    )

    cursor.execute(
        """
        INSERT INTO rank_logs (user_id, old_rank, new_rank, reason, changed_by)
        VALUES (?, ?, ?, ?, ?)
        """,
        (user_id, "VIP", vip_previous_rank, "vip_expired", None),
    )

    conn.commit()
    conn.close()

    return {
        "expired": True,
        "user_id": user_id,
        "old_rank": "VIP",
        "new_rank": vip_previous_rank,
    }


# -------------------------------
# Referral foundation helpers
# -------------------------------

def create_referral_record(referrer_user_id, referred_user_id):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT id
        FROM referrals
        WHERE referred_user_id = ?
        """,
        (referred_user_id,),
    )
    existing = cursor.fetchone()

    if existing:
        conn.close()
        return {"error": "already_exists"}

    cursor.execute(
        """
        INSERT INTO referrals (
            referrer_user_id,
            referred_user_id,
            is_valid,
            reward_type,
            fixed_reward_paid,
            lifetime_enabled
        )
        VALUES (?, ?, 0, 'pending', 0, 0)
        """,
        (referrer_user_id, referred_user_id),
    )

    referral_id = cursor.lastrowid
    conn.commit()
    conn.close()

    return {
        "success": True,
        "referral_id": referral_id,
        "referrer_user_id": referrer_user_id,
        "referred_user_id": referred_user_id,
    }


def get_referral_record_by_referred_user_id(referred_user_id):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT *
        FROM referrals
        WHERE referred_user_id = ?
        """,
        (referred_user_id,),
    )
    row = cursor.fetchone()

    conn.close()
    return row


def get_referral_record_by_id(referral_id):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT *
        FROM referrals
        WHERE id = ?
        """,
        (referral_id,),
    )
    row = cursor.fetchone()

    conn.close()
    return row


def mark_referral_as_valid(referral_id):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT *
        FROM referrals
        WHERE id = ?
        """,
        (referral_id,),
    )
    referral = cursor.fetchone()

    if not referral:
        conn.close()
        return {"error": "referral_not_found"}

    if referral["is_valid"] == 1:
        conn.close()
        return {
            "already_valid": True,
            "referral_id": referral["id"],
            "referrer_user_id": referral["referrer_user_id"],
            "referred_user_id": referral["referred_user_id"],
        }

    cursor.execute(
        """
        UPDATE referrals
        SET is_valid = 1,
            validated_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """,
        (referral_id,),
    )

    cursor.execute(
        """
        UPDATE users
        SET valid_referral_count = valid_referral_count + 1
        WHERE id = ?
        """,
        (referral["referrer_user_id"],),
    )

    conn.commit()
    conn.close()

    return {
        "became_valid": True,
        "referral_id": referral["id"],
        "referrer_user_id": referral["referrer_user_id"],
        "referred_user_id": referral["referred_user_id"],
    }


def check_and_mark_referral_valid_for_user(referred_user_id):
    referral = get_referral_record_by_referred_user_id(referred_user_id)

    if not referral:
        return {"became_valid": False, "reason": "no_referral_record"}

    if referral["is_valid"] == 1:
        return {"became_valid": False, "reason": "already_valid"}

    user = get_user_by_id(referred_user_id)
    if not user:
        return {"became_valid": False, "reason": "user_not_found"}

    effective_valid_count = get_effective_valid_count_from_user_row(user)

    if effective_valid_count < REFERRAL_VALIDATION_EFFECTIVE_COUNT:
        return {
            "became_valid": False,
            "reason": "threshold_not_met",
            "effective_valid_count": effective_valid_count,
            "required_effective_valid_count": REFERRAL_VALIDATION_EFFECTIVE_COUNT,
        }

    return mark_referral_as_valid(referral["id"])


def set_referral_reward_type(referral_id, reward_type):
    if reward_type not in {"fixed", "lifetime"}:
        return {"error": "invalid_reward_type"}

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT *
        FROM referrals
        WHERE id = ?
        """,
        (referral_id,),
    )
    referral = cursor.fetchone()

    if not referral:
        conn.close()
        return {"error": "referral_not_found"}

    if referral["reward_type"] in {"fixed", "lifetime"}:
        conn.close()
        return {
            "error": "reward_already_selected",
            "current_reward_type": referral["reward_type"],
        }

    if reward_type == "fixed":
        cursor.execute(
            """
            UPDATE referrals
            SET reward_type = 'fixed',
                fixed_reward_paid = 1,
                lifetime_enabled = 0
            WHERE id = ?
            """,
            (referral_id,),
        )
    else:
        cursor.execute(
            """
            UPDATE referrals
            SET reward_type = 'lifetime',
                fixed_reward_paid = 0,
                lifetime_enabled = 1
            WHERE id = ?
            """,
            (referral_id,),
        )

    conn.commit()
    conn.close()

    return {
        "success": True,
        "referral_id": referral_id,
        "reward_type": reward_type,
        "fixed_reward_paid": 1 if reward_type == "fixed" else 0,
        "lifetime_enabled": 1 if reward_type == "lifetime" else 0,
    }


def get_pending_reward_choice_referrals(referrer_user_id):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT *
        FROM referrals
        WHERE referrer_user_id = ?
          AND is_valid = 1
          AND reward_type = 'pending'
        ORDER BY id ASC
        """,
        (referrer_user_id,),
    )
    rows = cursor.fetchall()

    conn.close()
    return rows


def get_lifetime_referrals_by_referrer(referrer_user_id):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT *
        FROM referrals
        WHERE referrer_user_id = ?
          AND is_valid = 1
          AND reward_type = 'lifetime'
          AND lifetime_enabled = 1
        ORDER BY id ASC
        """,
        (referrer_user_id,),
    )
    rows = cursor.fetchall()

    conn.close()
    return rows


def get_referral_commission_rate(rank, work_type):
    if work_type == "2fa":
        return TWOFA_REFERRAL_RATES.get(rank, 0.05)
    return COOKIE_REFERRAL_RATES.get(rank, 0.05)


def add_fixed_referral_reward(referrer_user_id, amount=None):
    reward_amount = REFERRAL_FIXED_REWARD if amount is None else float(amount)

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        UPDATE balances
        SET main_balance = main_balance + ?,
            total_earned = total_earned + ?
        WHERE user_id = ?
        """,
        (reward_amount, reward_amount, referrer_user_id),
    )

    conn.commit()
    conn.close()

    return {
        "success": True,
        "referrer_user_id": referrer_user_id,
        "amount": reward_amount,
    }


def is_pending_username_exists(account_username, submit_type=None):
    normalized_username = normalize_account_username(account_username)

    conn = get_connection()
    cursor = conn.cursor()

    if submit_type:
        cursor.execute(
            """
            SELECT id
            FROM submission_accounts
            WHERE account_username = ? AND status = 'pending' AND submit_type = ?
            LIMIT 1
            """,
            (normalized_username, submit_type),
        )
    else:
        cursor.execute(
            """
            SELECT id
            FROM submission_accounts
            WHERE account_username = ? AND status = 'pending'
            LIMIT 1
            """,
            (normalized_username,),
        )

    row = cursor.fetchone()
    conn.close()
    return row is not None


def create_submission_with_accounts(user_id, accounts, locked_rate, submit_type="cookie"):
    conn = get_connection()
    cursor = conn.cursor()

    quantity = len(accounts)
    total_hold_amount = quantity * locked_rate

    cursor.execute(
        """
        INSERT INTO submissions (
            user_id, submit_type, quantity, locked_rate, total_hold_amount, status
        )
        VALUES (?, ?, ?, ?, ?, 'pending')
        """,
        (user_id, submit_type, quantity, locked_rate, total_hold_amount),
    )

    submission_id = cursor.lastrowid

    for account in accounts:
        normalized_username = normalize_account_username(account["username"])

        cursor.execute(
            """
            INSERT INTO submission_accounts (
                submission_id, user_id, submit_type, account_username, account_password,
                account_extra, account_2fa_key, status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 'pending')
            """,
            (
                submission_id,
                user_id,
                submit_type,
                normalized_username,
                account["password"],
                account.get("extra"),
                account.get("twofa_key"),
            ),
        )

    cursor.execute(
        """
        UPDATE balances
        SET hold_balance = hold_balance + ?
        WHERE user_id = ?
        """,
        (total_hold_amount, user_id),
    )

    conn.commit()
    conn.close()

    return submission_id, quantity, total_hold_amount


def create_single_account_submission(
    user_id,
    account_username,
    account_password,
    locked_rate,
    submit_type="cookie",
    account_extra=None,
    account_2fa_key=None,
):
    conn = get_connection()
    cursor = conn.cursor()

    total_hold_amount = locked_rate

    cursor.execute(
        """
        INSERT INTO submissions (
            user_id, submit_type, quantity, locked_rate, total_hold_amount, status
        )
        VALUES (?, ?, 1, ?, ?, 'pending')
        """,
        (user_id, submit_type, locked_rate, total_hold_amount),
    )

    submission_id = cursor.lastrowid

    normalized_username = normalize_account_username(account_username)

    cursor.execute(
        """
        INSERT INTO submission_accounts (
            submission_id, user_id, submit_type, account_username, account_password,
            account_extra, account_2fa_key, status
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, 'pending')
        """,
        (
            submission_id,
            user_id,
            submit_type,
            normalized_username,
            account_password,
            account_extra,
            account_2fa_key,
        ),
    )

    cursor.execute(
        """
        UPDATE balances
        SET hold_balance = hold_balance + ?
        WHERE user_id = ?
        """,
        (total_hold_amount, user_id),
    )

    conn.commit()
    conn.close()

    return submission_id, total_hold_amount


def generate_batch_code(batch_type="cookie"):
    now = datetime.now()
    date_part = now.strftime("%Y%m%d")
    time_part = now.strftime("%H%M%S")
    type_part = "COOKIE" if batch_type == "cookie" else "2FA"
    return f"{type_part}-BATCH-{date_part}-{time_part}"


def create_pending_review_batch(batch_type="cookie"):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT COUNT(*) AS total_pending
        FROM submission_accounts
        WHERE status = 'pending'
          AND review_batch_id IS NULL
          AND submit_type = ?
        """,
        (batch_type,),
    )
    total_pending = cursor.fetchone()["total_pending"] or 0

    if total_pending == 0:
        conn.close()
        return None

    batch_code = generate_batch_code(batch_type)

    cursor.execute(
        """
        INSERT INTO review_batches (batch_code, batch_type, total_accounts, status)
        VALUES (?, ?, ?, 'open')
        """,
        (batch_code, batch_type, total_pending),
    )

    batch_id = cursor.lastrowid

    cursor.execute(
        """
        UPDATE submission_accounts
        SET review_batch_id = ?, exported_at = CURRENT_TIMESTAMP
        WHERE status = 'pending'
          AND review_batch_id IS NULL
          AND submit_type = ?
        """,
        (batch_id, batch_type),
    )

    conn.commit()
    conn.close()

    return {
        "batch_id": batch_id,
        "batch_code": batch_code,
        "batch_type": batch_type,
        "total_accounts": total_pending,
    }


def get_batch_by_code(batch_code):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT *
        FROM review_batches
        WHERE batch_code = ?
        """,
        (batch_code,),
    )
    batch = cursor.fetchone()

    conn.close()
    return batch


def get_latest_open_batch(batch_type=None):
    conn = get_connection()
    cursor = conn.cursor()

    if batch_type:
        cursor.execute(
            """
            SELECT *
            FROM review_batches
            WHERE status = 'open' AND batch_type = ?
            ORDER BY id DESC
            LIMIT 1
            """,
            (batch_type,),
        )
    else:
        cursor.execute(
            """
            SELECT *
            FROM review_batches
            WHERE status = 'open'
            ORDER BY id DESC
            LIMIT 1
            """
        )

    batch = cursor.fetchone()

    conn.close()
    return batch


def get_recent_batches(limit=10, batch_type=None):
    conn = get_connection()
    cursor = conn.cursor()

    if batch_type:
        cursor.execute(
            """
            SELECT *
            FROM review_batches
            WHERE batch_type = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (batch_type, limit),
        )
    else:
        cursor.execute(
            """
            SELECT *
            FROM review_batches
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        )

    rows = cursor.fetchall()

    conn.close()
    return rows


def get_open_batches(limit=10, batch_type=None):
    conn = get_connection()
    cursor = conn.cursor()

    if batch_type:
        cursor.execute(
            """
            SELECT *
            FROM review_batches
            WHERE status = 'open' AND batch_type = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (batch_type, limit),
        )
    else:
        cursor.execute(
            """
            SELECT *
            FROM review_batches
            WHERE status = 'open'
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        )

    rows = cursor.fetchall()

    conn.close()
    return rows


def get_batch_accounts(batch_id):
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
               sa.created_at,
               u.full_name,
               u.username AS telegram_username
        FROM submission_accounts sa
        JOIN users u ON sa.user_id = u.id
        WHERE sa.review_batch_id = ?
          AND sa.status = 'pending'
        ORDER BY sa.id ASC
        """,
        (batch_id,),
    )
    rows = cursor.fetchall()

    conn.close()
    return rows


def set_admin_review_session(admin_telegram_id, batch_code, status):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        INSERT INTO admin_review_sessions (admin_telegram_id, selected_batch_code, status, updated_at)
        VALUES (?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(admin_telegram_id)
        DO UPDATE SET
            selected_batch_code = excluded.selected_batch_code,
            status = excluded.status,
            updated_at = CURRENT_TIMESTAMP
        """,
        (admin_telegram_id, batch_code, status),
    )

    conn.commit()
    conn.close()


def get_admin_review_session(admin_telegram_id):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT *
        FROM admin_review_sessions
        WHERE admin_telegram_id = ?
        """,
        (admin_telegram_id,),
    )
    row = cursor.fetchone()

    conn.close()
    return row


def clear_admin_review_session(admin_telegram_id):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        DELETE FROM admin_review_sessions
        WHERE admin_telegram_id = ?
        """,
        (admin_telegram_id,),
    )

    conn.commit()
    conn.close()


def review_batch_by_valid_usernames(batch_code, valid_usernames):
    normalized_valid_usernames = {
        normalize_account_username(username)
        for username in valid_usernames
        if username.strip()
    }

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT *
        FROM review_batches
        WHERE batch_code = ?
        """,
        (batch_code,),
    )
    batch = cursor.fetchone()

    if not batch:
        conn.close()
        return {"error": "batch_not_found"}

    if batch["status"] != "open":
        conn.close()
        return {"error": "batch_already_reviewed"}

    batch_id = batch["id"]
    batch_type = batch["batch_type"]

    cursor.execute(
        """
        SELECT sa.id,
               sa.user_id,
               sa.submission_id,
               sa.account_username,
               sa.submit_type,
               s.locked_rate
        FROM submission_accounts sa
        JOIN submissions s ON sa.submission_id = s.id
        WHERE sa.review_batch_id = ?
          AND sa.status = 'pending'
        """,
        (batch_id,),
    )
    batch_accounts = cursor.fetchall()

    if not batch_accounts:
        conn.close()
        return {"error": "no_pending_accounts_in_batch"}

    per_user = {}
    touched_submission_ids = set()

    for row in batch_accounts:
        account_id = row["id"]
        user_id = row["user_id"]
        submission_id = row["submission_id"]
        username = row["account_username"]
        locked_rate = row["locked_rate"]

        touched_submission_ids.add(submission_id)

        if user_id not in per_user:
            per_user[user_id] = {
                "valid_count": 0,
                "rejected_count": 0,
                "approved_amount": 0.0,
                "hold_deduct": 0.0,
                "valid_usernames": [],
                "rejected_usernames": [],
            }

        per_user[user_id]["hold_deduct"] += locked_rate

        if username in normalized_valid_usernames:
            new_status = "valid"
            per_user[user_id]["valid_count"] += 1
            per_user[user_id]["approved_amount"] += locked_rate
            per_user[user_id]["valid_usernames"].append(username)
        else:
            new_status = "rejected"
            per_user[user_id]["rejected_count"] += 1
            per_user[user_id]["rejected_usernames"].append(username)

        cursor.execute(
            """
            UPDATE submission_accounts
            SET status = ?, reviewed_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (new_status, account_id),
        )

    for user_id, summary in per_user.items():
        cursor.execute(
            """
            UPDATE balances
            SET hold_balance = hold_balance - ?,
                main_balance = main_balance + ?,
                total_earned = total_earned + ?
            WHERE user_id = ?
            """,
            (
                summary["hold_deduct"],
                summary["approved_amount"],
                summary["approved_amount"],
                user_id,
            ),
        )

        if batch_type == "cookie":
            cursor.execute(
                """
                UPDATE users
                SET cookie_valid_count = cookie_valid_count + ?
                WHERE id = ?
                """,
                (summary["valid_count"], user_id),
            )
        elif batch_type == "2fa":
            cursor.execute(
                """
                UPDATE users
                SET twofa_valid_count = twofa_valid_count + ?
                WHERE id = ?
                """,
                (summary["valid_count"], user_id),
            )

    for submission_id in touched_submission_ids:
        cursor.execute(
            """
            SELECT
                COUNT(*) AS total_count,
                SUM(CASE WHEN status = 'valid' THEN 1 ELSE 0 END) AS valid_count,
                SUM(CASE WHEN status = 'rejected' THEN 1 ELSE 0 END) AS rejected_count
            FROM submission_accounts
            WHERE submission_id = ?
            """,
            (submission_id,),
        )
        stats = cursor.fetchone()

        valid_count = stats["valid_count"] or 0
        rejected_count = stats["rejected_count"] or 0

        cursor.execute(
            """
            SELECT quantity, locked_rate
            FROM submissions
            WHERE id = ?
            """,
            (submission_id,),
        )
        submission_row = cursor.fetchone()

        original_quantity = submission_row["quantity"]
        locked_rate = submission_row["locked_rate"]
        approved_amount = valid_count * locked_rate

        if valid_count + rejected_count >= original_quantity:
            cursor.execute(
                """
                UPDATE submissions
                SET valid_count = ?,
                    rejected_count = ?,
                    approved_amount = ?,
                    status = 'reviewed',
                    reviewed_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (valid_count, rejected_count, approved_amount, submission_id),
            )
        else:
            cursor.execute(
                """
                UPDATE submissions
                SET valid_count = ?,
                    rejected_count = ?,
                    approved_amount = ?,
                    status = 'pending'
                WHERE id = ?
                """,
                (valid_count, rejected_count, approved_amount, submission_id),
            )

    cursor.execute(
        """
        UPDATE review_batches
        SET status = 'reviewed',
            reviewed_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """,
        (batch_id,),
    )

    conn.commit()
    conn.close()

    total_valid = sum(item["valid_count"] for item in per_user.values())
    total_rejected = sum(item["rejected_count"] for item in per_user.values())

    return {
        "batch_code": batch_code,
        "batch_type": batch_type,
        "total_accounts": len(batch_accounts),
        "total_valid": total_valid,
        "total_rejected": total_rejected,
        "per_user": per_user,
    }


def get_today_report_by_user_id(user_id):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT
            SUM(CASE WHEN submit_type = 'cookie' THEN 1 ELSE 0 END) AS cookie_submitted_today,
            SUM(CASE WHEN submit_type = '2fa' THEN 1 ELSE 0 END) AS twofa_submitted_today
        FROM submission_accounts
        WHERE user_id = ?
          AND DATE(created_at) = DATE('now', 'localtime')
        """,
        (user_id,),
    )
    submitted_row = cursor.fetchone()

    cursor.execute(
        """
        SELECT
            SUM(CASE WHEN submit_type = 'cookie' AND status = 'valid' THEN 1 ELSE 0 END) AS cookie_valid_today,
            SUM(CASE WHEN submit_type = 'cookie' AND status = 'rejected' THEN 1 ELSE 0 END) AS cookie_rejected_today,
            SUM(CASE WHEN submit_type = '2fa' AND status = 'valid' THEN 1 ELSE 0 END) AS twofa_valid_today,
            SUM(CASE WHEN submit_type = '2fa' AND status = 'rejected' THEN 1 ELSE 0 END) AS twofa_rejected_today
        FROM submission_accounts
        WHERE user_id = ?
          AND reviewed_at IS NOT NULL
          AND DATE(reviewed_at) = DATE('now', 'localtime')
        """,
        (user_id,),
    )
    review_row = cursor.fetchone()

    cursor.execute(
        """
        SELECT
            COALESCE(SUM(CASE WHEN submit_type = 'cookie' THEN approved_amount ELSE 0 END), 0) AS cookie_earned_today,
            COALESCE(SUM(CASE WHEN submit_type = '2fa' THEN approved_amount ELSE 0 END), 0) AS twofa_earned_today
        FROM submissions
        WHERE user_id = ?
          AND reviewed_at IS NOT NULL
          AND DATE(reviewed_at) = DATE('now', 'localtime')
        """,
        (user_id,),
    )
    earned_row = cursor.fetchone()

    cookie_submitted_today = submitted_row["cookie_submitted_today"] or 0
    twofa_submitted_today = submitted_row["twofa_submitted_today"] or 0

    cookie_valid_today = review_row["cookie_valid_today"] or 0
    cookie_rejected_today = review_row["cookie_rejected_today"] or 0
    twofa_valid_today = review_row["twofa_valid_today"] or 0
    twofa_rejected_today = review_row["twofa_rejected_today"] or 0

    cookie_earned_today = earned_row["cookie_earned_today"] or 0.0
    twofa_earned_today = earned_row["twofa_earned_today"] or 0.0

    conn.close()

    return {
        "submitted_today": cookie_submitted_today + twofa_submitted_today,
        "valid_today": cookie_valid_today + twofa_valid_today,
        "rejected_today": cookie_rejected_today + twofa_rejected_today,
        "earned_today": cookie_earned_today + twofa_earned_today,

        "cookie_submitted_today": cookie_submitted_today,
        "twofa_submitted_today": twofa_submitted_today,

        "cookie_valid_today": cookie_valid_today,
        "cookie_rejected_today": cookie_rejected_today,
        "twofa_valid_today": twofa_valid_today,
        "twofa_rejected_today": twofa_rejected_today,

        "cookie_earned_today": cookie_earned_today,
        "twofa_earned_today": twofa_earned_today,
    }


def get_batch_report(batch_code):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT *
        FROM review_batches
        WHERE batch_code = ?
        """,
        (batch_code,),
    )
    batch = cursor.fetchone()

    if not batch:
        conn.close()
        return None

    batch_id = batch["id"]

    cursor.execute(
        """
        SELECT
            COUNT(*) AS total_reviewed,
            SUM(CASE WHEN status = 'valid' THEN 1 ELSE 0 END) AS valid_count,
            SUM(CASE WHEN status = 'rejected' THEN 1 ELSE 0 END) AS rejected_count,
            COUNT(DISTINCT user_id) AS users_affected
        FROM submission_accounts
        WHERE review_batch_id = ?
        """,
        (batch_id,),
    )
    stats = cursor.fetchone()

    cursor.execute(
        """
        SELECT
            sa.user_id,
            COUNT(*) AS valid_count,
            SUM(s.locked_rate) AS approved_amount
        FROM submission_accounts sa
        JOIN submissions s ON sa.submission_id = s.id
        WHERE sa.review_batch_id = ?
          AND sa.status = 'valid'
        GROUP BY sa.user_id
        ORDER BY approved_amount DESC
        LIMIT 5
        """,
        (batch_id,),
    )
    top_rows = cursor.fetchall()

    cursor.execute(
        """
        SELECT
            COALESCE(SUM(s.locked_rate), 0) AS total_hold_cleared
        FROM submission_accounts sa
        JOIN submissions s ON sa.submission_id = s.id
        WHERE sa.review_batch_id = ?
        """,
        (batch_id,),
    )
    total_hold_cleared = cursor.fetchone()["total_hold_cleared"] or 0.0

    cursor.execute(
        """
        SELECT
            COALESCE(SUM(s.locked_rate), 0) AS total_added
        FROM submission_accounts sa
        JOIN submissions s ON sa.submission_id = s.id
        WHERE sa.review_batch_id = ?
          AND sa.status = 'valid'
        """,
        (batch_id,),
    )
    total_added = cursor.fetchone()["total_added"] or 0.0

    top_users = []
    for row in top_rows:
        cursor.execute("SELECT full_name FROM users WHERE id = ?", (row["user_id"],))
        user_row = cursor.fetchone()
        full_name = user_row["full_name"] if user_row else f"User #{row['user_id']}"
        top_users.append(
            {
                "user_id": row["user_id"],
                "full_name": full_name,
                "approved_amount": row["approved_amount"] or 0.0,
                "valid_count": row["valid_count"] or 0,
            }
        )

    conn.close()

    return {
        "batch_code": batch["batch_code"],
        "batch_type": batch["batch_type"],
        "status": batch["status"],
        "created_at": batch["created_at"],
        "reviewed_at": batch["reviewed_at"],
        "total_reviewed": stats["total_reviewed"] or 0,
        "valid_count": stats["valid_count"] or 0,
        "rejected_count": stats["rejected_count"] or 0,
        "users_affected": stats["users_affected"] or 0,
        "total_added": total_added,
        "total_hold_cleared": total_hold_cleared,
        "top_users": top_users,
    }


def get_system_report():
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) AS total_users FROM users")
    total_users = cursor.fetchone()["total_users"] or 0

    cursor.execute("SELECT COUNT(*) AS active_users FROM users WHERE is_active = 1")
    active_users = cursor.fetchone()["active_users"] or 0

    cursor.execute(
        """
        SELECT
            SUM(CASE WHEN submit_type = 'cookie' AND status = 'pending' THEN 1 ELSE 0 END) AS pending_cookie_accounts,
            SUM(CASE WHEN submit_type = '2fa' AND status = 'pending' THEN 1 ELSE 0 END) AS pending_twofa_accounts
        FROM submission_accounts
        """
    )
    pending_row = cursor.fetchone()

    cursor.execute(
        """
        SELECT
            SUM(CASE WHEN batch_type = 'cookie' AND status = 'open' THEN 1 ELSE 0 END) AS open_cookie_batches,
            SUM(CASE WHEN batch_type = '2fa' AND status = 'open' THEN 1 ELSE 0 END) AS open_twofa_batches,
            SUM(CASE WHEN batch_type = 'cookie' AND status = 'reviewed' THEN 1 ELSE 0 END) AS reviewed_cookie_batches,
            SUM(CASE WHEN batch_type = '2fa' AND status = 'reviewed' THEN 1 ELSE 0 END) AS reviewed_twofa_batches
        FROM review_batches
        """
    )
    batch_row = cursor.fetchone()

    cursor.execute(
        """
        SELECT
            COALESCE(SUM(main_balance), 0) AS total_main_balance,
            COALESCE(SUM(hold_balance), 0) AS total_hold_balance,
            COALESCE(SUM(total_earned), 0) AS total_earned
        FROM balances
        """
    )
    balance_stats = cursor.fetchone()

    cursor.execute(
        """
        SELECT
            SUM(CASE WHEN submit_type = 'cookie' THEN 1 ELSE 0 END) AS today_cookie_submitted,
            SUM(CASE WHEN submit_type = '2fa' THEN 1 ELSE 0 END) AS today_twofa_submitted
        FROM submission_accounts
        WHERE DATE(created_at) = DATE('now', 'localtime')
        """
    )
    submitted_row = cursor.fetchone()

    cursor.execute(
        """
        SELECT
            SUM(CASE WHEN submit_type = 'cookie' AND status = 'valid' THEN 1 ELSE 0 END) AS today_cookie_valid,
            SUM(CASE WHEN submit_type = 'cookie' AND status = 'rejected' THEN 1 ELSE 0 END) AS today_cookie_rejected,
            SUM(CASE WHEN submit_type = '2fa' AND status = 'valid' THEN 1 ELSE 0 END) AS today_twofa_valid,
            SUM(CASE WHEN submit_type = '2fa' AND status = 'rejected' THEN 1 ELSE 0 END) AS today_twofa_rejected
        FROM submission_accounts
        WHERE reviewed_at IS NOT NULL
          AND DATE(reviewed_at) = DATE('now', 'localtime')
        """
    )
    review_row = cursor.fetchone()

    cursor.execute(
        """
        SELECT
            COALESCE(SUM(CASE WHEN submit_type = 'cookie' THEN approved_amount ELSE 0 END), 0) AS today_cookie_payout,
            COALESCE(SUM(CASE WHEN submit_type = '2fa' THEN approved_amount ELSE 0 END), 0) AS today_twofa_payout
        FROM submissions
        WHERE reviewed_at IS NOT NULL
          AND DATE(reviewed_at) = DATE('now', 'localtime')
        """
    )
    payout_row = cursor.fetchone()

    pending_cookie_accounts = pending_row["pending_cookie_accounts"] or 0
    pending_twofa_accounts = pending_row["pending_twofa_accounts"] or 0

    open_cookie_batches = batch_row["open_cookie_batches"] or 0
    open_twofa_batches = batch_row["open_twofa_batches"] or 0
    reviewed_cookie_batches = batch_row["reviewed_cookie_batches"] or 0
    reviewed_twofa_batches = batch_row["reviewed_twofa_batches"] or 0

    today_cookie_submitted = submitted_row["today_cookie_submitted"] or 0
    today_twofa_submitted = submitted_row["today_twofa_submitted"] or 0

    today_cookie_valid = review_row["today_cookie_valid"] or 0
    today_cookie_rejected = review_row["today_cookie_rejected"] or 0
    today_twofa_valid = review_row["today_twofa_valid"] or 0
    today_twofa_rejected = review_row["today_twofa_rejected"] or 0

    today_cookie_payout = payout_row["today_cookie_payout"] or 0.0
    today_twofa_payout = payout_row["today_twofa_payout"] or 0.0

    conn.close()

    return {
        "total_users": total_users,
        "active_users": active_users,

        "pending_accounts": pending_cookie_accounts + pending_twofa_accounts,
        "pending_cookie_accounts": pending_cookie_accounts,
        "pending_twofa_accounts": pending_twofa_accounts,

        "open_batches": open_cookie_batches + open_twofa_batches,
        "reviewed_batches": reviewed_cookie_batches + reviewed_twofa_batches,
        "open_cookie_batches": open_cookie_batches,
        "open_twofa_batches": open_twofa_batches,
        "reviewed_cookie_batches": reviewed_cookie_batches,
        "reviewed_twofa_batches": reviewed_twofa_batches,

        "total_main_balance": balance_stats["total_main_balance"] or 0.0,
        "total_hold_balance": balance_stats["total_hold_balance"] or 0.0,
        "total_earned": balance_stats["total_earned"] or 0.0,

        "today_submitted": today_cookie_submitted + today_twofa_submitted,
        "today_valid": today_cookie_valid + today_twofa_valid,
        "today_rejected": today_cookie_rejected + today_twofa_rejected,
        "today_payout": today_cookie_payout + today_twofa_payout,

        "today_cookie_submitted": today_cookie_submitted,
        "today_twofa_submitted": today_twofa_submitted,
        "today_cookie_valid": today_cookie_valid,
        "today_cookie_rejected": today_cookie_rejected,
        "today_twofa_valid": today_twofa_valid,
        "today_twofa_rejected": today_twofa_rejected,
        "today_cookie_payout": today_cookie_payout,
        "today_twofa_payout": today_twofa_payout,
    }


def set_admin_action_session(
    admin_telegram_id,
    action_type,
    target_user_id=None,
    target_username=None,
    selected_rank=None,
    temp_value=None,
):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        INSERT INTO admin_action_sessions (
            admin_telegram_id, action_type, target_user_id, target_username, selected_rank, temp_value, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(admin_telegram_id)
        DO UPDATE SET
            action_type = excluded.action_type,
            target_user_id = excluded.target_user_id,
            target_username = excluded.target_username,
            selected_rank = excluded.selected_rank,
            temp_value = excluded.temp_value,
            updated_at = CURRENT_TIMESTAMP
        """,
        (
            admin_telegram_id,
            action_type,
            target_user_id,
            target_username,
            selected_rank,
            temp_value,
        ),
    )

    conn.commit()
    conn.close()


def get_admin_action_session(admin_telegram_id):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT *
        FROM admin_action_sessions
        WHERE admin_telegram_id = ?
        """,
        (admin_telegram_id,),
    )
    row = cursor.fetchone()

    conn.close()
    return row


def clear_admin_action_session(admin_telegram_id):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        DELETE FROM admin_action_sessions
        WHERE admin_telegram_id = ?
        """,
        (admin_telegram_id,),
    )

    conn.commit()
    conn.close()
def get_lifetime_referrals_for_user(referred_user_id):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT *
        FROM referrals
        WHERE referred_user_id = ?
          AND is_valid = 1
          AND reward_type = 'lifetime'
          AND lifetime_enabled = 1
        """,
        (referred_user_id,),
    )

    rows = cursor.fetchall()
    conn.close()
    return rows


def get_referral_commission_rate(user_id, work_type):
    user = get_user_by_id(user_id)
    if not user:
        return 0.0

    rank = user["rank"]

    if work_type == "2fa":
        return TWOFA_REFERRAL_RATES.get(rank, 0.05)

    return COOKIE_REFERRAL_RATES.get(rank, 0.05)


def add_main_balance(user_id, amount):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        UPDATE balances
        SET main_balance = main_balance + ?,
            total_earned = total_earned + ?
        WHERE user_id = ?
        """,
        (amount, amount, user_id),
    )

    conn.commit()
    conn.close()

    return {
        "success": True,
        "user_id": user_id,
        "amount": amount,
    }
    
def get_referral_rate(rank_name, work_type="cookie"):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT rate
        FROM referral_rates
        WHERE rank_name = ? AND work_type = ?
        """,
        (rank_name, work_type),
    )
    row = cursor.fetchone()

    conn.close()

    if row:
        return float(row["rate"])

    if work_type == "2fa":
        return TWOFA_REFERRAL_RATES.get(rank_name, 0.05)

    return COOKIE_REFERRAL_RATES.get(rank_name, 0.05)


def update_referral_rate(rank_name, new_rate, work_type="cookie"):
    valid_work_types = {"cookie", "2fa"}

    if rank_name not in set(RANKS):
        return {"error": "invalid_rank"}

    if work_type not in valid_work_types:
        return {"error": "invalid_work_type"}

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT rate
        FROM referral_rates
        WHERE rank_name = ? AND work_type = ?
        """,
        (rank_name, work_type),
    )
    existing = cursor.fetchone()

    old_rate = float(existing["rate"]) if existing else None

    cursor.execute(
        """
        INSERT INTO referral_rates (rank_name, work_type, rate)
        VALUES (?, ?, ?)
        ON CONFLICT(rank_name, work_type)
        DO UPDATE SET rate = excluded.rate
        """,
        (rank_name, work_type, new_rate),
    )

    conn.commit()
    conn.close()

    return {
        "rank_name": rank_name,
        "work_type": work_type,
        "old_rate": old_rate,
        "new_rate": float(new_rate),
    }