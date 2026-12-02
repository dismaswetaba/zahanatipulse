import json
import os
import urllib.error
import urllib.request
 
API_URL = "https://api.anthropic.com/v1/messages"
DEFAULT_MODEL = "claude-haiku-5-5"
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
        f"{stats['waiting_now']} are waiting now and {stats['completed_today']} "
        f"visits have been completed today.",
        f"{stats['upcoming_appointments']} appointments are scheduled ahead.",
    ]
 
    if stats["waiting_now"] >= 10:
        lines.append("The queue is long. Consider calling patients more quickly or opening another service point.")
    elif stats["waiting_now"] == 0:
        lines.append("Nobody is waiting at the moment.")
 
    if stats["out_of_stock_count"] > 0:
        lines.append(f"{stats['out_of_stock_count']} medicines are out of stock and need an urgent order.")
    if stats["low_stock_count"] > 0:
        lines.append(f"{stats['low_stock_count']} medicines are below their reorder level. Check the inventory page.")
    if stats["low_stock_count"] == 0:
        lines.append("All medicines are above their reorder levels.")
 
    return " ".join(lines)
 
 
def ask_ai(prompt):
    """Send the prompt to the AI service and return its text answer."""
    api_key = os.getenv("AI_API_KEY")
    if not api_key:
        raise AIUnavailable("AI_API_KEY is not set")
 
    body = json.dumps({
        "model": os.getenv("AI_MODEL") or DEFAULT_MODEL,
        "max_tokens": 400,
        "messages": [{"role": "user", "content": prompt}],
    }).encode("utf-8")
 
    request = urllib.request.Request(
        API_URL,
        data=body,
        method="POST",
        headers={
            "content-type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "user-agent": "ZahanatiPulse/1.0",
        },
    )
 
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            data = json.loads(response.read().decode("utf-8"))
    except (OSError, ValueError) as error:
        # Only the kind of error is reported. Never the request, which holds the key.
        raise AIUnavailable(type(error).__name__) from error
 
    blocks = data.get("content") if isinstance(data, dict) else None
    if not isinstance(blocks, list):
        raise AIUnavailable("unexpected reply")
 
    text = "".join(
        block.get("text", "")
        for block in blocks
        if isinstance(block, dict) and block.get("type") == "text"
    ).strip()
    if not text:
        raise AIUnavailable("empty reply")
 
    return text[:MAX_REPLY_CHARACTERS]


