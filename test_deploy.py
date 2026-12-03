import os
 
from app import create_app
 
failures = 0
DEMO_PASSWORD = "Demo@1234"
LOGIN = {"email": "reception.meru@zahanatipulse.test", "password": DEMO_PASSWORD}
 
 
def check(label, actual, expected):
    global failures
    ok = actual == expected
    if not ok:
        failures += 1
    print(
        f"{'PASS' if ok else 'FAIL'}  {label}  "
        f"(got {actual}, expected {expected})"
    )
 
 
def login_cookies(app):
    response = app.test_client().post("/api/auth/login", json=LOGIN)
    return " | ".join(response.headers.getlist("Set-Cookie"))
 
 
saved_render = os.environ.pop("RENDER", None)
try:
    # --- Everyday (local) settings ---
    app = create_app()
    client = app.test_client()
 
    response = client.get("/healthz")
    check("The health address answers", response.status_code, 200)
    check("The health address says ok", response.get_data(as_text=True), "ok")
 
    page = client.get("/login")
    check("Pages say nosniff", page.headers.get("X-Content-Type-Options"), "nosniff")
    check("Pages cannot be put in a frame", page.headers.get("X-Frame-Options"), "DENY")
    check("Referrer is limited", page.headers.get("Referrer-Policy"), "same-origin")
    check("Pages are not cached", page.headers.get("Cache-Control"), "no-store")
    check("Data answers are not cached", client.get("/api/dashboard").headers.get("Cache-Control"), "no-store")
    check("Style files may be cached", client.get("/static/css/style.css").headers.get("Cache-Control") != "no-store", True)
 
    cookies = login_cookies(app)
    check("Local login cookie is HttpOnly", "HttpOnly" in cookies, True)
    check("Local login cookie is SameSite=Lax", "SameSite=Lax" in cookies, True)
    check("Local login cookie is not Secure (plain http works)", "Secure" in cookies, False)
 
    # --- The Staff page (admin only, read-only) ---
    def logged_in(email):
        browser = app.test_client()
        browser.post("/api/auth/login", json={"email": email, "password": DEMO_PASSWORD})
        return browser
 
    admin = logged_in("admin.meru@zahanatipulse.test")
    check("Admin opens the Staff page", admin.get("/staff").status_code, 200)
    check("The Staff page has the staff table", b"staff-list" in admin.get("/staff").data, True)
    for role_email in ("reception.meru", "clinician.meru", "pharmacy.meru"):
        check(f"{role_email} is blocked from the Staff page", logged_in(f"{role_email}@zahanatipulse.test").get("/staff").status_code, 403)
    check("Anonymous is sent to login from the Staff page", client.get("/staff").status_code, 302)
 
    # --- Settings on Render ---
    os.environ["RENDER"] = "true"
    live_cookies = login_cookies(create_app())
    check("Live login cookie is Secure", "Secure" in live_cookies, True)
    check("Live login cookie is HttpOnly", "HttpOnly" in live_cookies, True)
    check("Live login cookie is SameSite=Lax", "SameSite=Lax" in live_cookies, True)
    os.environ.pop("RENDER", None)
 
    # --- A missing secret stops the app ---
    saved_secret = os.environ.pop("SECRET_KEY", None)
    try:
        refused = False
        try:
            create_app()
        except RuntimeError:
            refused = True
        check("The app refuses to start without SECRET_KEY", refused, True)
    finally:
        if saved_secret is not None:
            os.environ["SECRET_KEY"] = saved_secret
finally:
    os.environ.pop("RENDER", None)
    if saved_render is not None:
        os.environ["RENDER"] = saved_render
 
print()
print("ALL TESTS PASSED" if failures == 0 else f"{failures} TEST(S) FAILED")
