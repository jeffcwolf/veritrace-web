#!/usr/bin/env python3
"""
Script to create an admin user for the Veritrace application.
Usage: python create_admin_user.py --email user@example.com --password mypassword [--username myusername]
"""

import argparse
import sys
import os
from datetime import datetime

# Add the parent directory to the path so we can import from veritrace_web
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

from veritrace_web import create_app
from veritrace_web.extensions import db
from veritrace_web.backend.auth.models import User

def create_admin_user(email, password, username=None):
    """Create an admin user with the given email and password."""
    
    # Create Flask app context
    app = create_app()
    
    with app.app_context():
        # Check if user already exists
        existing_user = User.query.filter_by(email=email).first()
        if existing_user:
            print(f"❌ User with email '{email}' already exists!")
            return False
            
        # If no username provided, use 'admin'
        if not username:
            username = 'admin'
            
        # Check if username already exists
        existing_username = User.query.filter_by(username=username).first()
        if existing_username:
            print(f"❌ Username '{username}' already exists!")
            print(f"💡 Try specifying a different username with --username")
            return False
        
        try:
            # Create new admin user
            user = User(
                username=username,
                email=email,
                is_admin=True,  # Make this user an admin
                created_at=datetime.utcnow()
            )
            user.set_password(password)
            
            # Save to database
            db.session.add(user)
            db.session.commit()
            
            print(f"✅ Admin user created successfully!")
            print(f"   Email: {email}")
            print(f"   Username: {username}")
            print(f"   Admin: Yes")
            print(f"   Created: {user.created_at}")
            
            return True
            
        except Exception as e:
            db.session.rollback()
            print(f"❌ Error creating user: {str(e)}")
            return False

def main():
    parser = argparse.ArgumentParser(description='Create an admin user for Veritrace')
    parser.add_argument('--email', required=True, help='Email address for the user')
    parser.add_argument('--password', required=True, help='Password for the user')
    parser.add_argument('--username', help='Username (defaults to admin')
    
    args = parser.parse_args()
    
    print("🔧 Creating admin user...")
    success = create_admin_user(args.email, args.password, args.username)
    
    if success:
        print("🎉 User creation completed successfully!")
        print(f"💻 You can now log in with:")
        print(f"   Email: {args.email}")
        print(f"   Password: {args.password}")
    else:
        print("💥 User creation failed!")
        sys.exit(1)

if __name__ == '__main__':
    main()