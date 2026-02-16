from apps.veritrace_web.app import create_app
from apps.veritrace_web.extensions import db

app = create_app()

with app.app_context():
    try:
        # Try to create the database tables
        db.create_all()
        print("Successfully created database tables!")
    except Exception as e:
        print(f"Error creating database: {str(e)}")
        print(f"Database URI: {app.config['SQLALCHEMY_DATABASE_URI']}")