import os, smtplib
from email.message import EmailMessage

def send_reset_email(to_email, reset_url):
    host = os.getenv("MAIL_SERVER")
    username = os.getenv("MAIL_USERNAME")
    password = os.getenv("MAIL_PASSWORD")
    sender = os.getenv("MAIL_DEFAULT_SENDER") or username
    if not all([host, username, password, sender]):
        return False
    msg = EmailMessage()
    msg["Subject"] = "Procura AI password reset"
    msg["From"] = sender
    msg["To"] = to_email
    msg.set_content(f"Use this link to reset your password. It expires soon:\n{reset_url}\nIf you did not request this, ignore this email.")
    port = int(os.getenv("MAIL_PORT", "587"))
    with smtplib.SMTP(host, port, timeout=15) as server:
        if os.getenv("MAIL_USE_TLS", "true").lower() == "true":
            server.starttls()
        server.login(username, password)
        server.send_message(msg)
    return True
