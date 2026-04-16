from datetime import datetime, timedelta
from database import (
    get_user_by_id,
    get_balance_by_user_id,
    get_effective_valid_count_by_user_id,
    get_user_weekly_rank_position,
)


def safe_str(value, default=""):
    if value is None:
        return default
    return str(value)


def get_bd_now():
    return datetime.utcnow() + timedelta(hours=6)


def build_dynamic_variable_map(user_id, extra_data=None):
    extra_data = extra_data or {}

    user = get_user_by_id(user_id)
    balance = get_balance_by_user_id(user_id)

    user_name = ""
    first_name = ""
    username = ""
    rank = ""
    valid_referral_count = 0
    cookie_valid = 0
    twofa_valid = 0

    if user:
        user_name = user["full_name"] or ""
        first_name = user_name.split()[0] if user_name.strip() else ""
        username = user["username"] or ""
        rank = user["rank"] or ""
        valid_referral_count = user["valid_referral_count"] or 0
        cookie_valid = user["cookie_valid_count"] or 0
        twofa_valid = user["twofa_valid_count"] or 0

    main_balance = 0.0
    hold_balance = 0.0
    total_earned = 0.0

    if balance:
        main_balance = float(balance["main_balance"] or 0)
        hold_balance = float(balance["hold_balance"] or 0)
        total_earned = float(balance["total_earned"] or 0)

    weekly_position_data = get_user_weekly_rank_position(user_id)
    weekly_rank = weekly_position_data.get("position") or ""
    weekly_score = weekly_position_data.get("score") or 0

    now_bd = get_bd_now()

    variable_map = {
        "{name}": safe_str(user_name),
        "{first_name}": safe_str(first_name),
        "{username}": safe_str(username),
        "{user_id}": safe_str(user_id),
        "{rank}": safe_str(rank),

        "{balance}": f"{main_balance:.2f}",
        "{main_balance}": f"{main_balance:.2f}",
        "{hold_balance}": f"{hold_balance:.2f}",
        "{total_earned}": f"{total_earned:.2f}",

        "{valid}": safe_str(cookie_valid + twofa_valid),
        "{cookie_valid}": safe_str(cookie_valid),
        "{2fa_valid}": safe_str(twofa_valid),
        "{effective_valid}": safe_str(get_effective_valid_count_by_user_id(user_id)),

        "{referral_count}": safe_str(valid_referral_count),
        "{referral_valid}": safe_str(valid_referral_count),

        "{weekly_rank}": safe_str(weekly_rank),
        "{weekly_score}": safe_str(int(weekly_score) if weekly_score else 0),

        "{date}": now_bd.strftime("%Y-%m-%d"),
        "{time}": now_bd.strftime("%H:%M:%S"),
    }

    extra_variable_map = {
        "{withdraw_amount}": safe_str(extra_data.get("withdraw_amount", "")),
        "{withdraw_method}": safe_str(extra_data.get("withdraw_method", "")),
        "{withdraw_number}": safe_str(extra_data.get("withdraw_number", "")),
        "{trx_id}": safe_str(extra_data.get("trx_id", "")),
        "{note}": safe_str(extra_data.get("note", "")),
    }

    variable_map.update(extra_variable_map)
    return variable_map


def render_dynamic_text(text, user_id, extra_data=None):
    if not text:
        return ""

    rendered = str(text)
    variable_map = build_dynamic_variable_map(user_id, extra_data=extra_data)

    for key, value in variable_map.items():
        rendered = rendered.replace(key, value)

    return rendered