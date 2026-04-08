import sqlite3
from datetime import datetime
from config import DB_PATH, RANK_RATES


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
            telegram_id, full_name, username, rank, referrer_id, is_active, current_mode
        )
        VALUES (?, ?, ?, 'Bronze', ?, 1, 'idle')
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


def get_rate_by_rank(rank):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT rate
        FROM rank_rates
        WHERE rank_name = ?
        """,
        (rank,),
    )
    row = cursor.fetchone()

    conn.close()

    if row:
        return float(row["rate"])

    return RANK_RATES.get(rank, 2.00)


def get_rank_rate(rank_name):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT rate
        FROM rank_rates
        WHERE rank_name = ?
        """,
        (rank_name,),
    )
    row = cursor.fetchone()

    conn.close()

    if row:
        return float(row["rate"])
    return None


def update_rank_rate(rank_name, new_rate):
    valid_ranks = {"Bronze", "Silver", "Gold", "VIP"}
    if rank_name not in valid_ranks:
        return {"error": "invalid_rank"}

    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT rate
        FROM rank_rates
        WHERE rank_name = ?
        """,
        (rank_name,),
    )
    existing = cursor.fetchone()

    old_rate = float(existing["rate"]) if existing else None

    cursor.execute(
        """
        INSERT INTO rank_rates (rank_name, rate)
        VALUES (?, ?)
        ON CONFLICT(rank_name)
        DO UPDATE SET rate = excluded.rate
        """,
        (rank_name, new_rate),
    )

    conn.commit()
    conn.close()

    return {
        "rank_name": rank_name,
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
    valid_ranks = {"Bronze", "Silver", "Gold", "VIP"}
    if new_rank not in valid_ranks:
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


def is_pending_username_exists(account_username):
    normalized_username = normalize_account_username(account_username)

    conn = get_connection()
    cursor = conn.cursor()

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


def create_submission_with_accounts(user_id, accounts, locked_rate):
    conn = get_connection()
    cursor = conn.cursor()

    quantity = len(accounts)
    total_hold_amount = quantity * locked_rate

    cursor.execute(
        """
        INSERT INTO submissions (
            user_id, quantity, locked_rate, total_hold_amount, status
        )
        VALUES (?, ?, ?, ?, 'pending')
        """,
        (user_id, quantity, locked_rate, total_hold_amount),
    )

    submission_id = cursor.lastrowid

    for account in accounts:
        normalized_username = normalize_account_username(account["username"])

        cursor.execute(
            """
            INSERT INTO submission_accounts (
                submission_id, user_id, account_username, account_password, status
            )
            VALUES (?, ?, ?, ?, 'pending')
            """,
            (
                submission_id,
                user_id,
                normalized_username,
                account["password"],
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


def create_single_account_submission(user_id, account_username, account_password, locked_rate):
    conn = get_connection()
    cursor = conn.cursor()

    total_hold_amount = locked_rate

    cursor.execute(
        """
        INSERT INTO submissions (
            user_id, quantity, locked_rate, total_hold_amount, status
        )
        VALUES (?, 1, ?, ?, 'pending')
        """,
        (user_id, locked_rate, total_hold_amount),
    )

    submission_id = cursor.lastrowid

    normalized_username = normalize_account_username(account_username)

    cursor.execute(
        """
        INSERT INTO submission_accounts (
            submission_id, user_id, account_username, account_password, status
        )
        VALUES (?, ?, ?, ?, 'pending')
        """,
        (
            submission_id,
            user_id,
            normalized_username,
            account_password,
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


def generate_batch_code():
    now = datetime.now()
    date_part = now.strftime("%Y%m%d")
    time_part = now.strftime("%H%M%S")
    return f"BATCH-{date_part}-{time_part}"


def create_pending_review_batch():
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        SELECT COUNT(*) AS total_pending
        FROM submission_accounts
        WHERE status = 'pending' AND review_batch_id IS NULL
        """
    )
    total_pending = cursor.fetchone()["total_pending"] or 0

    if total_pending == 0:
        conn.close()
        return None

    batch_code = generate_batch_code()

    cursor.execute(
        """
        INSERT INTO review_batches (batch_code, total_accounts, status)
        VALUES (?, ?, 'open')
        """,
        (batch_code, total_pending),
    )

    batch_id = cursor.lastrowid

    cursor.execute(
        """
        UPDATE submission_accounts
        SET review_batch_id = ?, exported_at = CURRENT_TIMESTAMP
        WHERE status = 'pending' AND review_batch_id IS NULL
        """,
        (batch_id,),
    )

    conn.commit()
    conn.close()

    return {
        "batch_id": batch_id,
        "batch_code": batch_code,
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


def get_latest_open_batch():
    conn = get_connection()
    cursor = conn.cursor()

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


def get_recent_batches(limit=10):
    conn = get_connection()
    cursor = conn.cursor()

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


def get_open_batches(limit=10):
    conn = get_connection()
    cursor = conn.cursor()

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
               sa.account_username,
               sa.account_password,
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

    cursor.execute(
        """
        SELECT sa.id,
               sa.user_id,
               sa.submission_id,
               sa.account_username,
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
        SELECT COUNT(*) AS submitted_today
        FROM submission_accounts
        WHERE user_id = ? AND DATE(created_at) = DATE('now', 'localtime')
        """,
        (user_id,),
    )
    submitted_today = cursor.fetchone()["submitted_today"] or 0

    cursor.execute(
        """
        SELECT
            SUM(CASE WHEN status = 'valid' THEN 1 ELSE 0 END) AS valid_today,
            SUM(CASE WHEN status = 'rejected' THEN 1 ELSE 0 END) AS rejected_today
        FROM submission_accounts
        WHERE user_id = ?
          AND reviewed_at IS NOT NULL
          AND DATE(reviewed_at) = DATE('now', 'localtime')
        """,
        (user_id,),
    )
    review_stats = cursor.fetchone()

    valid_today = review_stats["valid_today"] or 0
    rejected_today = review_stats["rejected_today"] or 0

    cursor.execute(
        """
        SELECT COALESCE(SUM(approved_amount), 0) AS earned_today
        FROM submissions
        WHERE user_id = ?
          AND reviewed_at IS NOT NULL
          AND DATE(reviewed_at) = DATE('now', 'localtime')
        """,
        (user_id,),
    )
    earned_today = cursor.fetchone()["earned_today"] or 0.0

    conn.close()

    return {
        "submitted_today": submitted_today,
        "valid_today": valid_today,
        "rejected_today": rejected_today,
        "earned_today": earned_today,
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

    cursor.execute("SELECT COUNT(*) AS pending_accounts FROM submission_accounts WHERE status = 'pending'")
    pending_accounts = cursor.fetchone()["pending_accounts"] or 0

    cursor.execute("SELECT COUNT(*) AS open_batches FROM review_batches WHERE status = 'open'")
    open_batches = cursor.fetchone()["open_batches"] or 0

    cursor.execute("SELECT COUNT(*) AS reviewed_batches FROM review_batches WHERE status = 'reviewed'")
    reviewed_batches = cursor.fetchone()["reviewed_batches"] or 0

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
        SELECT COUNT(*) AS today_submitted
        FROM submission_accounts
        WHERE DATE(created_at) = DATE('now', 'localtime')
        """
    )
    today_submitted = cursor.fetchone()["today_submitted"] or 0

    cursor.execute(
        """
        SELECT
            SUM(CASE WHEN status = 'valid' THEN 1 ELSE 0 END) AS today_valid,
            SUM(CASE WHEN status = 'rejected' THEN 1 ELSE 0 END) AS today_rejected
        FROM submission_accounts
        WHERE reviewed_at IS NOT NULL
          AND DATE(reviewed_at) = DATE('now', 'localtime')
        """
    )
    today_review_stats = cursor.fetchone()

    cursor.execute(
        """
        SELECT COALESCE(SUM(approved_amount), 0) AS today_payout
        FROM submissions
        WHERE reviewed_at IS NOT NULL
          AND DATE(reviewed_at) = DATE('now', 'localtime')
        """
    )
    today_payout = cursor.fetchone()["today_payout"] or 0.0

    conn.close()

    return {
        "total_users": total_users,
        "active_users": active_users,
        "pending_accounts": pending_accounts,
        "open_batches": open_batches,
        "reviewed_batches": reviewed_batches,
        "total_main_balance": balance_stats["total_main_balance"] or 0.0,
        "total_hold_balance": balance_stats["total_hold_balance"] or 0.0,
        "total_earned": balance_stats["total_earned"] or 0.0,
        "today_submitted": today_submitted,
        "today_valid": today_review_stats["today_valid"] or 0,
        "today_rejected": today_review_stats["today_rejected"] or 0,
        "today_payout": today_payout,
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