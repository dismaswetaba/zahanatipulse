import os
 
from flask import Flask, request, session
from dotenv import load_dotenv
 
from app.menu import MENU
 
load_dotenv()
 
 
def create_app():
    app = Flask(__name__)
    app.secret_key = os.getenv("SECRET_KEY")
 
    if not app.secret_key:
        raise RuntimeError("SECRET_KEY is not configured")
 
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
 
    # Render sets RENDER=true, and serves the site over HTTPS. There the login
    # cookie is marked Secure, so browsers never send it over plain HTTP.
    if os.getenv("RENDER"):
        app.config["SESSION_COOKIE_SECURE"] = True
 
    @app.after_request
    def add_safety_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        # Pages and data hold personal details, so browsers must not keep copies.
        if not request.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-store"
        return response
 
    @app.route("/healthz")
    def healthz():
        # Render calls this to check the app is alive. It never touches the database.
        return "ok"
 
    @app.context_processor
    def inject_navigation():
        role = session.get("role")
        return {
            "menu": [
                item for item in MENU
                if role in item["roles"]
            ]
        }
 
    from app.auth.routes import auth_bp
    from app.patients.routes import patients_bp
    from app.appointments.routes import appointments_bp
    from app.queues.routes import queues_bp
    from app.inventory.routes import inventory_bp
    from app.dashboard.routes import dashboard_bp
 
    app.register_blueprint(auth_bp)
    app.register_blueprint(patients_bp)
    app.register_blueprint(appointments_bp)
    app.register_blueprint(queues_bp)
    app.register_blueprint(inventory_bp)
    app.register_blueprint(dashboard_bp)
 
    return app

