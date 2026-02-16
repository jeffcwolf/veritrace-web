from apps.veritrace_web.app import create_app
from apps.veritrace_web.backend.auth.models import User

app = create_app()

with app.app_context():
    admin = User.query.filter_by(is_admin=True).first()
    if admin:
        print(f"Admin user found:")
        print(f"Username: {admin.username}")
        print(f"Email: {admin.email}")
        print(f"Created at: {admin.created_at}")
        print(f"Is admin: {admin.is_admin}")
    else:
        print("No admin user found in database")