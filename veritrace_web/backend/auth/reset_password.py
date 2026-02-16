#!/usr/bin/env python3
import os
import sys
import sqlite3
import secrets
import string
import logging
import getpass
from pathlib import Path
from werkzeug.security import generate_password_hash
from datetime import datetime

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("password_reset.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger("password_reset")

def generate_strong_password(length=16):
    """Generate a strong random password"""
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*()-_=+"
    return ''.join(secrets.choice(alphabet) for _ in range(length))

def get_environment():
    """Detect the environment (development, production)"""
    env = os.environ.get('FLASK_CONFIG', 'development')
    if env not in ['development', 'production', 'testing']:
        logger.warning(f"Unknown environment '{env}', defaulting to development")
        env = 'development'
    return env

def get_db_path(env, custom_path=None):
    """Get the correct database path based on environment"""
    if custom_path:
        return custom_path
        
    # Determine base directory - similar to logic in config.py
    in_docker = os.path.exists('/.dockerenv')
    
    if in_docker:
        base_dir = Path('/app')
    else:
        base_dir = Path(__file__).resolve().parent.parent  # Go up one level to project root
        
    instance_dir = base_dir / 'instance'
    
    # Select the appropriate database filename
    if env == 'production':
        db_name = 'users_prod.db'
    elif env == 'testing':
        db_name = 'users_test.db'
    else:  # development
        db_name = 'users_dev.db'
    
    return instance_dir / db_name

def main():
    # Parse command line arguments
    if len(sys.argv) < 2:
        print("Usage: python reset_password.py <username> [database_path] [environment]")
        print("       database_path is optional, will use standard path if not provided")
        print("       environment is optional (development/production), defaults to development")
        sys.exit(1)

    username = sys.argv[1]
    
    # Get the database path
    custom_db_path = sys.argv[2] if len(sys.argv) > 2 else None
    
    # Get environment
    env = sys.argv[3] if len(sys.argv) > 3 else get_environment()
    
    # Determine the correct database path based on environment
    db_path = get_db_path(env, custom_db_path)
    
    logger.info(f"Resetting password for user '{username}' in {env} environment")
    logger.info(f"Using database at: {db_path}")
    
    # Confirm action
    if custom_db_path:
        confirm = input(f"WARNING: You are about to reset the password for '{username}' in a custom database at {db_path}.\nAre you sure? (y/n): ")
    else:
        confirm = input(f"WARNING: You are about to reset the password for '{username}' in the {env} database.\nAre you sure? (y/n): ")
        
    if confirm.lower() != 'y':
        logger.info("Password reset cancelled")
        print("Operation cancelled")
        sys.exit(0)

    # Check if database file exists
    if not os.path.exists(db_path):
        logger.error(f"Database file not found at {db_path}")
        print(f"Error: Database file not found at {db_path}")
        sys.exit(1)

    # Connect to the database
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # Verify the user table exists
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='user';")
    if not cursor.fetchone():
        logger.error("User table not found in database")
        print("Error: User table not found. Looking for alternative tables...")
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
        tables = cursor.fetchall()
        print(f"Available tables: {[t[0] for t in tables]}")
        sys.exit(1)

    # Check if the user exists
    cursor.execute("SELECT id, username, email FROM user WHERE username = ?;", (username,))
    user = cursor.fetchone()

    if not user:
        logger.error(f"User '{username}' not found in database")
        print(f"Error: User '{username}' not found")
        cursor.execute("SELECT id, username FROM user LIMIT 10;")
        users = cursor.fetchall()
        print(f"Available users: {[u[1] for u in users]}")
        sys.exit(1)
    
    user_id, username, email = user
    print(f"Found user: {username} ({email})")
    
    # Get or generate new password
    use_generated = input("Do you want to generate a strong random password? (y/n): ").lower() == 'y'
    
    if use_generated:
        new_password = generate_strong_password()
        print(f"Generated password: {new_password}")
    else:
        # Prompt for password without echo
        while True:
            new_password = getpass.getpass("Enter new password: ")
            if len(new_password) < 8:
                print("Password must be at least 8 characters long")
                continue
                
            confirm_password = getpass.getpass("Confirm new password: ")
            if new_password != confirm_password:
                print("Passwords do not match. Try again.")
                continue
            break

    # Generate new password hash
    password_hash = generate_password_hash(new_password)

    # Update the password
    cursor.execute("UPDATE user SET password_hash = ? WHERE username = ?;", 
                (password_hash, username))
    conn.commit()

    # Add audit log entry
    timestamp = datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')
    logger.info(f"Password reset for user ID {user_id} ({username}) completed successfully")
    
    print(f"Password for user '{username}' has been reset successfully")
    if use_generated:
        print(f"New password: {new_password}")
    print("Please ensure this password is changed after first login!")

    conn.close()

if __name__ == "__main__":
    main()