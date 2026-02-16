import os
import secrets
from pathlib import Path

# Determine if we're running in Docker
IN_DOCKER = os.path.exists('/.dockerenv')

# Load environment variables from .env file if python-dotenv is available
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# Base directory is different in Docker vs local development
if IN_DOCKER:
    # In Docker container, the app is mounted at /app
    BASE_DIR = Path('/app')
    INSTANCE_DIR = BASE_DIR / 'instance'
else:
    # In local development, use relative paths
    BASE_DIR = Path(__file__).resolve().parent.parent  # Go up one level to project root
    INSTANCE_DIR = BASE_DIR / 'instance'

# Ensure instance directory exists
INSTANCE_DIR.mkdir(parents=True, exist_ok=True)

class Config:
    """Base configuration."""
    
    # Flask Settings
    SECRET_KEY = os.environ.get('SECRET_KEY') or secrets.token_hex(32)
    DEBUG = False
    TESTING = False
    
    # SQLite Database Settings - Instance directory at project root
    DB_NAME = 'users.db'
    DB_PATH = INSTANCE_DIR / DB_NAME
    SQLALCHEMY_DATABASE_URI = f'sqlite:///{DB_PATH}'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    
    # Log the database path for debugging
    @classmethod
    def init_app(cls, app):
        app.logger.info(f"Using database: {cls.SQLALCHEMY_DATABASE_URI}")
    
    # MongoDB Settings
    MONGODB_URI = os.environ.get('MONGODB_URI') or 'mongodb://localhost:27017/'
    MONGODB_DB = 'veritrace'
    
    # Elasticsearch Settings
    if IN_DOCKER:
        ELASTICSEARCH_URI = os.environ.get('ELASTICSEARCH_URI') or 'http://elasticsearch:9200'
    else:
        ELASTICSEARCH_URI = os.environ.get('ELASTICSEARCH_URI') or 'http://localhost:9200'
    
    # File Upload Settings
    UPLOAD_FOLDER = BASE_DIR / 'uploads'
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16MB max file size
    
    # Security Settings
    SESSION_COOKIE_SECURE = True
    REMEMBER_COOKIE_SECURE = True
    SESSION_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_HTTPONLY = True
    
    # API Settings
    API_RATE_LIMIT = '100 per minute'

class DevelopmentConfig(Config):
    """Development configuration."""
    DEBUG = True
    DB_NAME = 'users_dev.db'
    DB_PATH = INSTANCE_DIR / DB_NAME
    SQLALCHEMY_DATABASE_URI = f'sqlite:///{DB_PATH}'
    SESSION_COOKIE_SECURE = False
    REMEMBER_COOKIE_SECURE = False
    
class TestingConfig(Config):
    """Testing configuration."""
    TESTING = True
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    WTF_CSRF_ENABLED = False
    
class ProductionConfig(Config):
    """Production configuration."""
    # Production database settings
    DB_NAME = 'users_prod.db'
    DB_PATH = INSTANCE_DIR / DB_NAME
    
    # Override with DATABASE_URL if provided (for future PostgreSQL/MySQL support)
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or f'sqlite:///{DB_PATH}'
    
    # Use environment variable for secret key with strong fallback
    SECRET_KEY = os.environ.get('SECRET_KEY') or os.environ.get('FLASK_SECRET_KEY') or secrets.token_hex(32)
    
    # Production security settings
    SESSION_COOKIE_SECURE = True
    REMEMBER_COOKIE_SECURE = True

# Dictionary to easily access different configs
config = {
    'development': DevelopmentConfig,
    'testing': TestingConfig,
    'production': ProductionConfig,
    'default': DevelopmentConfig
}

# Function to get current config based on environment
def get_config():
    flask_config = os.environ.get('FLASK_CONFIG', 'default')
    return config.get(flask_config, config['default'])