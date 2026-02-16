from apps.veritrace_web.app import create_app
from apps.veritrace_web.extensions import db
from apps.veritrace_web.backend.auth.models import User

app = create_app()

with app.app_context():
    # Check if users table exists and is empty
    users = User.query.all()
    print(f"Number of users in database: {len(users)}") 