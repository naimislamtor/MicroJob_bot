from database import get_connection
from config import RANK_RATES


def column_exists(cursor, table_name, column_name):
    cursor.execute(f"PRAGMA table_info({table_name})")
    columns = cursor.fetchall()
    return any(column["name"] == column_name for column in columns)


def init_db():
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        telegram_id INTEGER UNIQUE NOT NULL,
        full_name TEXT,
        username TEXT,
        rank TEXT NOT NULL DEFAULT 'Bronze',
        referrer_id INTEGER,
        is_active INTEGER NOT NULL DEFAULT 1,
        current_mode TEXT NOT NULL DEFAULT 'idle',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS balances (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER UNIQUE NOT NULL,
        main_balance REAL NOT NULL DEFAULT 0,
        hold_balance REAL NOT NULL DEFAULT 0,
        total_earned REAL NOT NULL DEFAULT 0,
        total_withdrawn REAL NOT NULL DEFAULT 0,
        FOREIGN KEY (user_id) REFERENCES users(id)
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS submissions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        quantity INTEGER NOT NULL DEFAULT 0,
        locked_rate REAL NOT NULL,
        total_hold_amount REAL NOT NULL DEFAULT 0,
        valid_count INTEGER DEFAULT 0,
        rejected_count INTEGER DEFAULT 0,
        approved_amount REAL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'pending',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        reviewed_at TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id)
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS submission_accounts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        submission_id INTEGER NOT NULL,
        user_id INTEGER NOT NULL,
        account_username TEXT NOT NULL,
        account_password TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending',
        review_batch_id INTEGER,
        exported_at TIMESTAMP,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        reviewed_at TIMESTAMP,
        FOREIGN KEY (submission_id) REFERENCES submissions(id),
        FOREIGN KEY (user_id) REFERENCES users(id)
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS review_batches (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        batch_code TEXT UNIQUE NOT NULL,
        total_accounts INTEGER NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'open',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        reviewed_at TIMESTAMP
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS admin_review_sessions (
        admin_telegram_id INTEGER PRIMARY KEY,
        selected_batch_code TEXT,
        status TEXT NOT NULL DEFAULT 'idle',
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS admin_action_sessions (
        admin_telegram_id INTEGER PRIMARY KEY,
        action_type TEXT,
        target_user_id INTEGER,
        target_username TEXT,
        selected_rank TEXT,
        temp_value TEXT,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS rank_rates (
        rank_name TEXT PRIMARY KEY,
        rate REAL NOT NULL
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS rank_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        old_rank TEXT NOT NULL,
        new_rank TEXT NOT NULL,
        reason TEXT NOT NULL DEFAULT 'manual',
        changed_by INTEGER,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id)
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS withdraw_requests (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        amount REAL NOT NULL,
        method TEXT,
        account_info TEXT,
        status TEXT NOT NULL DEFAULT 'pending',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        reviewed_at TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id)
    )
    """)

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT
    )
    """)

    try:
        if not column_exists(cursor, "users", "current_mode"):
            cursor.execute("ALTER TABLE users ADD COLUMN current_mode TEXT NOT NULL DEFAULT 'idle'")
    except Exception:
        pass

    try:
        if not column_exists(cursor, "submission_accounts", "review_batch_id"):
            cursor.execute("ALTER TABLE submission_accounts ADD COLUMN review_batch_id INTEGER")
    except Exception:
        pass

    try:
        if not column_exists(cursor, "submission_accounts", "exported_at"):
            cursor.execute("ALTER TABLE submission_accounts ADD COLUMN exported_at TIMESTAMP")
    except Exception:
        pass

    for rank_name, rate in RANK_RATES.items():
        cursor.execute("""
            INSERT OR IGNORE INTO rank_rates (rank_name, rate)
            VALUES (?, ?)
        """, (rank_name, rate))

    conn.commit()
    conn.close()
    print("Database initialized successfully!")


if __name__ == "__main__":
    init_db()