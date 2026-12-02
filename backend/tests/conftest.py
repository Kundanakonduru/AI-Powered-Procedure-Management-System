import pytest
from app import create_app
from app.extensions import db
from app.models import User, Department

@pytest.fixture()
def app():
    app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite://",
                      "JWT_SECRET_KEY": "test-secret", "RESET_TOKEN_TTL_MINUTES": 30,
                      "FRONTEND_URL": "http://localhost:5173"})
    with app.app_context():
        db.create_all()
        dept = Department(name="IT")
        db.session.add(dept); db.session.flush()
        admin = User(name="Admin", email="admin@test.com", role="admin")
        admin.set_password("StrongPass123")
        manager = User(name="Manager", email="manager@test.com", role="manager", department_id=dept.id)
        manager.set_password("StrongPass123")
        employee = User(name="Employee", email="employee@test.com", role="employee", department_id=dept.id)
        employee.set_password("StrongPass123")
        db.session.add_all([admin, manager, employee]); db.session.commit()
    yield app
    with app.app_context(): db.drop_all()

@pytest.fixture()
def client(app):
    return app.test_client()

def token_for(client, role):
    email = f"{role}@test.com"
    response = client.post("/api/auth/login", json={"email": email, "password": "StrongPass123", "role": role})
    return response.json["access_token"]
