from datetime import datetime, timedelta, timezone
 
from app import create_app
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
    """Register a brand-new test patient so old queue entries cannot interfere."""
    response = client.post("/api/patients", json={"full_name": name})
    assert response.status_code == 201, f"Could not create {name}"
    patient_id = response.get_json()["patient_id"]
    created_patient_ids.append(patient_id)
    return patient_id
 
 
def add(client, patient_id, department="General", appointment_id=None):
    body = {"patient_id": patient_id, "department": department}
    if appointment_id is not None:
        body["appointment_id"] = appointment_id
    return client.post("/api/queue", json=body)
 
 
def book(client, patient_id, days):
    moment = datetime.now(EAT) + timedelta(days=days)
    when = moment.replace(hour=11, minute=0, second=0, microsecond=0)
    response = client.post(
        "/api/appointments",
        json={
            "patient_id": patient_id,
            "appointment_datetime": when.strftime("%Y-%m-%dT%H:%M"),
            "service": "Follow-up",
        },
    )
    assert response.status_code == 201, "Could not book a test appointment"
    return response.get_json()["appointment_id"]
 
 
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
    meru_reception = login(app.test_client(), "reception.meru@zahanatipulse.test")
    meru_clinician = login(app.test_client(), "clinician.meru@zahanatipulse.test")
    meru_pharmacist = login(app.test_client(), "pharmacy.meru@zahanatipulse.test")
    meru_admin = login(app.test_client(), "admin.meru@zahanatipulse.test")
    kisumu_reception = login(app.test_client(), "reception.kisumu@zahanatipulse.test")
    anonymous = app.test_client()
 
    # --- Access control ---
    check("Anonymous -> queue", anonymous.get("/api/queue").status_code, 401)
    check("Pharmacist -> queue", meru_pharmacist.get("/api/queue").status_code, 403)
    check("Admin -> queue", meru_admin.get("/api/queue").status_code, 403)
 
    patient_a = new_patient(meru_reception, "Queue Test Alpha")
    patient_b = new_patient(meru_reception, "Queue Test Beta")
    patient_c = new_patient(meru_reception, "Queue Test Gamma")
    patient_d = new_patient(meru_reception, "Queue Test Delta")
    patient_e = new_patient(meru_reception, "Queue Test Epsilon")
    patient_f = new_patient(meru_reception, "Queue Test Zeta")
    kisumu_patient = new_patient(kisumu_reception, "Queue Test Kisumu")
 
    check("Clinician cannot add to the queue", add(meru_clinician, patient_a).status_code, 403)
    check("Pharmacist cannot add to the queue", add(meru_pharmacist, patient_a).status_code, 403)
 
    # --- Adding ---
    response = add(meru_reception, patient_a)
    check("Receptionist adds a patient", response.status_code, 201)
    first = response.get_json()
    check("Status starts as Waiting", first["status"], "Waiting")
    check("Queue number is a positive whole number", isinstance(first["queue_number"], int) and first["queue_number"] >= 1, True)
    check("Response includes the patient name", first["patient_name"], "Queue Test Alpha")
    check("Queue date is today in Kenya", first["queue_date"], datetime.now(EAT).date().isoformat())
 
    response = add(meru_reception, patient_b)
    second = response.get_json()
    check("Second patient is added", response.status_code, 201)
    check("Numbers in one department go up by one", second["queue_number"], first["queue_number"] + 1)
 
    # --- Rules ---
    check("Same patient twice is refused", add(meru_reception, patient_a).status_code, 409)
    check("Same patient in another department is refused", add(meru_reception, patient_a, "Laboratory").status_code, 409)
    check("Unknown department is refused", add(meru_reception, patient_c, "Cafeteria").status_code, 400)
    check("Missing patient is refused", meru_reception.post("/api/queue", json={"department": "General"}).status_code, 400)
    check("Kisumu patient cannot be queued by Meru", add(meru_reception, kisumu_patient).status_code, 400)
    check("Patient that does not exist is refused", add(meru_reception, 99999).status_code, 400)
    check("Bad appointment id is refused", add(meru_reception, patient_c, appointment_id="abc").status_code, 400)
    check("Non-JSON body is refused", meru_reception.post("/api/queue", data="hello", content_type="text/plain").status_code, 400)
 
    # --- Linking to an appointment ---
    appointment_c = book(meru_reception, patient_c, 20)
    appointment_d = book(meru_reception, patient_d, 21)
    check("Appointment that belongs to another patient is refused", add(meru_reception, patient_e, appointment_id=appointment_c).status_code, 400)
    check("Appointment that does not exist is refused", add(meru_reception, patient_e, appointment_id=999999).status_code, 400)
 
    cancelled_appointment = book(meru_reception, patient_e, 22)
    meru_reception.put(f"/api/appointments/{cancelled_appointment}", json={"status": "Cancelled"})
    check("Cancelled appointment is refused", add(meru_reception, patient_e, appointment_id=cancelled_appointment).status_code, 400)
 
    response = add(meru_reception, patient_c, "Antenatal", appointment_c)
    check("Patient is queued with their own appointment", response.status_code, 201)
    check("Response shows the linked appointment", response.get_json()["appointment_id"], appointment_c)
 
    # --- Isolation across facilities ---
    response = add(kisumu_reception, kisumu_patient)
    check("Kisumu receptionist queues a Kisumu patient", response.status_code, 201)
 
    # --- Listing ---
    meru_list = meru_reception.get("/api/queue").get_json()
    meru_names = [e["patient_name"] for e in meru_list]
    check("Meru list contains Alpha and Beta", "Queue Test Alpha" in meru_names and "Queue Test Beta" in meru_names, True)
    check("Meru list does not contain the Kisumu patient", "Queue Test Kisumu" in meru_names, False)
    kisumu_names = [e["patient_name"] for e in kisumu_reception.get("/api/queue?status=all").get_json()]
    check("Kisumu list contains its own patient", "Queue Test Kisumu" in kisumu_names, True)
    check("Kisumu list does not contain Meru patients", "Queue Test Alpha" in kisumu_names, False)
    check("Default list shows only Waiting", all(e["status"] == "Waiting" for e in meru_list), True)
    check("Oldest is listed first", meru_names.index("Queue Test Alpha") < meru_names.index("Queue Test Beta"), True)
 
    general_names = [e["patient_name"] for e in meru_reception.get("/api/queue?department=General").get_json()]
    check("Department filter keeps General patients", "Queue Test Alpha" in general_names, True)
    check("Department filter removes other departments", "Queue Test Gamma" in general_names, False)
    antenatal_names = [e["patient_name"] for e in meru_reception.get("/api/queue?department=Antenatal").get_json()]
    check("Antenatal filter finds Gamma", "Queue Test Gamma" in antenatal_names, True)
    active_names = [e["patient_name"] for e in meru_reception.get("/api/queue?status=active").get_json()]
    check("Active filter includes Alpha", "Queue Test Alpha" in active_names, True)
    all_names = [e["patient_name"] for e in meru_reception.get("/api/queue?status=all").get_json()]
    check("All filter includes Alpha", "Queue Test Alpha" in all_names, True)
    check("Bad status filter is refused", meru_reception.get("/api/queue?status=banana").status_code, 400)
    check("Bad department filter is refused", meru_reception.get("/api/queue?department=banana").status_code, 400)
    check("Clinician can view the queue", meru_clinician.get("/api/queue").status_code, 200)
 
    # --- Pages ---
    check("Receptionist opens the queue page", meru_reception.get("/queue").status_code, 200)
    check("Receptionist sees the add form", b"Add a patient to the queue" in meru_reception.get("/queue").data, True)
    check("Clinician opens the queue page", meru_clinician.get("/queue").status_code, 200)
    check("Clinician does not see the add form", b"Add a patient to the queue" in meru_clinician.get("/queue").data, False)
    check("Pharmacist is blocked from the page", meru_pharmacist.get("/queue").status_code, 403)
    check("Anonymous is sent to login", anonymous.get("/queue").status_code, 302)
finally:
    cleanup()
 
print()
print("ALL TESTS PASSED" if failures == 0 else f"{failures} TEST(S) FAILED")
