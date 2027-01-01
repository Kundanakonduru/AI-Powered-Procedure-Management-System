import os
from datetime import timedelta
from flask import Flask, jsonify, request
from flask_cors import CORS
from flask_jwt_extended import JWTManager
from dotenv import load_dotenv
from werkzeug.exceptions import HTTPException
from .extensions import db
from .routes import api

def create_app(test_config=None):
    env_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".env"))
    load_dotenv(env_path, override=True)
    flask_kwargs = {"instance_path": "/tmp/instance"} if os.getenv("VERCEL") else {}
    app = Flask(__name__, **flask_kwargs)
    default_db = "sqlite:////tmp/procura_dev.db" if os.getenv("VERCEL") else "sqlite:///procura_dev.db"
    app.config.update(
        SECRET_KEY=os.getenv("SECRET_KEY", "dev-only-change-me"),
        JWT_SECRET_KEY=os.getenv("JWT_SECRET_KEY", "dev-jwt-change-me"),
        JWT_ACCESS_TOKEN_EXPIRES=timedelta(minutes=30),
        SQLALCHEMY_DATABASE_URI=os.getenv("DATABASE_URL", default_db),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        AUTO_CREATE_DB=os.getenv("AUTO_CREATE_DB", "true").lower() == "true",
        RESET_TOKEN_TTL_MINUTES=int(os.getenv("RESET_TOKEN_TTL_MINUTES", "30")),
        FRONTEND_URL=os.getenv("FRONTEND_URL", "http://localhost:5173"),
    )
    if test_config:
        app.config.update(test_config)
    db.init_app(app)
    JWTManager(app)
    raw_origins = os.getenv("CORS_ORIGINS", "*").strip()
    origins = "*" if not raw_origins or raw_origins == "*" else [o.strip() for o in raw_origins.split(",") if o.strip()]
    CORS(
        app,
        resources={r"/*": {"origins": origins}},
        allow_headers=["Content-Type", "Authorization"],
        methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        supports_credentials=False,
    )

    @app.after_request
    def ensure_cors_headers(response):
        req_origin = request.headers.get("Origin", "")
        if origins == "*" or req_origin.endswith(".vercel.app"):
            response.headers["Access-Control-Allow-Origin"] = req_origin or "*"
        else:
            response.headers.setdefault("Access-Control-Allow-Origin", ", ".join(origins))
        response.headers.setdefault("Access-Control-Allow-Headers", "Content-Type, Authorization")
        response.headers.setdefault("Access-Control-Allow-Methods", "GET, POST, PATCH, PUT, DELETE, OPTIONS")
        return response
    app.register_blueprint(api, url_prefix="/api")

    @app.get("/")
    def index():
        return jsonify(service="Procura AI API", status="ok", health="/api/health")

    @app.get("/api/health")
    def health():
        try:
            db.session.execute(db.text("SELECT 1"))
            return jsonify(status="healthy", database="connected")
        except Exception:
            db.session.rollback()
            return jsonify(status="degraded", database="unavailable"), 503

    @app.errorhandler(HTTPException)
    def handle_http_error(exc):
        return jsonify(error=exc.description or exc.name), exc.code

    @app.errorhandler(Exception)
    def handle_unexpected_error(exc):
        app.logger.exception("Unhandled server error")
        db.session.rollback()
        return jsonify(error="Internal server error. Check backend logs and database connection."), 500

    with app.app_context():
        from . import models  # noqa
        from .seed import seed_demo_data
        if app.config.get("AUTO_CREATE_DB", False):
            try:
                db.create_all()
                if not app.config.get("TESTING"):
                    seed_demo_data()
            except Exception as exc:
                app.logger.exception("Database initialization failed during startup: %s", exc)
    return app
