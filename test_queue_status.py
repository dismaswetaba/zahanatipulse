from datetime import datetime, timedelta, timezone
 
from app import create_app
from app.queues.validators import DEPARTMENTS
from db import get_connection
 
app = create_app()
DEMO_PASSWORD = "Demo@1234"
EAT = timezone(timedelta(hours=3))
failures = 0
created_patient_ids = []
 
 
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
 
 
def new_patient(client, name):
    response = client.post("/api/patients", json={"full_name": name})
    assert response.status_code == 201, f"Could not create {name}"
    patient_id = response.get_json()["patient_id"]
    created_patient_ids.append(patient_id)
    return patient_id
 
 
def join_queue(client, patient_id, department):
    response = client.post(
        "/api/queue",
        json={"patient_id": patient_id, "department": department},
    )
    assert response.status_code == 201, "Could not add a test patient to the queue"
    return response.get_json()["queue_entry_id"]
 
 
def set_status(client, entry_id, status):
    return client.put(f"/api/queue/{entry_id}", json={"status": status})
 
 
def names(client, query):
    return [e["patient_name"] for e in client.get(f"/api/queue?{query}").get_json()]
 
 
def cleanup():
    if not created_patient_ids:
        return
    conn = get_connection()
    try:
        with conn:
            with conn.cursor() as cur:
                for patient_id in created_patient_ids:
                    cur.execute("DELETE FROM queue_entries WHERE patient_id = %s", (patient_id,))
                    cur.execute("DELETE FROM patients WHERE patient_id = %s", (patient_id,))
    finally:
        conn.close()
 
 
try:
    meru_reception = login(app.test_client(), "reception.meru@zahanatipulse.test")
    meru_clinician = login(app.test_client(), "clinician.meru@zahanatipulse.test")
    meru_pharmacist = login(app.test_client(), "pharmacy.meru@zahanatipulse.test")
    meru_admin = login(app.test_client(), "admin.meru@zahanatipulse.test")
    kisumu_clinician = login(app.test_client(), "clinician.kisumu@zahanatipulse.test")
    kisumu_reception = login(app.test_client(), "reception.kisumu@zahanatipulse.test")
    anonymous = app.test_client()
 
    # Use a department where nobody is waiting, in BOTH facilities, so this
    # test never calls or changes a real patient's queue entry.
    department = None
    for candidate in reversed(DEPARTMENTS):
        meru_waiting = meru_clinician.get(f"/api/queue?status=Waiting&department={candidate}").get_json()
        kisumu_waiting = kisumu_clinician.get(f"/api/queue?status=Waiting&department={candidate}").get_json()
        if not meru_waiting and not kisumu_waiting:
            department = candidate
            break
 
    if department is None:
        print("SKIPPED: every department has patients waiting. Run this when a queue is empty.")
    else:
        print(f"Using the {department} department for this test.\n")
 
        p1 = new_patient(meru_reception, "Status Test One")
        p2 = new_patient(meru_reception, "Status Test Two")
        p3 = new_patient(meru_reception, "Status Test Three")
        e1 = join_queue(meru_reception, p1, department)
        e2 = join_queue(meru_reception, p2, department)
        e3 = join_queue(meru_reception, p3, department)
 
        # --- Access control ---
        check("Anonymous -> change status", anonymous.put(f"/api/queue/{e1}", json={"status": "Called"}).status_code, 401)
        check("Pharmacist -> change status", set_status(meru_pharmacist, e1, "Called").status_code, 403)
        check("Admin -> change status", set_status(meru_admin, e1, "Called").status_code, 403)
        check("Anonymous -> call next", anonymous.post("/api/queue/call-next", json={}).status_code, 401)
        check("Receptionist cannot call next", meru_reception.post("/api/queue/call-next", json={"department": department}).status_code, 403)
        check("Pharmacist cannot call next", meru_pharmacist.post("/api/queue/call-next", json={}).status_code, 403)
 
        # --- Who may do what ---
        check("Receptionist cannot call a patient", set_status(meru_reception, e1, "Called").status_code, 403)
        check("Clinician cannot cancel", set_status(meru_clinician, e1, "Cancelled").status_code, 403)
 
        # --- Input checks ---
        check("Unknown status is refused", set_status(meru_clinician, e1, "Banana").status_code, 400)
        check("Waiting is not a status you can move to", set_status(meru_clinician, e1, "Waiting").status_code, 400)
        check("Missing status is refused", meru_clinician.put(f"/api/queue/{e1}", json={}).status_code, 400)
        check("Non-JSON body is refused", meru_clinician.put(f"/api/queue/{e1}", data="hello", content_type="text/plain").status_code, 400)
        check("Missing entry gives 404", set_status(meru_clinician, 999999, "Called").status_code, 404)
        check("Kisumu clinician cannot touch a Meru entry", set_status(kisumu_clinician, e1, "Called").status_code, 404)
 
        # --- Invalid jumps ---
        check("Waiting cannot jump to In Service", set_status(meru_clinician, e1, "In Service").status_code, 409)
        check("Waiting cannot jump to Completed", set_status(meru_clinician, e1, "Completed").status_code, 409)
 
        # --- The normal journey ---
        response = set_status(meru_clinician, e1, "Called")
        check("Clinician calls the patient", response.status_code, 200)
        check("Status is Called", response.get_json()["status"], "Called")
        check("called_at is filled in", response.get_json()["called_at"] is not None, True)
        check("A Called entry cannot be called again", set_status(meru_clinician, e1, "Called").status_code, 409)
        check("Called cannot jump to Completed", set_status(meru_clinician, e1, "Completed").status_code, 409)
 
        response = set_status(meru_clinician, e1, "In Service")
        check("Clinician starts the visit", response.status_code, 200)
        check("Status is In Service", response.get_json()["status"], "In Service")
        check("Receptionist cannot cancel an In Service entry", set_status(meru_reception, e1, "Cancelled").status_code, 409)
 
        response = set_status(meru_clinician, e1, "Completed")
        check("Clinician completes the visit", response.status_code, 200)
        check("Status is Completed", response.get_json()["status"], "Completed")
        check("completed_at is filled in", response.get_json()["completed_at"] is not None, True)
        check("A Completed entry cannot change again", set_status(meru_clinician, e1, "Completed").status_code, 409)
        check("A Completed entry cannot be cancelled", set_status(meru_reception, e1, "Cancelled").status_code, 409)
 
        # --- Cancelling ---
        response = set_status(meru_reception, e2, "Cancelled")
        check("Receptionist cancels a waiting patient", response.status_code, 200)
        check("Cancelled entry has no completed_at", response.get_json()["completed_at"], None)
        check("A Cancelled entry cannot be called", set_status(meru_clinician, e2, "Called").status_code, 409)
 
        set_status(meru_clinician, e3, "Called")
        check("Receptionist cancels a called patient who did not come", set_status(meru_reception, e3, "Cancelled").status_code, 200)
 
        # --- An entry from an earlier day ---
        stale_patient = new_patient(meru_reception, "Status Test Old")
        yesterday = (datetime.now(EAT) - timedelta(days=1)).date()
        conn = get_connection()
        try:
            with conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO queue_entries
                            (facility_id, patient_id, queue_number, queue_date, department)
                        VALUES (1, %s, 9999, %s, %s)
                        RETURNING queue_entry_id
                        """,
                        (stale_patient, yesterday, department),
                    )
                    stale_id = cur.fetchone()[0]
        finally:
            conn.close()
        check("An entry from yesterday cannot be changed", set_status(meru_clinician, stale_id, "Called").status_code, 409)
 
        # --- Call next patient ---
        n1 = new_patient(meru_reception, "Call Test First")
        n2 = new_patient(meru_reception, "Call Test Second")
        n3 = new_patient(meru_reception, "Call Test Third")
        join_queue(meru_reception, n1, department)
        join_queue(meru_reception, n2, department)
 
        check("Bad department is refused", meru_clinician.post("/api/queue/call-next", json={"department": "Cafeteria"}).status_code, 400)
        check("Non-JSON body is refused", meru_clinician.post("/api/queue/call-next", data="hello", content_type="text/plain").status_code, 400)
 
        response = meru_clinician.post("/api/queue/call-next", json={"department": department})
        check("Call next works", response.status_code, 200)
        check("It calls the person who arrived first", response.get_json()["patient_name"], "Call Test First")
        check("That entry is now Called", response.get_json()["status"], "Called")
        check("called_at is filled in", response.get_json()["called_at"] is not None, True)
 
        response = meru_clinician.post("/api/queue/call-next", json={"department": department})
        check("Calling again takes the next person", response.get_json()["patient_name"], "Call Test Second")
 
        response = meru_clinician.post("/api/queue/call-next", json={"department": department})
        check("Nobody left gives 404", response.status_code, 404)
 
        join_queue(meru_reception, n3, department)
        check("Kisumu clinician finds nobody in Kisumu", kisumu_clinician.post("/api/queue/call-next", json={"department": department}).status_code, 404)
        check("Meru patient was not called by Kisumu", "Call Test Third" in names(meru_clinician, f"status=Waiting&department={department}"), True)
 
        # --- Lists ---
        check("Called filter finds a called patient", "Call Test Second" in names(meru_clinician, f"status=Called&department={department}"), True)
        check("Completed filter finds the finished patient", "Status Test One" in names(meru_clinician, f"status=Completed&department={department}"), True)
        check("Cancelled filter finds the cancelled patient", "Status Test Two" in names(meru_clinician, f"status=Cancelled&department={department}"), True)
        check("Active filter hides finished patients", "Status Test One" in names(meru_clinician, f"status=active&department={department}"), False)
        check("Active filter shows called patients", "Call Test Second" in names(meru_clinician, f"status=active&department={department}"), True)
        check("Kisumu list never shows Meru patients", "Call Test Second" in names(kisumu_reception, "status=all"), False)
 
        # --- Page ---
        check("Clinician sees the call-next button", b"Call next patient" in meru_clinician.get("/queue").data, True)
        check("Receptionist does not see the call-next button", b"Call next patient" in meru_reception.get("/queue").data, False)
finally:
    cleanup()
 
print()
print("ALL TESTS PASSED" if failures == 0 else f"{failures} TEST(S) FAILED")


