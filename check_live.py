"""Checks a running copy of ZahanatiPulse, on your laptop or on Render.
 
It only reads data. It never creates, changes or deletes anything.
 
Usage:
    python3 check_live.py https://your-app.onrender.com
    python3 check_live.py http://127.0.0.1:5000
    python3 check_live.py https://your-app.onrender.com --ai    (also tries the AI summary)
"""
import http.cookiejar
import json
import sys
import time
import urllib.error
import urllib.request
 
PASSWORD = "Demo@1234"
failures = 0
passes = 0
 
 
class Browser:
    """A tiny web browser that remembers cookies, so it can stay logged in."""
 
    def __init__(self, base):
        self.base = base
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
 
    def send(self, path, body=None, timeout=60):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        request = urllib.request.Request(
            self.base + path,
            data=data,
            method="POST" if body is not None else "GET",
            headers={"content-type": "application/json"},
        )
        try:
            with self.opener.open(request, timeout=timeout) as response:
                return response.status, response.read().decode("utf-8", "replace"), response.headers, response.geturl()
        except urllib.error.HTTPError as error:
            return error.code, error.read().decode("utf-8", "replace"), error.headers, error.geturl()
 
    def get_json(self, path):
        status, text, _, _ = self.send(path)
        try:
            return status, json.loads(text)
        except ValueError:
            return status, None
 
    def login(self, email, password=PASSWORD):
        status, _, headers, _ = self.send("/api/auth/login", {"email": email, "password": password})
        return status, headers
 
 
def check(label, actual, expected):
    global failures, passes
    if actual == expected:
        passes += 1
    else:
        failures += 1
    print(f"{'PASS' if actual == expected else 'FAIL'}  {label}  (got {actual}, expected {expected})")
 
 
def wake_up(base):
    """A sleeping free Render site can take about a minute to answer."""
    print("Waking the site (this can take up to a minute on Render's free plan)...")
    started = time.monotonic()
    while time.monotonic() - started < 180:
        try:
            status, text, _, _ = Browser(base).send("/healthz", timeout=90)
            if status == 200 and text == "ok":
                print(f"  Awake after {time.monotonic() - started:.0f} seconds.\n")
                return True
        except OSError:
            pass
        time.sleep(5)
    return False
 
 
# Which API addresses each role may open (200) and must not open (403).
RULES = {
    "admin": {
        "email": "admin.meru@zahanatipulse.test",
        "allowed": ["/api/staff", "/api/dashboard"],
        "forbidden": ["/api/patients", "/api/appointments", "/api/queue", "/api/inventory"],
        "pages_ok": ["/dashboard", "/staff"],
        "pages_blocked": ["/patients", "/appointments", "/queue", "/inventory"],
    },
    "receptionist": {
        "email": "reception.meru@zahanatipulse.test",
        "allowed": ["/api/patients", "/api/appointments", "/api/queue", "/api/dashboard"],
        "forbidden": ["/api/inventory", "/api/staff"],
        "pages_ok": ["/dashboard", "/patients", "/appointments", "/queue"],
        "pages_blocked": ["/inventory", "/staff"],
    },
    "clinician": {
        "email": "clinician.meru@zahanatipulse.test",
        "allowed": ["/api/patients", "/api/appointments", "/api/queue", "/api/dashboard"],
        "forbidden": ["/api/inventory", "/api/staff"],
        "pages_ok": ["/dashboard", "/patients", "/appointments", "/queue"],
        "pages_blocked": ["/inventory", "/staff"],
    },
    "pharmacist": {
        "email": "pharmacy.meru@zahanatipulse.test",
        "allowed": ["/api/inventory", "/api/inventory/movements", "/api/dashboard"],
        "forbidden": ["/api/patients", "/api/appointments", "/api/queue", "/api/staff"],
        "pages_ok": ["/dashboard", "/inventory"],
        "pages_blocked": ["/patients", "/appointments", "/queue", "/staff"],
    },
}
 
 
def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        print(__doc__)
        raise SystemExit(2)
    base = args[0].rstrip("/")
    use_ai = "--ai" in sys.argv
    secure_site = base.startswith("https://")
 
    if not wake_up(base):
        print("The site did not wake up. Check the Render logs.")
        raise SystemExit(1)
 
    # --- Basics ---
    status, text, headers, _ = Browser(base).send("/login")
    check("The login page opens", status, 200)
    check("Pages say nosniff", headers.get("X-Content-Type-Options"), "nosniff")
    check("Pages cannot be put in a frame", headers.get("X-Frame-Options"), "DENY")
    check("Pages are not cached", headers.get("Cache-Control"), "no-store")
 
    anonymous = Browser(base)
    check("Anonymous -> dashboard data", anonymous.send("/api/dashboard")[0], 401)
    check("Anonymous -> a patient", anonymous.send("/api/patients/1")[0], 401)
    check("Anonymous is sent to the login page", "/login" in anonymous.send("/dashboard")[3], True)
    check("A wrong password is refused", Browser(base).login("admin.meru@zahanatipulse.test", "wrong")[0], 401)
 
    # --- Every role ---
    browsers = {}
    for role, rule in RULES.items():
        print(f"\n--- {role} ---")
        browser = Browser(base)
        started = time.monotonic()
        status, headers = browser.login(rule["email"])
        check(f"{role} logs in", status, 200)
        print(f"      (login took {time.monotonic() - started:.1f} seconds)")
        browsers[role] = browser
 
        if secure_site:
            cookie = " | ".join(headers.get_all("Set-Cookie") or [])
            check(f"{role} cookie is Secure", "Secure" in cookie, True)
            check(f"{role} cookie is HttpOnly", "HttpOnly" in cookie, True)
            check(f"{role} cookie is SameSite=Lax", "SameSite=Lax" in cookie, True)
 
        for path in rule["allowed"]:
            check(f"{role} may open {path}", browser.send(path)[0], 200)
        for path in rule["forbidden"]:
            check(f"{role} is refused {path}", browser.send(path)[0], 403)
        for path in rule["pages_ok"]:
            check(f"{role} may see the page {path}", browser.send(path)[0], 200)
        for path in rule["pages_blocked"]:
            check(f"{role} is refused the page {path}", browser.send(path)[0], 403)
 
    # --- Dashboard numbers per role ---
    print("\n--- dashboard numbers ---")
    admin_numbers = browsers["admin"].get_json("/api/dashboard")[1] or {}
    pharmacist_numbers = browsers["pharmacist"].get_json("/api/dashboard")[1] or {}
    check("Admin sees the patient and the stock numbers", {"total_patients", "low_stock_count"} <= set(admin_numbers), True)
    check("Pharmacist sees no patient numbers", "total_patients" in pharmacist_numbers, False)
 
    # --- Facility isolation: Meru against Kisumu ---
    print("\n--- Meru against Kisumu ---")
    kisumu = {}
    for role, email in (
        ("receptionist", "reception.kisumu@zahanatipulse.test"),
        ("pharmacist", "pharmacy.kisumu@zahanatipulse.test"),
        ("admin", "admin.kisumu@zahanatipulse.test"),
    ):
        kisumu[role] = Browser(base)
        check(f"Kisumu {role} logs in", kisumu[role].login(email)[0], 200)
 
    meru_reception = browsers["receptionist"]
    check("Meru receptionist reads Meru patient 1", meru_reception.send("/api/patients/1")[0], 200)
    check("Meru receptionist cannot read Kisumu patient 7", meru_reception.send("/api/patients/7")[0], 404)
    check("Meru cannot read Kisumu patient 7 even with facility_id in the address", meru_reception.send("/api/patients/7?facility_id=1")[0], 404)
    check("Kisumu receptionist reads Kisumu patient 7", kisumu["receptionist"].send("/api/patients/7")[0], 200)
    check("Kisumu receptionist cannot read Meru patient 1", kisumu["receptionist"].send("/api/patients/1")[0], 404)
 
    meru_patients = meru_reception.get_json("/api/patients")[1] or []
    kisumu_patients = kisumu["receptionist"].get_json("/api/patients")[1] or []
    check("Meru patient numbers all start with MRU", bool(meru_patients) and all(p["patient_number"].startswith("MRU") for p in meru_patients), True)
    check("Kisumu patient numbers all start with KSM", bool(kisumu_patients) and all(p["patient_number"].startswith("KSM") for p in kisumu_patients), True)
 
    meru_stock = {i["inventory_id"] for i in (browsers["pharmacist"].get_json("/api/inventory")[1] or [])}
    kisumu_stock = {i["inventory_id"] for i in (kisumu["pharmacist"].get_json("/api/inventory")[1] or [])}
    check("Meru and Kisumu stock lists never overlap", bool(meru_stock) and bool(kisumu_stock) and not (meru_stock & kisumu_stock), True)
 
    meru_staff = browsers["admin"].get_json("/api/staff")[1] or []
    kisumu_staff = kisumu["admin"].get_json("/api/staff")[1] or []
    check("Meru admin sees only Meru staff", bool(meru_staff) and not any("kisumu" in s["email"] for s in meru_staff), True)
    check("Kisumu admin sees only Kisumu staff", bool(kisumu_staff) and not any("meru" in s["email"] for s in kisumu_staff), True)
    check("The staff list never shows password hashes", any("password" in s for s in meru_staff), False)
 
    # --- Optional: the AI summary ---
    if use_ai:
        print("\n--- AI summary ---")
        status, text, _, _ = browsers["admin"].send("/api/ai/summary", {})
        check("The summary request works", status, 200)
        try:
            answer = json.loads(text)
        except ValueError:
            answer = {}
        print(f"      Source: {answer.get('source')}")
        print(f"      Notice: {answer.get('notice')}")
        print(f"      Text:   {(answer.get('summary') or '')[:160]}")
 
    # --- Logging out ---
    print("\n--- logging out ---")
    for role, browser in browsers.items():
        browser.send("/api/auth/logout", {})
        check(f"{role} is logged out", browser.send("/api/dashboard")[0], 401)
 
    print(f"\n{passes} passed, {failures} failed.")
    print("ALL CHECKS PASSED" if failures == 0 else "SOME CHECKS FAILED")
    raise SystemExit(0 if failures == 0 else 1)
 
 
main()

