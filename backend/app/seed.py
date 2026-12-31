from .extensions import db
from .models import User, Department, Procedure, ProcedureVersion, Assignment


SAMPLE_PROCEDURES = [
    {
        "title": "New Software Engineer Onboarding",
        "category": "Engineering",
        "status": "approved",
        "department": "Engineering",
        "purpose": "Provide a standardized, secure process for onboarding new software engineers with hardware, MFA, and repository access.",
        "scope": "Applies to all newly hired engineers within the Engineering department.",
        "responsibilities": [
            "IT Team: Provision laptop and baseline credentials.",
            "Engineering Manager: Assign mentor and approve repository access.",
            "New Engineer: Complete security setup and smoke test.",
        ],
        "materials": ["Company laptop", "MFA authenticator app", "Git SSH key"],
        "steps": [
            {"title": "Laptop & Disk Encryption", "instruction": "Sign in with temporary credentials and verify FileVault or BitLocker encryption is enabled.", "expected_result": "Workstation is encrypted and active."},
            {"title": "Enable Multi-Factor Authentication", "instruction": "Configure MFA on the corporate identity provider and password manager.", "expected_result": "MFA is enforced on all logins."},
            {"title": "Repository Access & Smoke Test", "instruction": "Add SSH keys, clone the main service repo, and run the local test suite.", "expected_result": "Local tests pass without errors."},
        ],
    },
    {
        "title": "Production Incident Response & Triage",
        "category": "Reliability",
        "status": "approved",
        "department": "Engineering",
        "purpose": "Ensure rapid containment, clear communication, and root-cause follow-up during production outages.",
        "scope": "Applies to on-call engineers, engineering managers, and operations leads.",
        "responsibilities": [
            "On-Call Engineer: Acknowledge alerts within 5 minutes and lead mitigation.",
            "Engineering Manager: Coordinate stakeholder updates.",
        ],
        "materials": ["Monitoring dashboard", "Incident channel", "Runbook"],
        "steps": [
            {"title": "Acknowledge & Assess Severity", "instruction": "Acknowledge the alert and classify impact as SEV-1, SEV-2, or SEV-3.", "expected_result": "Incident severity and owner are announced."},
            {"title": "Mitigate User Impact", "instruction": "Roll back recent changes or fail over traffic to restore service health.", "expected_result": "Error rates and latency return to normal."},
            {"title": "Post-Incident Review", "instruction": "Document timeline, root cause, and preventive action items within 48 hours.", "expected_result": "Action items are tracked to completion."},
        ],
    },
    {
        "title": "Automated Daily Database Backup Verification",
        "category": "Infrastructure",
        "status": "pending_review",
        "department": "Engineering",
        "purpose": "Verify that automated backups are complete, encrypted, and restorable before an actual emergency.",
        "scope": "Applies to all production relational databases managed by Engineering.",
        "responsibilities": [
            "Platform Engineer: Run weekly restore drills.",
            "Engineering Manager: Review verification logs.",
        ],
        "materials": ["Backup console", "Staging database instance"],
        "steps": [
            {"title": "Check Backup Completion", "instruction": "Confirm the nightly snapshot completed with zero warnings and valid checksum.", "expected_result": "Snapshot status is healthy."},
            {"title": "Perform Staging Restore", "instruction": "Restore the latest snapshot to an isolated staging instance and run row-count sanity checks.", "expected_result": "Staging DB boots and queries match expected counts."},
        ],
    },
    {
        "title": "Customer Data Export & Privacy Fulfillment",
        "category": "Compliance",
        "status": "pending_review",
        "department": "Operations",
        "purpose": "Process verified customer data export or deletion requests accurately within SLA timelines.",
        "scope": "Applies to Operations and Support specialists handling privacy requests.",
        "responsibilities": [
            "Operations Specialist: Verify requester identity and generate export.",
            "Manager: Audit completion before closing ticket.",
        ],
        "materials": ["Support ticketing system", "Admin export tool"],
        "steps": [
            {"title": "Verify Requester Identity", "instruction": "Confirm the request originates from the verified account email.", "expected_result": "Identity verification is logged."},
            {"title": "Generate & Deliver Archive", "instruction": "Run the export job and share the encrypted download link with the customer.", "expected_result": "Customer receives archive within 72 hours."},
        ],
    },
    {
        "title": "Quarterly Access & Permission Audit",
        "category": "Security",
        "status": "draft",
        "department": "Engineering",
        "purpose": "Review user roles across internal tools and revoke stale or excess permissions.",
        "scope": "Applies to all departments and production systems.",
        "responsibilities": [
            "Department Manager: Review team member access lists.",
            "Admin: Revoke unused accounts.",
        ],
        "materials": ["User directory", "Access audit checklist"],
        "steps": [
            {"title": "Export Active Users", "instruction": "Export current user list and role assignments across core systems.", "expected_result": "Complete roster exported."},
            {"title": "Revoke Stale Access", "instruction": "Disable accounts for departed staff and downgrade unused admin roles.", "expected_result": "Least-privilege access confirmed."},
        ],
    },
]


def seed_demo_data():
    depts = {}
    for name, desc in [
        ("Engineering", "Engineering Department"),
        ("Operations", "Operations & Support Department"),
        ("Human Resources", "People & HR Department"),
    ]:
        d = Department.query.filter_by(name=name).first()
        if not d:
            d = Department(name=name, description=desc)
            db.session.add(d)
            db.session.flush()
        depts[name] = d

    eng_id = depts["Engineering"].id

    admin = User.query.filter_by(email="admin@procura.local").first()
    if not admin:
        admin = User(name="Admin User", email="admin@procura.local", role="admin")
        admin.set_password("AdminPass123!")
        db.session.add(admin)
        db.session.flush()

    manager = User.query.filter_by(email="manager@procura.local").first()
    if not manager:
        manager = User(name="Manager User", email="manager@procura.local", role="manager", department_id=eng_id)
        manager.set_password("ManagerPass123!")
        db.session.add(manager)
        db.session.flush()

    employee = User.query.filter_by(email="employee@procura.local").first()
    if not employee:
        employee = User(name="Employee User", email="employee@procura.local", role="employee", department_id=eng_id)
        employee.set_password("EmployeePass123!")
        db.session.add(employee)
        db.session.flush()

    existing_titles = {p.title for p in Procedure.query.all()}
    for item in SAMPLE_PROCEDURES:
        if item["title"] in existing_titles:
            continue
        dept_id = depts[item["department"]].id
        proc = Procedure(
            title=item["title"],
            category=item["category"],
            purpose=item["purpose"],
            scope=item["scope"],
            responsibilities=item["responsibilities"],
            materials=item["materials"],
            steps=item["steps"],
            status=item["status"],
            department_id=dept_id,
            created_by=manager.id,
            approved_by=admin.id if item["status"] == "approved" else None,
        )
        db.session.add(proc)
        db.session.flush()
        if item["status"] == "approved":
            db.session.add(ProcedureVersion(procedure_id=proc.id, version_number=1, snapshot=proc.public(), changed_by=admin.id))
            if dept_id == eng_id and not Assignment.query.filter_by(procedure_id=proc.id, employee_id=employee.id).first():
                db.session.add(Assignment(procedure_id=proc.id, employee_id=employee.id, assigned_by=manager.id))

    db.session.commit()
