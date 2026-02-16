import click
from flask.cli import with_appcontext
from veritrace_web.backend.auth.models import User
from veritrace_web.extensions import db  # Import db from extensions

@click.command('create-admin')
@click.argument('username')
@click.argument('email')
@click.argument('password')
@with_appcontext
def create_admin(username, email, password):
    """Create an admin user."""
    try:
        # Check if admin already exists
        if User.query.filter_by(is_admin=True).first():
            click.echo('Error: An admin user already exists')
            return
        
        # Check if email is already registered
        if User.query.filter_by(email=email).first():
            click.echo('Error: Email already registered')
            return
        
        # Create new admin user
        user = User(username=username, email=email, is_admin=True)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        click.echo(f'Success: Admin user {username} created successfully')
        
    except Exception as e:
        click.echo(f'Error: Failed to create admin user - {str(e)}')
        db.session.rollback() 