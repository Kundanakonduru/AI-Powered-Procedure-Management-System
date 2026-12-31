import hashlib, secrets, os
from datetime import datetime, timedelta, timezone
from flask import Blueprint, request, jsonify, current_app
from flask_jwt_extended import create_access_token, jwt_required, get_jwt_identity
from sqlalchemy import func
from .extensions import db
from .models import User, Department, Procedure, ProcedureVersion, Assignment, PasswordReset, AuditLog
from .security import roles_required, current_user
from .ai_service import generate_procedure, analyze_procedure
from .email_service import send_reset_email

api = Blueprint("api", __name__)
VALID_ROLES = {"admin", "manager", "employee"}

def body():
    return request.get_json(silent=True) or {}

def log_action(actor, action, entity_type, entity_id=None, details=None):
    db.session.add(AuditLog(actor_id=actor.id if actor else None, action=action,
                            entity_type=entity_type, entity_id=entity_id, details=details or {}))

def manager_department_check(user, department_id):
    return user.role == "admin" or user.department_id == department_id

@api.get("/auth/departments")
def public_departments():
    rows = Department.query.order_by(Department.name).all()
    return jsonify(departments=[{"id": d.id, "name": d.name, "description": d.description} for d in rows])

@api.post("/auth/register")
def register():
    data = body()
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    role = (data.get("role") or "").lower()
    department_id = data.get("department_id")

    if not name or not email or "@" not in email:
        return jsonify(error="Valid name and email are required"), 400
    if role not in VALID_ROLES:
        return jsonify(error="Select a valid role (admin, manager, or employee)"), 400
    if len(password) < 6:
        return jsonify(error="Password must contain at least 6 characters"), 400
    if User.query.filter(func.lower(User.email) == email).first():
        return jsonify(error="Email is already registered"), 409

    if role == "admin":
        department_id = None
    else:
        if department_id:
            if not Department.query.get(department_id):
                return jsonify(error="Department not found"), 404
        else:
            dept = Department.query.order_by(Department.id).first()
            if not dept:
                dept = Department(name="Engineering", description="Default department")
                db.session.add(dept)
                db.session.flush()
            department_id = dept.id

    user = User(name=name, email=email, role=role, department_id=department_id)
    user.set_password(password)
    db.session.add(user)
    db.session.flush()
    log_action(user, "user.registered", "user", user.id, {"role": role})
    db.session.commit()
    token = create_access_token(identity=str(user.id))
    return jsonify(access_token=token, user=user.public()), 201

@api.post("/auth/login")
def login():
    data = body()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    role = (data.get("role") or "").lower()
    user = User.query.filter(func.lower(User.email) == email).first()
    if not user or not user.check_password(password) or not user.is_active or user.role != role:
        return jsonify(error="Invalid email, password, or selected role"), 401
    token = create_access_token(identity=str(user.id))
    return jsonify(access_token=token, user=user.public())

@api.post("/auth/forgot-password")
def forgot_password():
    email = (body().get("email") or "").strip().lower()
    user = User.query.filter(func.lower(User.email) == email, User.is_active.is_(True)).first()
    # Always return the same message to avoid account enumeration.
    message = "If an active account exists, password reset instructions will be sent."
    if user:
        raw = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(raw.encode()).hexdigest()
        reset = PasswordReset(user_id=user.id, token_hash=token_hash,
                              expires_at=datetime.now(timezone.utc) + timedelta(minutes=current_app.config["RESET_TOKEN_TTL_MINUTES"]))
        db.session.add(reset)
        db.session.commit()
        url = f'{current_app.config["FRONTEND_URL"]}/reset-password?token={raw}'
        try:
            sent = send_reset_email(user.email, url)
        except Exception:
            sent = False
        if not sent and current_app.config.get("TESTING"):
            return jsonify(message=message, development_reset_token=raw)
    return jsonify(message=message)

@api.post("/auth/reset-password")
def reset_password():
    data = body()
    raw, password = data.get("token", ""), data.get("password", "")
    if len(password) < 10:
        return jsonify(error="Password must contain at least 10 characters"), 400
    token_hash = hashlib.sha256(raw.encode()).hexdigest()
    reset = PasswordReset.query.filter_by(token_hash=token_hash, used_at=None).first()
    now = datetime.now(timezone.utc)
    if not reset or reset.expires_at.replace(tzinfo=timezone.utc) < now:
        return jsonify(error="Reset link is invalid or expired"), 400
    user = User.query.get(reset.user_id)
    user.set_password(password)
    reset.used_at = now
    db.session.commit()
    return jsonify(message="Password updated successfully")

@api.get("/auth/me")
@jwt_required()
def me():
    user = current_user()
    if not user or not user.is_active:
        return jsonify(error="Account unavailable"), 401
    return jsonify(user=user.public())

@api.post("/auth/logout")
@jwt_required()
def logout():
    # Access tokens are short-lived. Client must discard token; production should add a token blocklist.
    return jsonify(message="Logged out. Discard the access token.")

@api.get("/dashboard")
@jwt_required()
def dashboard():
    user = current_user()
    if user.role == "admin":
        procedures = Procedure.query.count()
        return jsonify(role=user.role, users=User.query.count(), departments=Department.query.count(),
                       procedures=procedures,
                       pending=Procedure.query.filter_by(status="pending_review").count(),
                       approved=Procedure.query.filter_by(status="approved").count(),
                       assignments=Assignment.query.count(),
                       completed=Assignment.query.filter_by(status="completed").count())
    if user.role == "manager":
        q = Procedure.query.filter_by(department_id=user.department_id)
        return jsonify(role=user.role, procedures=q.count(),
                       drafts=q.filter_by(status="draft").count(),
                       pending=q.filter_by(status="pending_review").count(),
                       approved=q.filter_by(status="approved").count(),
                       assignments=Assignment.query.join(Procedure).filter(Procedure.department_id == user.department_id).count())
    assignments = Assignment.query.filter_by(employee_id=user.id).all()
    return jsonify(role=user.role, assigned=len(assignments),
                   completed=sum(1 for a in assignments if a.status == "completed"),
                   pending=sum(1 for a in assignments if a.status != "completed"))

@api.get("/departments")
@jwt_required()
def list_departments():
    user = current_user()
    rows = Department.query.order_by(Department.name).all()
    if user.role == "employee" and user.department_id:
        rows = [d for d in rows if d.id == user.department_id]
    return jsonify(departments=[{"id": d.id, "name": d.name, "description": d.description} for d in rows])

@api.post("/departments")
@roles_required("admin")
def create_department():
    data = body()
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify(error="Department name is required"), 400
    if Department.query.filter(func.lower(Department.name) == name.lower()).first():
        return jsonify(error="Department already exists"), 409
    d = Department(name=name, description=(data.get("description") or "").strip())
    db.session.add(d); db.session.flush()
    log_action(current_user(), "department.created", "department", d.id)
    db.session.commit()
    return jsonify(department={"id": d.id, "name": d.name, "description": d.description}), 201

@api.get("/users")
@roles_required("admin", "manager")
def list_users():
    actor = current_user()
    q = User.query
    if actor.role == "manager":
        q = q.filter(User.department_id == actor.department_id, User.role == "employee")
    return jsonify(users=[u.public() for u in q.order_by(User.name).all()])

@api.post("/users")
@roles_required("admin")
def create_user():
    data = body()
    name, email = (data.get("name") or "").strip(), (data.get("email") or "").strip().lower()
    password, role = data.get("password") or "", (data.get("role") or "").lower()
    department_id = data.get("department_id")
    if not name or not email or "@" not in email:
        return jsonify(error="Valid name and email are required"), 400
    if role not in {"manager", "employee"}:
        return jsonify(error="Admin can create Manager or Employee accounts only"), 400
    if len(password) < 10:
        return jsonify(error="Temporary password must contain at least 10 characters"), 400
    if User.query.filter(func.lower(User.email) == email).first():
        return jsonify(error="Email is already registered"), 409
    if department_id and not Department.query.get(department_id):
        return jsonify(error="Department not found"), 404
    if role == "manager" and not department_id:
        return jsonify(error="Manager must be assigned to a department"), 400
    u = User(name=name, email=email, role=role, department_id=department_id)
    u.set_password(password)
    db.session.add(u); db.session.flush()
    log_action(current_user(), "user.created", "user", u.id, {"role": role})
    db.session.commit()
    return jsonify(user=u.public()), 201

@api.patch("/users/<int:user_id>")
@roles_required("admin")
def update_user(user_id):
    u = User.query.get_or_404(user_id); data = body()
    if u.role == "admin":
        return jsonify(error="Admin account changes must be handled through secure administration"), 403
    if "name" in data: u.name = (data["name"] or "").strip()
    if "department_id" in data:
        dept = data["department_id"]
        if dept and not Department.query.get(dept): return jsonify(error="Department not found"), 404
        if u.role == "manager" and not dept: return jsonify(error="Manager needs a department"), 400
        u.department_id = dept
    if "is_active" in data: u.is_active = bool(data["is_active"])
    log_action(current_user(), "user.updated", "user", u.id)
    db.session.commit()
    return jsonify(user=u.public())

@api.get("/procedures")
@jwt_required()
def list_procedures():
    user = current_user()
    q = Procedure.query
    if user.role == "manager":
        q = q.filter_by(department_id=user.department_id)
    elif user.role == "employee":
        ids = [a.procedure_id for a in Assignment.query.filter_by(employee_id=user.id).all()]
        q = q.filter(Procedure.id.in_(ids), Procedure.status == "approved")
    status = request.args.get("status")
    if status: q = q.filter_by(status=status)
    search = request.args.get("q", "").strip()
    if search: q = q.filter(Procedure.title.ilike(f"%{search}%"))
    return jsonify(procedures=[p.public() for p in q.order_by(Procedure.updated_at.desc()).all()])

@api.post("/procedures")
@roles_required("admin", "manager")
def create_procedure():
    user, data = current_user(), body()
    title = (data.get("title") or "").strip()
    dept_id = data.get("department_id") or user.department_id
    if not title or not dept_id:
        return jsonify(error="Title and department are required"), 400
    if not Department.query.get(dept_id): return jsonify(error="Department not found"), 404
    if user.role == "manager" and not manager_department_check(user, dept_id):
        return jsonify(error="Managers can create procedures only in their department"), 403
    p = Procedure(title=title, category=data.get("category") or "General",
                  purpose=data.get("purpose") or "", scope=data.get("scope") or "",
                  responsibilities=data.get("responsibilities") or [],
                  materials=data.get("materials") or [], steps=data.get("steps") or [],
                  department_id=dept_id, created_by=user.id, status="draft")
    db.session.add(p); db.session.flush()
    log_action(user, "procedure.created", "procedure", p.id)
    db.session.commit()
    return jsonify(procedure=p.public()), 201

@api.get("/procedures/<int:procedure_id>")
@jwt_required()
def get_procedure(procedure_id):
    user = current_user(); p = Procedure.query.get_or_404(procedure_id)
    if user.role == "manager" and p.department_id != user.department_id: return jsonify(error="Forbidden"), 403
    if user.role == "employee":
        assigned = Assignment.query.filter_by(procedure_id=p.id, employee_id=user.id).first()
        if not assigned or p.status != "approved": return jsonify(error="Forbidden"), 403
    return jsonify(procedure=p.public())

@api.patch("/procedures/<int:procedure_id>")
@roles_required("admin", "manager")
def update_procedure(procedure_id):
    user, p, data = current_user(), Procedure.query.get_or_404(procedure_id), body()
    if user.role == "manager" and p.department_id != user.department_id: return jsonify(error="Forbidden"), 403
    if p.status == "approved" and user.role != "admin":
        return jsonify(error="Approved procedures must be revised through a new version workflow"), 409
    allowed = ["title", "category", "purpose", "scope", "responsibilities", "materials", "steps"]
    for key in allowed:
        if key in data: setattr(p, key, data[key])
    p.status = "draft"
    p.rejection_comment = None
    log_action(user, "procedure.updated", "procedure", p.id)
    db.session.commit()
    return jsonify(procedure=p.public())

@api.post("/procedures/<int:procedure_id>/submit")
@roles_required("manager")
def submit_procedure(procedure_id):
    user, p = current_user(), Procedure.query.get_or_404(procedure_id)
    if p.department_id != user.department_id: return jsonify(error="Forbidden"), 403
    if not p.title or not p.steps: return jsonify(error="Add at least one procedure step before submission"), 400
    p.status = "pending_review"; p.rejection_comment = None
    log_action(user, "procedure.submitted", "procedure", p.id)
    db.session.commit()
    return jsonify(procedure=p.public())

@api.post("/procedures/<int:procedure_id>/decision")
@roles_required("admin")
def decide_procedure(procedure_id):
    p, data, user = Procedure.query.get_or_404(procedure_id), body(), current_user()
    decision = data.get("decision")
    if p.status != "pending_review": return jsonify(error="Only procedures pending review can be decided"), 409
    if decision == "approve":
        p.status = "approved"; p.approved_by = user.id; p.rejection_comment = None
        version = ProcedureVersion(procedure_id=p.id, version_number=len(p.versions)+1,
                                   snapshot=p.public(), changed_by=user.id)
        db.session.add(version)
    elif decision == "reject":
        comment = (data.get("comment") or "").strip()
        if not comment: return jsonify(error="A rejection comment is required"), 400
        p.status = "rejected"; p.rejection_comment = comment
    else: return jsonify(error="Decision must be approve or reject"), 400
    log_action(user, f"procedure.{decision}d", "procedure", p.id)
    db.session.commit()
    return jsonify(procedure=p.public())

@api.post("/procedures/<int:procedure_id>/assign")
@roles_required("admin", "manager")
def assign_procedure(procedure_id):
    user, p, data = current_user(), Procedure.query.get_or_404(procedure_id), body()
    if user.role == "manager" and p.department_id != user.department_id: return jsonify(error="Forbidden"), 403
    if p.status != "approved": return jsonify(error="Only approved procedures can be assigned"), 409
    employee = User.query.get(data.get("employee_id"))
    if not employee or employee.role != "employee" or employee.department_id != p.department_id or not employee.is_active:
        return jsonify(error="Choose an active employee from the procedure department"), 400
    if Assignment.query.filter_by(procedure_id=p.id, employee_id=employee.id).first():
        return jsonify(error="Procedure is already assigned to this employee"), 409
    assignment = Assignment(procedure_id=p.id, employee_id=employee.id, assigned_by=user.id)
    db.session.add(assignment); db.session.flush()
    log_action(user, "procedure.assigned", "assignment", assignment.id, {"employee_id": employee.id})
    db.session.commit()
    return jsonify(assignment=assignment.public()), 201

@api.get("/assignments")
@jwt_required()
def list_assignments():
    user = current_user()
    q = Assignment.query
    if user.role == "employee": q = q.filter_by(employee_id=user.id)
    elif user.role == "manager": q = q.join(Procedure).filter(Procedure.department_id == user.department_id)
    return jsonify(assignments=[a.public() for a in q.order_by(Assignment.created_at.desc()).all()])

@api.post("/assignments/<int:assignment_id>/complete")
@roles_required("employee")
def complete_assignment(assignment_id):
    user, a = current_user(), Assignment.query.get_or_404(assignment_id)
    if a.employee_id != user.id: return jsonify(error="Forbidden"), 403
    a.status = "completed"; a.completed_at = datetime.now(timezone.utc)
    log_action(user, "assignment.completed", "assignment", a.id)
    db.session.commit()
    return jsonify(assignment=a.public())

@api.post("/ai/generate")
@roles_required("manager")
def ai_generate():
    user, data = current_user(), body()
    requirement = (data.get("requirement") or "").strip()
    if len(requirement) < 15: return jsonify(error="Describe the procedure in at least 15 characters"), 400
    dept = Department.query.get(user.department_id)
    try:
        result = generate_procedure(requirement, dept.name if dept else "Unknown")
        return jsonify(draft=result, message="AI generated a draft. Review and edit it before saving.")
    except RuntimeError as exc:
        msg = str(exc)
        return jsonify(error=msg, code="AI_NOT_CONFIGURED" if "AI_NOT_CONFIGURED" in msg else "AI_ERROR"), 503
    except Exception:
        current_app.logger.exception("AI generation failed")
        return jsonify(error="AI service is temporarily unavailable", code="AI_ERROR"), 502

@api.post("/ai/analyze")
@roles_required("manager")
def ai_analyze():
    user, data = current_user(), body()
    p = Procedure.query.get(data.get("procedure_id")) if data.get("procedure_id") else None
    if p and p.department_id != user.department_id: return jsonify(error="Forbidden"), 403
    content = p.public() if p else data.get("procedure")
    if not content: return jsonify(error="Provide procedure_id or procedure content"), 400
    try:
        result = analyze_procedure(content)
        if p:
            p.ai_analysis = result
            log_action(user, "procedure.ai_analyzed", "procedure", p.id)
            db.session.commit()
        return jsonify(analysis=result)
    except RuntimeError as exc:
        return jsonify(error=str(exc), code="AI_NOT_CONFIGURED" if "AI_NOT_CONFIGURED" in str(exc) else "AI_ERROR"), 503
    except Exception:
        current_app.logger.exception("AI analysis failed")
        return jsonify(error="AI service is temporarily unavailable", code="AI_ERROR"), 502

@api.get("/audit-logs")
@roles_required("admin")
def audit_logs():
    rows = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(200).all()
    return jsonify(logs=[{"id": x.id, "actor_id": x.actor_id, "action": x.action,
                          "entity_type": x.entity_type, "entity_id": x.entity_id,
                          "details": x.details, "created_at": x.created_at.isoformat()} for x in rows])
