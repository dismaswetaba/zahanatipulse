import os
import urllib.error
from datetime import datetime, timedelta, timezone
from unittest import mock
import app.dashboard.routes as dashboard_routes
from app import create_app
from app.dashboard import ai
from app.dashboard.ai import AIUnavailable, ask_ai, build_prompt
from db import get_connection
app = create_app()
DEMO_PASSWORD = "Demo@1234"
EAT = timezone(timedelta(hours=3))
failures = 0
created_patient_ids = []
SECRET_NAME = "Zz Secret Dashboard Patient"

PATIENT_FLOW = {"total_patients", "waiting_now", "upcoming_appointments", "completed_today", "queue_by_status"}
STOCK = {"low_stock_count", "out_of_stock_count"}


def login(client, email):
    response = client.post(
        "/api/auth/login",
        json={"email": email, "password": DEMO_PASSWORD},
    )
    assert response.status_code == 200, f"Login failed for {email}"
    return client


def check(label, actual, expected):
    global failures
    ok = actual == expected
    if not ok:
        failures += 1
    print(
        f"{'PASS' if ok else 'FAIL'}  {label}  "
        f"(got {actual}, expected {expected})"
    )


def data_of(client):
    return client.get("/api/dashboard").get_json()


class FakeResponse:
    """Stands in for the answer from the AI service."""

    def __init__(self, payload):
        self.payload = payload

    def read(self):
        return self.payload.encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def cleanup():
    if not created_patient_ids:
        return
    conn = get_connection()
    try:
        with conn:
            with conn.cursor() as cur:
                for patient_id in created_patient_ids:
                    cur.execute("DELETE FROM queue_entries WHERE patient_id = %s", (patient_id,))
                    cur.execute("DELETE FROM appointments WHERE patient_id = %s", (patient_id,))
                    cur.execute("DELETE FROM patients WHERE patient_id = %s", (patient_id,))
    finally:
        conn.close()


try:
    meru_admin = login(app.test_client(), "admin.meru@zahanatipulse.test")
    meru_reception = login(app.test_client(), "reception.meru@zahanatipulse.test")
    meru_clinician = login(app.test_client(), "clinician.meru@zahanatipulse.test")
    meru_pharmacist = login(app.test_client(), "pharmacy.meru@zahanatipulse.test")
    kisumu_admin = login(app.test_client(), "admin.kisumu@zahanatipulse.test")
    kisumu_reception = login(app.test_client(), "reception.kisumu@zahanatipulse.test")
    anonymous = app.test_client()

    # --- Who sees which numbers ---
    check("Anonymous -> dashboard data", anonymous.get("/api/dashboard").status_code, 401)

    admin_data = data_of(meru_admin)
    check("Admin sees patient and queue numbers", PATIENT_FLOW <= set(admin_data), True)
    check("Admin sees stock numbers", STOCK <= set(admin_data), True)
    reception_data = data_of(meru_reception)
    check("Receptionist sees patient and queue numbers", PATIENT_FLOW <= set(reception_data), True)
    check("Receptionist does not see stock numbers", bool(STOCK & set(reception_data)), False)
    clinician_data = data_of(meru_clinician)
    check("Clinician sees patient and queue numbers", PATIENT_FLOW <= set(clinician_data), True)
    check("Clinician does not see stock numbers", bool(STOCK & set(clinician_data)), False)
    pharmacist_data = data_of(meru_pharmacist)
    check("Pharmacist sees stock numbers", STOCK <= set(pharmacist_data), True)
    check("Pharmacist does not see patient or queue numbers", bool(PATIENT_FLOW & set(pharmacist_data)), False)
    # --- The numbers are right ---
    check("Queue has all five statuses", sorted(admin_data["queue_by_status"]), ["Called", "Cancelled", "Completed", "In Service", "Waiting"])
    check("waiting_now matches the queue list", admin_data["waiting_now"], len(meru_clinician.get("/api/queue?status=Waiting").get_json()))
    check("waiting_now matches the Waiting bar", admin_data["waiting_now"], admin_data["queue_by_status"]["Waiting"])
    check("completed_today matches the Completed bar", admin_data["completed_today"], admin_data["queue_by_status"]["Completed"])
    low_items = meru_pharmacist.get("/api/inventory?low=1").get_json()
    all_items = meru_pharmacist.get("/api/inventory").get_json()
    check("low_stock_count matches the inventory page", admin_data["low_stock_count"], len(low_items))
    check("out_of_stock_count matches the inventory page", admin_data["out_of_stock_count"], len([i for i in all_items if i["out_of_stock"]]))
    check("Every number is a whole number", all(isinstance(admin_data[k], int) for k in admin_data if k != "queue_by_status"), True)
    # --- Numbers move when the facility changes, and only that facility ---
    kisumu_before = data_of(kisumu_admin)
    response = meru_reception.post("/api/patients", json={"full_name": SECRET_NAME})
    patient_id = response.get_json()["patient_id"]
    created_patient_ids.append(patient_id)
    after_register = data_of(meru_admin)
    check("Registering a patient adds one", after_register["total_patients"], admin_data["total_patients"] + 1)
    check("Kisumu total is unchanged", data_of(kisumu_admin)["total_patients"], kisumu_before["total_patients"])
    meru_reception.post("/api/queue", json={"patient_id": patient_id, "department": "General"})
    after_queue = data_of(meru_admin)
    check("Joining the queue adds one waiting", after_queue["waiting_now"], after_register["waiting_now"] + 1)
    check("Kisumu waiting is unchanged", data_of(kisumu_admin)["waiting_now"], kisumu_before["waiting_now"])

    when = (datetime.now(EAT) + timedelta(days=30)).replace(hour=9, minute=15, second=7, microsecond=0)
    meru_reception.post("/api/appointments", json={"patient_id": patient_id, "appointment_datetime": when.strftime("%Y-%m-%dT%H:%M:%S"), "service": "Follow-up"})
    check("Booking adds one upcoming appointment", data_of(meru_admin)["upcoming_appointments"], after_queue["upcoming_appointments"] + 1)

    # --- Pages ---
    for label, client in (("Admin", meru_admin), ("Receptionist", meru_reception), ("Clinician", meru_clinician), ("Pharmacist", meru_pharmacist)):
        check(f"{label} opens the dashboard page", client.get("/dashboard").status_code, 200)
    check("Admin sees the summary button", b"Generate summary" in meru_admin.get("/dashboard").data, True)
    check("Receptionist does not see the summary button", b"Generate summary" in meru_reception.get("/dashboard").data, False)
    check("Anonymous is sent to login", anonymous.get("/dashboard").status_code, 302)
    # --- AI summary: access ---
    dashboard_routes.LAST_CALL.clear()
    check("Anonymous -> summary", anonymous.post("/api/ai/summary").status_code, 401)
    for label, client in (("Receptionist", meru_reception), ("Clinician", meru_clinician), ("Pharmacist", meru_pharmacist)):
        check(f"{label} -> summary", client.post("/api/ai/summary").status_code, 403)

    # --- AI summary: what is sent and what comes back ---
    sent = {}
        # The test must not depend on how fast the database is, so make the
    # waiting time very long while we test it.
    original_cooldown = dashboard_routes.COOLDOWN_SECONDS
    dashboard_routes.COOLDOWN_SECONDS = 3600

    def fake_ask(prompt):
        sent["prompt"] = prompt
        return "Mock AI text"

    with mock.patch.object(dashboard_routes, "ask_ai", fake_ask):
        dashboard_routes.LAST_CALL.clear()
        response = meru_admin.post("/api/ai/summary")
        check("Admin gets a summary", response.status_code, 200)
        check("The summary comes from the AI", response.get_json()["source"], "ai")
        check("The AI text is returned", response.get_json()["summary"], "Mock AI text")
        check("The prompt holds the totals", f"Registered patients: {data_of(meru_admin)['total_patients']}" in sent["prompt"], True)
        check("The prompt never holds a patient name", SECRET_NAME in sent["prompt"], False)
        check("The prompt never holds the name of the facility", "Meru Health Centre" in sent["prompt"], False)
        check("A second request straight away is slowed down", meru_admin.post("/api/ai/summary").status_code, 429)
        check("Another admin is not slowed down", kisumu_admin.post("/api/ai/summary").status_code, 200)
        dashboard_routes.LAST_CALL.clear()
        check("After the wait it works again", meru_admin.post("/api/ai/summary").status_code, 200)
    dashboard_routes.COOLDOWN_SECONDS = original_cooldown
    # --- AI summary: when the AI is not available ---
    def broken_ask(prompt):
        raise AIUnavailable("no internet")

    with mock.patch.object(dashboard_routes, "ask_ai", broken_ask):
        dashboard_routes.LAST_CALL.clear()
        response = meru_admin.post("/api/ai/summary")
        body = response.get_json()
        check("A failed AI still gives an answer", response.status_code, 200)
        check("The answer is marked as automatic", body["source"], "basic")
        check("A friendly notice is included", "not available" in body["notice"], True)
        check("The automatic summary has the numbers", str(data_of(meru_admin)["total_patients"]) in body["summary"], True)
        check("The rest of the dashboard still works", meru_admin.get("/api/dashboard").status_code, 200)
       # --- The AI helper itself (no real internet used) ---
    saved_key = os.environ.pop("GEMINI_API_KEY", None)
    saved_model = os.environ.pop("GEMINI_MODEL", None)
    try:
        raised = False
        try:
            ask_ai("hello")
        except AIUnavailable:
            raised = True
        check("No key means the AI is unavailable", raised, True)

        os.environ["GEMINI_API_KEY"] = "test-key-123"
        captured = {}

        def fake_urlopen(request, timeout=None):
            captured["url"] = request.full_url
            captured["method"] = request.get_method()
            captured["headers"] = {k.lower(): v for k, v in request.header_items()}
            captured["body"] = request.data
            return FakeResponse('{"candidates": [{"content": {"parts": [{"text": "Hello "}, {"text": "there"}]}}]}')

        def fails_with(effect=None, payload=None):
            """True if ask_ai gives up (raises AIUnavailable) in this situation."""
            if effect is not None:
                patch = mock.patch.object(ai.urllib.request, "urlopen", mock.Mock(side_effect=effect))
            else:
                patch = mock.patch.object(ai.urllib.request, "urlopen", lambda r, timeout=None: FakeResponse(payload))
            with patch:
                try:
                    ask_ai("hi")
                except AIUnavailable as error:
                    return str(error)
            return None

        with mock.patch.object(ai.urllib.request, "urlopen", fake_urlopen):
            check("Text parts are joined", ask_ai("hi"), "Hello there")
        check("The request goes to the default model", captured["url"], "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash:generateContent")
        check("The request is a POST", captured["method"], "POST")
        check("The key is sent in the header", captured["headers"]["x-goog-api-key"], "test-key-123")
        check("The key is not in the address", "test-key-123" in captured["url"], False)
        check("The key is not in the body", b"test-key-123" in captured["body"], False)
        check("The question is in the body", b'"text": "hi"' in captured["body"], True)

        os.environ["GEMINI_MODEL"] = "gemini-test-model"
        with mock.patch.object(ai.urllib.request, "urlopen", fake_urlopen):
            ask_ai("hi")
        check("GEMINI_MODEL changes the model", "/models/gemini-test-model:generateContent" in captured["url"], True)

        os.environ["GEMINI_MODEL"] = "bad/model?x=1"
        check("A strange model name is refused", fails_with(payload="{}"), "GEMINI_MODEL is not valid")
        os.environ.pop("GEMINI_MODEL")

        check("A network error means the AI is unavailable", fails_with(effect=urllib.error.URLError("offline")), "URLError")
        check("A timeout means the AI is unavailable", fails_with(effect=TimeoutError("slow")), "TimeoutError")
        check("A refused key is reported by number only", fails_with(effect=urllib.error.HTTPError("https://x", 403, "Forbidden", {}, None)), "HTTP 403")
        check("Garbage text means the AI is unavailable", fails_with(payload="not json at all") is not None, True)
        check("No candidates means the AI is unavailable", fails_with(payload='{"candidates": []}') is not None, True)
        check("A blocked answer means the AI is unavailable", fails_with(payload='{"promptFeedback": {"blockReason": "SAFETY"}}') is not None, True)
        check("Missing parts means the AI is unavailable", fails_with(payload='{"candidates": [{"content": {}}]}') is not None, True)
        check("Empty text means the AI is unavailable", fails_with(payload='{"candidates": [{"content": {"parts": []}}]}') is not None, True)

        long_reply = '{"candidates": [{"content": {"parts": [{"text": "' + "a" * 5000 + '"}]}}]}'
        with mock.patch.object(ai.urllib.request, "urlopen", lambda r, timeout=None: FakeResponse(long_reply)):
            check("A very long answer is cut short", len(ai.ask_ai("hi")), ai.MAX_REPLY_CHARACTERS)
    finally:
        os.environ.pop("GEMINI_API_KEY", None)
        os.environ.pop("GEMINI_MODEL", None)
        if saved_key is not None:
            os.environ["GEMINI_API_KEY"] = saved_key
        if saved_model is not None:
            os.environ["GEMINI_MODEL"] = saved_model
finally:
    cleanup()

print()
print("ALL TESTS PASSED" if failures == 0 else f"{failures} TEST(S) FAILED")
