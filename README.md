# Procura AI — Procedure Management System

A full-stack starter/MVP for company SOP and procedure management.

## Stack
- Frontend: React + Vite
- Backend: Flask + Flask-SQLAlchemy + Flask-JWT-Extended
- Database: MySQL (PyMySQL)
- AI: Google Gemini API (optional; configured through `GEMINI_API_KEY`)
- Tests: pytest

## Roles
- **Admin**: manages users/departments, reviews and approves procedures, monitors company activity.
- **Manager**: creates procedures, uses AI generation/analysis, submits for approval, assigns approved procedures.
- **Employee**: views assigned procedures, completes steps, reports issues.

This starter is configured for **one company/organization**. It intentionally has no public registration. Create the first Admin using the CLI, then Admin creates Manager/Employee accounts.

## 1. Requirements
- Python 3.11+
- Node.js 20+
- MySQL 8+

## 2. Backend setup
```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env   # Windows
# cp .env.example .env   # macOS/Linux
```

Edit `backend/.env`:
- `DATABASE_URL=mysql+pymysql://root:YOUR_PASSWORD@localhost:3306/procura_ai`
- `JWT_SECRET_KEY`: replace with a long random secret.
- `GEMINI_API_KEY`: optional, for AI features.
- SMTP settings: optional, for password-reset email delivery.

Create the MySQL database:
```sql
CREATE DATABASE procura_ai CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

Initialize tables and create the first Admin:
```bash
flask --app run.py init-db
flask --app run.py create-admin
```

Run API:
```bash
python run.py
```
API runs at `http://localhost:5000`. Health endpoint: `/api/health`.

**Initial admin setup:** CLI prompts for name, email and password. Never expose this command as a public endpoint.

## 3. Frontend setup
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

Vite proxies `/api` requests to Flask. The frontend stores the short-lived access token in memory for this starter; refresh requires login again. For production, move authentication to secure HttpOnly cookies with CSRF protection and HTTPS.

## 4. AI behavior
AI is used for:
- Generating structured SOP drafts from a manager's requirements.
- Analyzing procedure content for missing/unclear steps, risks and improvement suggestions.

AI output is **always a draft/suggestion**. It is never automatically approved or published. If no Gemini key is configured, the API returns a clear `AI_NOT_CONFIGURED` error and the rest of the application remains usable.

## 5. Important workflow
1. Admin signs in and creates departments.
2. Admin creates Manager and Employee accounts and assigns departments.
3. Manager creates a procedure manually or generates a draft with AI.
4. Manager edits and submits it for review.
5. Admin approves or rejects with feedback.
6. Manager assigns approved procedures to employees.
7. Employee checks off procedure steps and submits completion.
8. Admin/Manager monitor progress and audit history.

## 6. Tests
```bash
cd backend
pytest
```
Tests use SQLite in-memory and do not require MySQL.

## 7. Production hardening before deployment
- Use HTTPS and secure HttpOnly cookie authentication with CSRF protection.
- Configure a real SMTP provider and verify password reset delivery.
- Add rate limiting, account lockout, email verification and password policy.
- Use managed secrets, backups, migrations (Alembic), structured logging and monitoring.
- Review AI prompts and generated content for your industry; require human approval.
- Add malware scanning and file-size/type limits before enabling document uploads.
- Configure CORS to exact production origins.
- Conduct security and permission tests before real company use.
