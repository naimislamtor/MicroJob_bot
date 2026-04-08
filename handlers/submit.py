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
)
from handlers.menu import get_submit_menu_keyboard


def parse_account_line(text: str):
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


def build_converted_line(username: str, password: str, extra: str, cookie: str) -> str:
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

    status = status_json.get("status")
    if isinstance(status, str):
        status = status.strip().lower()
        if status in {"completed", "done", "success", "finished"}:
            return True
        if status in {"processing", "pending", "queued", "running"}:
            return False

    data = status_json.get("data", {})
    if isinstance(data, dict):
        nested_status = data.get("status")
        if isinstance(nested_status, str):
            nested_status = nested_status.strip().lower()
            if nested_status in {"completed", "done", "success", "finished"}:
                return True
            if nested_status in {"processing", "pending", "queued", "running"}:
                return False

    return False


def extract_counts(status_json: dict):
    """
    Tries both top-level and data-level fields.
    """
    success_count = 0
    failed_count = 0

    if isinstance(status_json, dict):
        success_count = status_json.get("success_count", 0) or 0
        failed_count = status_json.get("failed_count", 0) or 0

        data = status_json.get("data", {})
        if isinstance(data, dict):
            success_count = data.get("success_count", success_count) or 0
            failed_count = data.get("failed_count", failed_count) or 0

    return success_count, failed_count


def push_and_check_status(converted_line: str):
    try:
        encoded = base64.b64encode(converted_line.encode()).decode()
        payload = f"accounts={encoded}"

        push_response = requests.post(
            PUSH_API_URL,
            headers={"Content-Type": "text/plain"},
            data=payload,
            timeout=20,
        )

        if push_response.status_code != 202:
            return {
                "success": False,
                "message": f"Push failed with status {push_response.status_code}"
            }

        try:
            push_json = push_response.json()
        except Exception:
            return {
                "success": False,
                "message": "Push response is not valid JSON"
            }

        job_id = extract_job_id(push_json)
        if not job_id:
            return {
                "success": False,
                "message": "job_id not found in push response"
            }

        # Retry status check
        max_attempts = 3
        wait_seconds = 2
        last_status_json = None

        for _ in range(max_attempts):
            time.sleep(wait_seconds)

            status_response = requests.get(
                f"{PUSH_STATUS_URL}/{job_id}",
                timeout=20,
            )

            if status_response.status_code != 200:
                last_status_json = {
                    "status_code": status_response.status_code
                }
                continue

            try:
                status_json = status_response.json()
            except Exception:
                last_status_json = {"error": "invalid_json"}
                continue

            last_status_json = status_json

            if not is_status_complete(status_json):
                continue

            success_count, failed_count = extract_counts(status_json)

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
            "success": False,
            "job_id": job_id,
            "message": "Status check timeout or still processing"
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

    update_user_mode(user["id"], "submit_mode")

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


async def process_single_account_submission(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user
    telegram_id = telegram_user.id
    text_message = (update.message.text or "").strip()

    user = get_user_by_telegram_id(telegram_id)

    if not user:
        await update.message.reply_text(
            "❌ You are not registered yet.\n\nPlease use /start first."
        )
        return

    parsed = parse_account_line(text_message)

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

    if is_pending_username_exists(username):
        await update.message.reply_text(
            "🚫 Duplicate Pending Username\n\n"
            f"👤 Username: {username}\n"
            "📌 Status: Already Pending",
            reply_markup=get_submit_menu_keyboard()
        )
        return

    rank = user["rank"]
    locked_rate = get_rate_by_rank(rank)

    # Normal mode
    if parsed["mode"] == "normal":
        submission_id, total_hold_amount = create_single_account_submission(
            user_id=user["id"],
            account_username=username,
            account_password=password,
            locked_rate=locked_rate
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

    # Push mode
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

    # Save only after final success
    submission_id, total_hold_amount = create_single_account_submission(
        user_id=user["id"],
        account_username=username,
        account_password=password,
        locked_rate=locked_rate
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