from conftest import token_for

def headers(token):
    return {"Authorization": f"Bearer {token}"}

def test_health(client):
    assert client.get("/api/health").status_code == 200

def test_role_login_is_enforced(client):
    response = client.post("/api/auth/login", json={"email":"admin@test.com","password":"StrongPass123","role":"employee"})
    assert response.status_code == 401

def test_employee_cannot_create_department(client):
    token = token_for(client, "employee")
    response = client.post("/api/departments", headers=headers(token), json={"name":"Finance"})
    assert response.status_code == 403

def test_admin_can_create_department(client):
    token = token_for(client, "admin")
    response = client.post("/api/departments", headers=headers(token), json={"name":"Finance"})
    assert response.status_code == 201

def test_manager_can_create_and_submit_procedure(client):
    token = token_for(client, "manager")
    response = client.post("/api/procedures", headers=headers(token), json={
        "title":"New employee onboarding", "purpose":"Onboard a new employee",
        "steps":[{"title":"Collect documents","instruction":"Collect required documents"}]})
    assert response.status_code == 201
    pid = response.json["procedure"]["id"]
    submitted = client.post(f"/api/procedures/{pid}/submit", headers=headers(token))
    assert submitted.status_code == 200
    assert submitted.json["procedure"]["status"] == "pending_review"

def test_employee_cannot_access_unassigned_procedure(client):
    manager_token = token_for(client, "manager")
    response = client.post("/api/procedures", headers=headers(manager_token), json={
        "title":"Confidential procedure", "steps":[{"title":"Step","instruction":"Do it"}]})
    pid = response.json["procedure"]["id"]
    employee_token = token_for(client, "employee")
    forbidden = client.get(f"/api/procedures/{pid}", headers=headers(employee_token))
    assert forbidden.status_code == 403
