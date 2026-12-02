import click
from flask.cli import with_appcontext
from .extensions import db
from .models import User

def register_commands(app):
    @app.cli.command("init-db")
    @with_appcontext
    def init_db():
        db.create_all()
        click.echo("Database tables created.")

    @app.cli.command("create-admin")
    @with_appcontext
    def create_admin():
        name = click.prompt("Admin name")
        email = click.prompt("Admin email").strip().lower()
        password = click.prompt("Admin password", hide_input=True, confirmation_prompt=True)
        if len(password) < 10:
            raise click.ClickException("Password must be at least 10 characters.")
        if User.query.filter_by(email=email).first():
            raise click.ClickException("An account with this email already exists.")
        user = User(name=name, email=email, role="admin")
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        click.echo(f"Admin account created for {email}.")
