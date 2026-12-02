import os
from datetime import timedelta
from flask import Flask, jsonify
from flask_cors import CORS
from flask_jwt_extended import JWTManager
from dotenv import load_dotenv
from .extensions import db
from .routes import api

def create_app(test_config=None):
    load_dotenv()
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.getenv("SECRET_KEY", "dev-only-change-me"),
        JWT_SECRET_KEY=os.getenv("JWT_SECRET_KEY", "dev-jwt-change-me"),
        JWT_ACCESS_TOKEN_EXPIRES=timedelta(minutes=30),
        SQLALCHEMY_DATABASE_URI=os.getenv("DATABASE_URL", "sqlite:///procura_dev.db"),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        RESET_TOKEN_TTL_MINUTES=int(os.getenv("RESET_TOKEN_TTL_MINUTES", "30")),
        FRONTEND_URL=os.getenv("FRONTEND_URL", "http://localhost:5173"),
    )
    if test_config:
        app.config.update(test_config)
    db.init_app(app)
    JWTManager(app)
    origins = os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
    CORS(app, resources={r"/api/*": {"origins": origins}}, supports_credentials=False)
    app.register_blueprint(api, url_prefix="/api")

    @app.get("/api/health")
    def health():
        try:
            db.session.execute(db.text("SELECT 1"))
            return jsonify(status="healthy", database="connected")
        except Exception:
            db.session.rollback()
            return jsonify(status="degraded", database="unavailable"), 503

    with app.app_context():
        from . import models  # noqa
        if app.config.get("AUTO_CREATE_DB", False):
            db.create_all()
    return app
