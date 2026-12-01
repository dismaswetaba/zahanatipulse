from app import create_app
from db import get_connection, transaction
 
app = create_app()
DEMO_PASSWORD = "Demo@1234"
failures = 0
created_movement_ids = []
restore = {}  # inventory_id -> the quantity it had before the test
 
 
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
 
 
def stock_of(client, inventory_id):
    items = client.get("/api/inventory").get_json()
    return next(i["quantity"] for i in items if i["inventory_id"] == inventory_id)
 
 
def move(client, inventory_id, kind, quantity):
    return client.post(
        "/api/inventory/movements",
        json={"inventory_id": inventory_id, "movement_type": kind, "quantity": quantity},
    )
 
 
def cleanup():
    """Put the stock back exactly as it was and remove the test movements."""
    conn = get_connection()
    try:
        with conn:
            with conn.cursor() as cur:
                for movement_id in created_movement_ids:
                    cur.execute("DELETE FROM stock_movements WHERE movement_id = %s", (movement_id,))
                for inventory_id, quantity in restore.items():
                    cur.execute("UPDATE inventory SET quantity = %s WHERE inventory_id = %s", (quantity, inventory_id))
    finally:
        conn.close()
 
 
try:
    meru_pharmacist = login(app.test_client(), "pharmacy.meru@zahanatipulse.test")
    kisumu_pharmacist = login(app.test_client(), "pharmacy.kisumu@zahanatipulse.test")
    meru_reception = login(app.test_client(), "reception.meru@zahanatipulse.test")
    meru_clinician = login(app.test_client(), "clinician.meru@zahanatipulse.test")
    meru_admin = login(app.test_client(), "admin.meru@zahanatipulse.test")
    anonymous = app.test_client()
 
    # --- Access control ---
    for label, client in (("Anonymous", anonymous), ("Receptionist", meru_reception),
                          ("Clinician", meru_clinician), ("Admin", meru_admin)):
        expected = 401 if client is anonymous else 403
        check(f"{label} -> inventory list", client.get("/api/inventory").status_code, expected)
        check(f"{label} -> movement history", client.get("/api/inventory/movements").status_code, expected)
        check(f"{label} -> record movement", move(client, 1, "received", 1).status_code, expected)
 
    # --- Listing ---
    meru_items = meru_pharmacist.get("/api/inventory").get_json()
    kisumu_items = kisumu_pharmacist.get("/api/inventory").get_json()
    meru_ids = {i["inventory_id"] for i in meru_items}
    kisumu_ids = {i["inventory_id"] for i in kisumu_items}
    check("Meru has stock items", len(meru_items) > 0, True)
    check("Meru and Kisumu items never overlap", meru_ids & kisumu_ids, set())
    check("Low-stock flag matches the numbers", all(i["low_stock"] == (i["quantity"] < i["reorder_level"]) for i in meru_items), True)
    low_first = [i["low_stock"] for i in meru_items]
    check("Low-stock items are listed first", low_first == sorted(low_first, reverse=True), True)
 
    low_only = meru_pharmacist.get("/api/inventory?low=1").get_json()
    check("Low filter returns only low items", all(i["low_stock"] for i in low_only), True)
    check("Low filter finds every low item", {i["inventory_id"] for i in low_only}, {i["inventory_id"] for i in meru_items if i["low_stock"]})
    found = meru_pharmacist.get("/api/inventory?search=paracetamol").get_json()
    check("Search finds Paracetamol", len(found) >= 1 and all("paracetamol" in i["name"].lower() for i in found), True)
    check("Search with no match is empty", meru_pharmacist.get("/api/inventory?search=zzzz").get_json(), [])
 
    paracetamol = found[0]["inventory_id"]
    kisumu_item = next(iter(kisumu_ids))
    start = stock_of(meru_pharmacist, paracetamol)
    restore[paracetamol] = start
 
    # --- Receiving and issuing ---
    response = move(meru_pharmacist, paracetamol, "received", 25)
    check("Pharmacist receives stock", response.status_code, 201)
    received = response.get_json()
    created_movement_ids.append(received["movement_id"])
    check("New quantity is reported", received["quantity_after"], start + 25)
    check("The stock level really changed", stock_of(meru_pharmacist, paracetamol), start + 25)
    my_name = meru_pharmacist.get("/api/auth/me").get_json()["full_name"]
    check("Movement records who did it", received["recorded_by"], my_name)
 
    response = move(meru_pharmacist, paracetamol, "issued", 10)
    check("Pharmacist issues stock", response.status_code, 201)
    created_movement_ids.append(response.get_json()["movement_id"])
    check("Stock goes down when issued", stock_of(meru_pharmacist, paracetamol), start + 15)
 
    # --- Not enough stock ---
    too_many = start + 1000
    before_movements = len(meru_pharmacist.get("/api/inventory/movements?inventory_id=%d" % paracetamol).get_json())
    response = move(meru_pharmacist, paracetamol, "issued", too_many)
    check("Issuing more than we have is refused", response.status_code, 409)
    check("The refusal says how much is available", "available" in response.get_json()["error"], True)
    check("Stock is unchanged after the refusal", stock_of(meru_pharmacist, paracetamol), start + 15)
    after_movements = len(meru_pharmacist.get("/api/inventory/movements?inventory_id=%d" % paracetamol).get_json())
    check("No movement was recorded for the refused request", after_movements, before_movements)
 
    response = move(meru_pharmacist, paracetamol, "issued", start + 15)
    check("Issuing exactly everything is allowed", response.status_code, 201)
    created_movement_ids.append(response.get_json()["movement_id"])
    check("Stock reaches zero", stock_of(meru_pharmacist, paracetamol), 0)
    zero_item = next(i for i in meru_pharmacist.get("/api/inventory").get_json() if i["inventory_id"] == paracetamol)
    check("Zero stock is flagged as out of stock", zero_item["out_of_stock"], True)
    check("Nothing more can be issued at zero", move(meru_pharmacist, paracetamol, "issued", 1).status_code, 409)
 
    response = move(meru_pharmacist, paracetamol, "received", start)
    created_movement_ids.append(response.get_json()["movement_id"])
    check("Receiving restores the stock", stock_of(meru_pharmacist, paracetamol), start)
 
    # --- Validation ---
    check("Missing medicine is refused", meru_pharmacist.post("/api/inventory/movements", json={"movement_type": "received", "quantity": 5}).status_code, 400)
    check("Unknown movement type is refused", move(meru_pharmacist, paracetamol, "stolen", 5).status_code, 400)
    for bad in (0, -5, "abc", 1.5, True, None, 100001):
        check(f"Quantity {bad!r} is refused", move(meru_pharmacist, paracetamol, "received", bad).status_code, 400)
    check("Non-JSON body is refused", meru_pharmacist.post("/api/inventory/movements", data="hello", content_type="text/plain").status_code, 400)
    check("A medicine that does not exist gives 404", move(meru_pharmacist, 999999, "received", 5).status_code, 404)
    check("Bad history filter is refused", meru_pharmacist.get("/api/inventory/movements?inventory_id=abc").status_code, 400)
        # --- Facility isolation ---
    check("Meru cannot add stock to a Kisumu item", move(meru_pharmacist, kisumu_item, "received", 5).status_code, 404)
    check("Meru cannot issue a Kisumu item", move(meru_pharmacist, kisumu_item, "issued", 1).status_code, 404)
    history = meru_pharmacist.get("/api/inventory/movements").get_json()
    check("Meru history never shows Kisumu items", any(h["inventory_id"] in kisumu_ids for h in history), False)
    check("Asking for another facility's history gives nothing", meru_pharmacist.get(f"/api/inventory/movements?inventory_id={kisumu_item}").get_json(), [])
    own_history = meru_pharmacist.get(f"/api/inventory/movements?inventory_id={paracetamol}").get_json()
    check("History lists the test movements newest first", [h["movement_type"] for h in own_history[:2]], ["received", "issued"])
    check("Kisumu history never shows Meru movements", any(h["inventory_id"] in meru_ids for h in kisumu_pharmacist.get("/api/inventory/movements").get_json()), False)
 
    # --- The database protects itself too ---
    raised = False
    try:
        conn = get_connection()
        try:
            with conn:
                with conn.cursor() as cur:
                    cur.execute("UPDATE inventory SET quantity = -1 WHERE inventory_id = %s", (paracetamol,))
        finally:
            conn.close()
    except Exception:
        raised = True
    check("The database itself refuses negative stock", raised, True)
 
    # --- A failed transaction leaves nothing behind ---
    try:
        with transaction() as cur:
            cur.execute("UPDATE inventory SET quantity = quantity + 500 WHERE inventory_id = %s", (paracetamol,))
            raise RuntimeError("something went wrong half way")
    except RuntimeError:
        pass
    check("A failed transaction is rolled back completely", stock_of(meru_pharmacist, paracetamol), start)
 
    # --- Pages ---
    check("Pharmacist opens the inventory page", meru_pharmacist.get("/inventory").status_code, 200)
    check("The page has the movement form", b"Record a stock movement" in meru_pharmacist.get("/inventory").data, True)
    check("Receptionist is blocked from the page", meru_reception.get("/inventory").status_code, 403)
    check("Admin is blocked from the page", meru_admin.get("/inventory").status_code, 403)
    check("Anonymous is sent to login", anonymous.get("/inventory").status_code, 302)
finally:
    cleanup()
 
print()
print("ALL TESTS PASSED" if failures == 0 else f"{failures} TEST(S) FAILED")

