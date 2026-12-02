import time
from datetime import datetime
 
from flask import Blueprint, current_app, jsonify, session
 
from app.auth.decorators import (
    login_required,
    role_required,
    current_facility_id,
    current_user_id,
)
from app.dashboard.ai import AIUnavailable, ask_ai, basic_summary, build_prompt
from app.dashboard.stats import collect_stats
from app.utils import EAT
 
dashboard_bp = Blueprint("dashboard", __name__)
 
# The AI costs money, so each person may ask once every few seconds.
COOLDOWN_SECONDS = 10
LAST_CALL = {}
 
@dashboard_bp.route("/api/dashboard")
@login_required
def dashboard_data():
    stats = collect_stats(current_facility_id(), session["role"])
    return jsonify(stats)
 
 
@dashboard_bp.route("/api/ai/summary", methods=["POST"])
@login_required
@role_required("admin")
def ai_summary():
    user_id = current_user_id()
    now = time.monotonic()
    last = LAST_CALL.get(user_id)
    if last is not None and now - last < COOLDOWN_SECONDS:
        return jsonify({"error": "Please wait a few seconds before asking again"}), 429
    LAST_CALL[user_id] = now
 
    stats = collect_stats(current_facility_id(), "admin")
 
    try:
        summary = ask_ai(build_prompt(stats))
        source = "ai"
        notice = None
    except AIUnavailable as error:
        current_app.logger.warning("AI summary unavailable: %s", error)
        summary = basic_summary(stats)
        source = "basic"
        notice = "The AI assistant is not available right now, so this is an automatic summary."
 
    return jsonify({
        "summary": summary,
        "source": source,
        "notice": notice,
        "generated_at": datetime.now(EAT).isoformat(),
    })
