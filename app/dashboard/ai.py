import json
import os
import re
import urllib.error
import urllib.request
<<<<<<< HEAD
 
=======

>>>>>>> feature/deploy
API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_MODEL = "gemini-3.5-flash"
MODEL_PATTERN = re.compile(r"^[A-Za-z0-9._-]+$")
MAX_REPLY_CHARACTERS = 1500


class AIUnavailable(Exception):
    """The AI assistant could not be used (no key, no internet, or an error)."""
 
 
def build_prompt(stats):
    """Turn the totals into a request. Only numbers go in. No patient details."""
    by_status = stats["queue_by_status"]
    queue_text = ", ".join(f"{status} {count}" for status, count in by_status.items())

    return (
        "You are an assistant for the manager of a small health facility in Kenya. "
        "Using ONLY the numbers below, write a short summary of today's operations "
        "(at most 5 sentences) and then 2 practical suggestions. "
        "Do not invent numbers and do not mention any individual patient.\n\n"
        f"- Registered patients: {stats['total_patients']}\n"
        f"- Patients waiting now: {stats['waiting_now']}\n"
        f"- Queue today by status: {queue_text}\n"
        f"- Visits completed today: {stats['completed_today']}\n"
        f"- Upcoming scheduled appointments: {stats['upcoming_appointments']}\n"
        f"- Medicines below their reorder level: {stats['low_stock_count']}\n"
        f"- Medicines out of stock: {stats['out_of_stock_count']}\n"
    )


def basic_summary(stats):
    """A plain summary written by our own code. Used when the AI is unavailable."""
    lines = [
        f"There are {stats['total_patients']} registered patients. "
        f"Waiting now: {stats['waiting_now']}. "
        f"Visits completed today: {stats['completed_today']}.",
        f"Appointments scheduled ahead: {stats['upcoming_appointments']}.",
    ]

    if stats["waiting_now"] >= 10:
        lines.append("The queue is long. Consider calling patients more quickly or opening another service point.")
    elif stats["waiting_now"] == 0:
        lines.append("Nobody is waiting at the moment.")

    if stats["out_of_stock_count"] > 0:
        lines.append(f"Medicines out of stock: {stats['out_of_stock_count']}. They need an urgent order.")
    if stats["low_stock_count"] > 0:
        lines.append(f"Medicines below their reorder level: {stats['low_stock_count']}. Check the inventory page.")
    if stats["low_stock_count"] == 0:
        lines.append("All medicines are above their reorder levels.")

    return " ".join(lines)


def ask_ai(prompt):
    """Send the prompt to Google Gemini and return its text answer."""
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise AIUnavailable("GEMINI_API_KEY is not set")
<<<<<<< HEAD
 
    model = os.getenv("GEMINI_MODEL") or DEFAULT_MODEL
    if not MODEL_PATTERN.match(model):
        raise AIUnavailable("GEMINI_MODEL is not valid")
 
=======

    model = os.getenv("GEMINI_MODEL") or DEFAULT_MODEL
    if not MODEL_PATTERN.match(model):
        raise AIUnavailable("GEMINI_MODEL is not valid")

>>>>>>> feature/deploy
    body = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"maxOutputTokens": 1024, "temperature": 0.3},
    }).encode("utf-8")

    request = urllib.request.Request(
        f"{API_BASE}/{model}:generateContent",
        data=body,
        method="POST",
        headers={
            "content-type": "application/json",
            "x-goog-api-key": api_key,
            "user-agent": "ZahanatiPulse/1.0",
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        # Only the status number is reported. Never the request, which holds the key.
        raise AIUnavailable(f"HTTP {error.code}") from error
    except (OSError, ValueError) as error:
        raise AIUnavailable(type(error).__name__) from error

    candidates = data.get("candidates") if isinstance(data, dict) else None
    if not isinstance(candidates, list) or not candidates:
        raise AIUnavailable("no answer")

    content = candidates[0].get("content") if isinstance(candidates[0], dict) else None
    parts = content.get("parts") if isinstance(content, dict) else None
    if not isinstance(parts, list):
        raise AIUnavailable("unexpected reply")

    text = "".join(
        part.get("text", "")
        for part in parts
        if isinstance(part, dict)
    ).strip()
    if not text:
        raise AIUnavailable("empty reply")

    return text[:MAX_REPLY_CHARACTERS]
