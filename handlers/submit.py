import base64
import time
import requests
from telegram import Update
from telegram.ext import ContextTypes
from config import PUSH_API_URL, PUSH_STATUS_URL
from database import (
    get_user_by_telegram_id,
    get_rate_by_rank,
    is_pending_username_exists,
    create_single_account_submission,
    update_user_mode,
    is_user_banned,
)
from handlers.menu import (
    get_submit_menu_keyboard, get_submit_type_keyboard,
    get_main_menu_keyboard,
)


def parse_cookie_account_line(text: str):
    """
    Supported formats:
    1) username|password
    2) username|password|cookie
    3) username|password|extra|cookie
    """
    raw = (text or "").strip()
    if not raw:
        return {"error": "empty"}

    parts = [p.strip() for p in raw.split("|")]

    if len(parts) < 2:
        return {"error": "invalid_format"}

    username = parts[0].strip().lower()
    password = parts[1].strip()

    if not username or not password:
        return {"error": "missing_username_or_password"}

    # Normal mode
    if len(parts) == 2:
        return {
            "mode": "normal",
            "username": username,
            "password": password,
        }

    # Push mode
    if len(parts) == 3:
        extra = ""
        cookie = parts[2].strip()
    else:
        extra = parts[2].strip()
        cookie = "|".join(parts[3:]).strip()

    if not cookie:
        return {"error": "missing_cookie"}

    if "=" not in cookie:
        return {"error": "invalid_cookie"}

    return {
        "mode": "push",
        "username": username,
        "password": password,
        "extra": extra,
        "cookie": cookie,
    }


def parse_2fa_account_line(text: str):
    """
    Supported format:
    1) username|password|2fa_key
    """
    raw = (text or "").strip()
    if not raw:
        return {"error": "empty"}

    parts = [p.strip() for p in raw.split("|")]

    if len(parts) != 3:
        return {"error": "invalid_2fa_format"}

    username = parts[0].strip().lower()
    password = parts[1].strip()
    twofa_key = parts[2].strip()

    if not username or not password:
        return {"error": "missing_username_or_password"}

    if not twofa_key:
        return {"error": "missing_2fa_key"}

    return {
        "mode": "2fa",
        "username": username,
        "password": password,
        "twofa_key": twofa_key,
    }


def build_converted_line(username: str, password: str, extra: str, cookie: str) -> str:
    """
    Build converted line for push API.

    Format must match website:
    username:password||extra|cookie||

    Important:
    - If extra is empty -> still keep the separator -> results in |||cookie||
    - This is required by the API parser
    """
    username = (username or "").strip()
    password = (password or "").strip()
    extra = (extra or "").strip()
    cookie = (cookie or "").strip()

    return f"{username}:{password}||{extra}|{cookie}||"


def extract_job_id(response_json: dict):
    """
    Tries common shapes:
    {"job_id": "..."}
    {"id": "..."}
    {"data": {"job_id": "..."}}
    {"data": {"id": "..."}}
    """
    if not isinstance(response_json, dict):
        return None

    if response_json.get("job_id"):
        return response_json.get("job_id")

    if response_json.get("id"):
        return response_json.get("id")

    data = response_json.get("data", {})
    if isinstance(data, dict):
        if data.get("job_id"):
            return data.get("job_id")
        if data.get("id"):
            return data.get("id")

    return None


def is_status_complete(status_json: dict):
    """
    Accepts common status markers.
    """
    if not isinstance(status_json, dict):
        return False

    status_value = str(status_json.get("status", "")).strip().lower()
    state_value = str(status_json.get("state", "")).strip().lower()
    message_value = str(status_json.get("message", "")).strip().lower()

    completed_markers = {
        "completed",
        "complete",
        "done",
        "finished",
        "success",
        "successful",
        "processed",
    }

    processing_markers = {
        "pending",
        "processing",
        "running",
        "queued",
        "in_progress",
        "in progress",
    }

    if status_value in completed_markers or state_value in completed_markers:
        return True

    if status_value in processing_markers or state_value in processing_markers:
        return False

    if "complete" in message_value or "success" in message_value or "finished" in message_value:
        return True

    if "processing" in message_value or "pending" in message_value or "running" in message_value:
        return False

    return False


def extract_counts(status_json: dict):
    """
    Tries common result shapes.
    """
    if not isinstance(status_json, dict):
        return 0, 0

    candidates = [status_json]
    data = status_json.get("data")
    if isinstance(data, dict):
        candidates.append(data)

    success_keys = ["success_count", "success", "valid", "ok", "done"]
    failed_keys = ["failed_count", "failed", "invalid", "reject", "rejected"]

    success_count = 0
    failed_count = 0

    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue

        for key in success_keys:
            if key in candidate:
                try:
                    success_count = int(candidate.get(key) or 0)
                    break
                except Exception:
                    pass

        for key in failed_keys:
            if key in candidate:
                try:
                    failed_count = int(candidate.get(key) or 0)
                    break
                except Exception:
                    pass

    return success_count, failed_count


def push_and_check_status(converted_line: str):
    print("CONVERTED LINE:", converted_line)

    try:
        encoded_line = base64.b64encode(converted_line.encode("utf-8")).decode("utf-8")

        push_response = requests.post(
            PUSH_API_URL,
            data=f"accounts={encoded_line}",
            headers={
                "Content-Type": "text/plain",
                "Origin": "https://submitwork.org",
                "Referer": "https://submitwork.org/",
                "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/147.0.0.0 Safari/537.36",
            },
            timeout=20,
        )

        if push_response.status_code not in (200, 201, 202):
            return {
                "success": False,
                "message": f"Push API HTTP {push_response.status_code}"
            }

        try:
            push_json = push_response.json()
        except Exception:
            return {
                "success": False,
                "message": "Push API returned invalid JSON"
            }

        print("PUSH JSON:", push_json)

        job_id = extract_job_id(push_json)
        if not job_id:
            return {
                "success": False,
                "message": "job_id not found in push response"
            }

        max_attempts = 8
        wait_seconds = 3

        for _ in range(max_attempts):
            time.sleep(wait_seconds)

            status_response = requests.get(
                f"{PUSH_STATUS_URL}/{job_id}",
                timeout=20,
            )

            if status_response.status_code != 200:
                continue

            try:
                status_json = status_response.json()
            except Exception:
                continue

            print("STATUS JSON:", status_json)

            if not is_status_complete(status_json):
                continue

            success_count, failed_count = extract_counts(status_json)
            print("STATUS COUNTS:", success_count, failed_count)

            if success_count >= 1 and failed_count == 0:
                return {
                    "success": True,
                    "job_id": job_id,
                    "success_count": success_count,
                    "failed_count": failed_count,
                    "message": f"Success: {success_count} | Failed: {failed_count}"
                }

            return {
                "success": False,
                "job_id": job_id,
                "success_count": success_count,
                "failed_count": failed_count,
                "message": f"Success: {success_count} | Failed: {failed_count}"
            }

        return {
            "success": True,
            "job_id": job_id,
            "success_count": 0,
            "failed_count": 0,
            "message": "Push accepted and queued for processing"
        }

    except Exception as e:
        return {
            "success": False,
            "message": f"Push error: {str(e)}"
        }


async def submit_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user
    telegram_id = telegram_user.id

    user = get_user_by_telegram_id(telegram_id)

    if not user:
        await update.message.reply_text(
            "❌ You are not registered yet.\n\nPlease use /start first."
        )
        return

    if is_user_banned(user["id"]):
        await update.message.reply_text(
            "🚫 Account Restricted\n\n"
            "Your account is currently banned.\n"
            "You cannot submit accounts right now.",
            reply_markup=get_main_menu_keyboard(telegram_id)
        )
        return

    update_user_mode(user["id"], "choose_submit_type")

    text = (
        "📥 Submit Account\n\n"
        "Please choose submit type first.\n\n"
        "🍪 Cookie Submit\n"
        "🔐 2FA Submit"
    )

    await update.message.reply_text(
        text,
        reply_markup=get_submit_type_keyboard()
    )


async def activate_cookie_submit_mode(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user
    telegram_id = telegram_user.id

    user = get_user_by_telegram_id(telegram_id)

    if not user:
        await update.message.reply_text(
            "❌ You are not registered yet.\n\nPlease use /start first."
        )
        return

    update_user_mode(user["id"], "submit_cookie_mode")

    text = (
        "📥 Submit Mode Activated\n\n"
        "Supported formats:\n\n"
        "1️⃣ `username|password`\n"
        "2️⃣ `username|password|cookie`\n"
        "3️⃣ `username|password|extra|cookie`\n\n"
        "📝 Rules:\n"
        "• 2-part input = normal save only\n"
        "• 3/4-part input = auto convert + auto push\n"
        "• If push fails, account will NOT be saved\n\n"
        "🛑 When finished, tap 'Stop Submit'."
    )

    await update.message.reply_text(
        text,
        reply_markup=get_submit_menu_keyboard(),
        parse_mode="Markdown"
    )


async def activate_2fa_submit_mode(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user
    telegram_id = telegram_user.id

    user = get_user_by_telegram_id(telegram_id)

    if not user:
        await update.message.reply_text(
            "❌ You are not registered yet.\n\nPlease use /start first."
        )
        return

    update_user_mode(user["id"], "submit_2fa_mode")

    text = (
        "🔐 2FA Submit Mode Activated\n\n"
        "Supported format:\n\n"
        "`username|password|2fa_key`\n\n"
        "📝 Rules:\n"
        "• 3-part input = direct pending save\n"
        "• 2FA submit does NOT use push API\n"
        "• Submitted data will be saved directly\n\n"
        "🛑 When finished, tap 'Stop Submit'."
    )

    await update.message.reply_text(
        text,
        reply_markup=get_submit_menu_keyboard(),
        parse_mode="Markdown"
    )


async def process_cookie_account_submission(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user
    telegram_id = telegram_user.id
    text_message = (update.message.text or "").strip()

    user = get_user_by_telegram_id(telegram_id)

    if not user:
        await update.message.reply_text(
            "❌ You are not registered yet.\n\nPlease use /start first."
        )
        return

    parsed = parse_cookie_account_line(text_message)

    if "error" in parsed:
        error_map = {
            "empty": (
                "❌ Empty Input\n\n"
                "Send account like:\n"
                "`username|password`\n"
                "or\n"
                "`username|password|cookie`"
            ),
            "invalid_format": (
                "❌ Invalid Format\n\n"
                "Supported:\n"
                "`username|password`\n"
                "`username|password|cookie`\n"
                "`username|password|extra|cookie`"
            ),
            "missing_username_or_password": (
                "❌ Username / Password Missing\n\n"
                "Use:\n"
                "`username|password`"
            ),
            "missing_cookie": (
                "❌ Cookie Missing\n\n"
                "Use:\n"
                "`username|password|cookie`"
            ),
            "invalid_cookie": (
                "❌ Invalid Cookie\n\n"
                "Cookie must contain `=` sign.\n"
                "Example:\n"
                "`username|password|sessionid=abc123`"
            ),
        }

        await update.message.reply_text(
            error_map.get(parsed["error"], "❌ Invalid input"),
            reply_markup=get_submit_menu_keyboard(),
            parse_mode="Markdown"
        )
        return

    username = parsed["username"]
    password = parsed["password"]

    if is_pending_username_exists(username, "cookie"):
        await update.message.reply_text(
            "🚫 Duplicate Pending Username\n\n"
            f"👤 Username: {username}\n"
            "📌 Status: Already Pending",
            reply_markup=get_submit_menu_keyboard()
        )
        return

    rank = user["rank"]
    locked_rate = get_rate_by_rank(rank, "cookie")

    if parsed["mode"] == "normal":
        submission_id, total_hold_amount = create_single_account_submission(
            user_id=user["id"],
            account_username=username,
            account_password=password,
            locked_rate=locked_rate,
            submit_type="cookie",
        )

        await update.message.reply_text(
            "✅ Account Accepted Successfully\n\n"
            f"👤 Username: {username}\n"
            f"📦 Mode: Normal Submit\n"
            f"🧾 Submission ID: #{submission_id}\n"
            f"🏅 Rank: {rank}\n"
            f"💵 Rate: ৳ {locked_rate:.2f}\n"
            f"🕓 Added to Hold Balance: ৳ {total_hold_amount:.2f}\n"
            "📌 Status: Pending Review",
            reply_markup=get_submit_menu_keyboard()
        )
        return

    extra = parsed["extra"]
    cookie = parsed["cookie"]

    converted_line = build_converted_line(
        username=username,
        password=password,
        extra=extra,
        cookie=cookie
    )

    push_result = push_and_check_status(converted_line)

    if not push_result["success"]:
        job_text = ""
        if push_result.get("job_id"):
            job_text = f"🆔 Job ID: {push_result['job_id']}\n"

        await update.message.reply_text(
            "❌ Push Failed\n\n"
            f"👤 Username: {username}\n"
            f"{job_text}"
            "🗃️ Database Save: Not Saved\n"
            f"📡 Details: {push_result['message']}",
            reply_markup=get_submit_menu_keyboard()
        )
        return

    submission_id, total_hold_amount = create_single_account_submission(
        user_id=user["id"],
        account_username=username,
        account_password=password,
        locked_rate=locked_rate,
        submit_type="cookie",
        account_extra=extra if extra else None,
    )

    await update.message.reply_text(
        "✅ Account Accepted & Pushed Successfully\n\n"
        f"👤 Username: {username}\n"
        f"📦 Mode: Cookie Submit\n"
        f"🆔 Job ID: {push_result.get('job_id', 'N/A')}\n"
        f"🧾 Submission ID: #{submission_id}\n"
        f"🏅 Rank: {rank}\n"
        f"💵 Rate: ৳ {locked_rate:.2f}\n"
        f"🕓 Added to Hold Balance: ৳ {total_hold_amount:.2f}\n"
        "📌 Status: Pending Review\n\n"
        f"📊 API Result: {push_result['message']}",
        reply_markup=get_submit_menu_keyboard()
    )


async def process_2fa_account_submission(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user
    telegram_id = telegram_user.id
    text_message = (update.message.text or "").strip()

    user = get_user_by_telegram_id(telegram_id)

    if not user:
        await update.message.reply_text(
            "❌ You are not registered yet.\n\nPlease use /start first."
        )
        return

    parsed = parse_2fa_account_line(text_message)

    if "error" in parsed:
        error_map = {
            "empty": (
                "❌ Empty Input\n\n"
                "Send account like:\n"
                "`username|password|2fa_key`"
            ),
            "invalid_2fa_format": (
                "❌ Invalid Format\n\n"
                "Supported:\n"
                "`username|password|2fa_key`"
            ),
            "missing_username_or_password": (
                "❌ Username / Password Missing\n\n"
                "Use:\n"
                "`username|password|2fa_key`"
            ),
            "missing_2fa_key": (
                "❌ 2FA Key Missing\n\n"
                "Use:\n"
                "`username|password|2fa_key`"
            ),
        }

        await update.message.reply_text(
            error_map.get(parsed["error"], "❌ Invalid input"),
            reply_markup=get_submit_menu_keyboard(),
            parse_mode="Markdown"
        )
        return

    username = parsed["username"]
    password = parsed["password"]
    twofa_key = parsed["twofa_key"]

    if is_pending_username_exists(username, "2fa"):
        await update.message.reply_text(
            "🚫 Duplicate Pending Username\n\n"
            f"👤 Username: {username}\n"
            "📌 Status: Already Pending",
            reply_markup=get_submit_menu_keyboard()
        )
        return

    rank = user["rank"]
    locked_rate = get_rate_by_rank(rank, "2fa")

    submission_id, total_hold_amount = create_single_account_submission(
        user_id=user["id"],
        account_username=username,
        account_password=password,
        locked_rate=locked_rate,
        submit_type="2fa",
        account_2fa_key=twofa_key,
    )

    await update.message.reply_text(
        "✅ 2FA Account Accepted Successfully\n\n"
        f"👤 Username: {username}\n"
        f"📦 Mode: 2FA Submit\n"
        f"🧾 Submission ID: #{submission_id}\n"
        f"🏅 Rank: {rank}\n"
        f"💵 Rate: ৳ {locked_rate:.2f}\n"
        f"🕓 Added to Hold Balance: ৳ {total_hold_amount:.2f}\n"
        "📌 Status: Pending Review",
        reply_markup=get_submit_menu_keyboard()
    )