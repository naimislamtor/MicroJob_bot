BOT_TOKEN = "8791197305:AAHaOWZ7s5jZ05U3sPQxGJG_IMpzpVO-siw"
ADMIN_IDS = [6049219143]

DB_PATH = "data/bot.db"

RANKS = ["Bronze", "Silver", "Gold", "Diamond", "VIP"]

COOKIE_RANK_RATES = {
    "Bronze": 2.60,
    "Silver": 2.70,
    "Gold": 2.85,
    "Diamond": 3.00,
    "VIP": 3.20,
}

TWOFA_RANK_RATES = {
    "Bronze": 1.85,
    "Silver": 2.00,
    "Gold": 2.15,
    "Diamond": 2.30,
    "VIP": 2.50,
}

AUTO_RANK_RULES = {
    "Silver": {
        "required_effective_valid": 100,
        "required_valid_referrals": 2,
        "benefits": [
            "Higher earning rate than Bronze",
            "Unlock next level progress toward Gold",
        ],
    },
    "Gold": {
        "required_effective_valid": 1000,
        "required_valid_referrals": 5,
        "benefits": [
            "Higher earning rate than Silver",
            "Unlock next level progress toward Diamond",
        ],
    },
    "Diamond": {
        "required_effective_valid": 2500,
        "required_valid_referrals": 10,
        "benefits": [
            "Higher earning rate than Gold",
            "Eligible for top-tier non-VIP progression",
        ],
    },
}

VIP_ALLOWED_DURATIONS = {
    "15_days": 15,
    "30_days": 30,
}

REFERRAL_FIXED_REWARD = 50.0

COOKIE_REFERRAL_RATES = {
    "Bronze": 0.05,
    "Silver": 0.10,
    "Gold": 0.15,
    "Diamond": 0.20,
    "VIP": 0.30,
}

TWOFA_REFERRAL_RATES = {
    "Bronze": 0.05,
    "Silver": 0.10,
    "Gold": 0.15,
    "Diamond": 0.20,
    "VIP": 0.30,
}
REFERRAL_VALIDATION_EFFECTIVE_COUNT = 100
# ================= WEEKLY RANKING BONUS =================
WEEKLY_RANKING_BONUS = {
    1: 200.0,
    2: 150.0,
    3: 100.0,
    4: 50.0,
    5: 50.0,
    6: 50.0,
    7: 50.0,
    8: 50.0,
    9: 50.0,
    10: 50.0,
}

# ================= WITHDRAW LOG SETTINGS =================
WITHDRAW_LOG_CHAT_ID = -1003906069755

WITHDRAW_LOG_PROMO = (
    "✨ Fast • Secure • Trusted Withdraw System\n"
    "💼 Powered by admin MicroJob Ultimate"
)

PUSH_API_URL = "https://submitwork.org/api/push"
PUSH_STATUS_URL = "https://submitwork.org/api/status"