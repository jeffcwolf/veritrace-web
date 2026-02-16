from pathlib import Path
import os
import re
import socket
import logging

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Debug environment variables
logger.info("=== Elasticsearch Environment Variables ===")
for key in os.environ:
    if 'ELASTIC' in key:
        value = '****' if 'PASSWORD' in key else os.environ[key]
        logger.info(f"{key}: {value}")

# Determine if we're in production
hostname = socket.gethostname()

# Determine the environment
def is_production_server():
    """Check if we're running on the production server"""
    # Method 1: Check FLASK_CONFIG (only if explicitly set to production)
    flask_config = os.environ.get('FLASK_CONFIG', '').lower()
    if flask_config == 'production':
        logger.info("Environment detected as PRODUCTION via FLASK_CONFIG")
        return True
        
    # Method 2: Check for the existence of a production marker file
    if os.path.exists('/etc/veritrace/production'):
        logger.info("Environment detected as PRODUCTION via marker file")
        return True
    
    # Method 3: Check hostname
    hostname = socket.gethostname()
    try:
        if hostname == 'veritrace-db' or '193.190.80.59' in socket.gethostbyname_ex(hostname)[2]:
            logger.info("Environment detected as PRODUCTION via hostname/IP")
            return True
    except Exception as e:
        logger.warning(f"Error checking hostname/IP: {e}")
    
    # Method 4: Check for Docker + VERITRACE_ENV
    if os.path.exists('/.dockerenv'):
        if os.environ.get('VERITRACE_ENV', '').lower() == 'production':
            logger.info("Environment detected as PRODUCTION via Docker + VERITRACE_ENV")
            return True
    
    # Default to development environment
    logger.info("Environment detected as DEVELOPMENT (default)")
    return False

# Set environment-specific configuration
IS_PRODUCTION = is_production_server()
ENV_NAME = "production" if IS_PRODUCTION else "development"

# Log which environment we detected
logging.info(f"Detected environment: {ENV_NAME}")

# MongoDB Configuration
MONGODB_URI = "mongodb://localhost:27017/"
MONGODB_DB_NAME = "veritrace"
MONGODB_COLLECTION = "veritrace_records"

# Pre-generated stats storage location
EXPLORE_STATS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'explore', 'stats')
os.makedirs(EXPLORE_STATS_DIR, exist_ok=True)

# Elasticsearch configuration

def parse_elasticsearch_uri(uri):
    """Parse Elasticsearch URI safely, handling with or without authentication"""
    if not uri:
        return None
    
    try:
        # Pattern for URIs with authentication
        auth_pattern = r"(https?://)([^:@]+):([^@]+)@([^:]+):(\d+)"
        # Pattern for URIs without authentication
        no_auth_pattern = r"(https?://)([^:]+):(\d+)"
        
        # Try auth pattern first
        match = re.match(auth_pattern, uri)
        if match:
            scheme = match.group(1).rstrip("://")
            username = match.group(2)
            password = match.group(3)
            host = match.group(4)
            port = int(match.group(5))
            
            return {
                'scheme': scheme,
                'host': host,
                'port': port,
                'username': username,
                'password': password
            }
        
        # Try no-auth pattern
        match = re.match(no_auth_pattern, uri)
        if match:
            scheme = match.group(1).rstrip("://")
            host = match.group(2)
            port = int(match.group(3))
            
            return {
                'scheme': scheme,
                'host': host,
                'port': port
            }
        
        logger.warning("URI doesn't match expected format: http(s)://[username:password@]host:port")
        return None
    except Exception as e:
        logger.error(f"Error parsing Elasticsearch URI: {str(e)}")
        return None
    
    
# Environment-specific Elasticsearch configuration
if IS_PRODUCTION:
    # Production: Use environment variables from .env.prod
    logger.info("Using production configuration with environment variables")
    ES_CONFIG_BASE = {
        'index': os.environ.get('ELASTICSEARCH_INDEX', 'veritrace_match_index_test_100'),
        'basic_index': os.environ.get('ELASTICSEARCH_BASIC_INDEX', 'test_100'),
        'timeout': 60, 'socket_timeout': 60, 'request_timeout': 60,
        'max_retries': 5, 'retry_on_timeout': True, 'scroll_timeout': '2m',
        'scroll_size': 500, 'max_result_window': 10000,
        'circuit_breaker_enabled': True, 'circuit_breaker_max_errors': 5,
        'circuit_breaker_reset_time': 300
    }
    
    # Production Elasticsearch connection settings
    ES_CONFIG = {
        **ES_CONFIG_BASE,
        'host': os.environ.get('ELASTICSEARCH_HOST', 'elasticsearch'),
        'port': int(os.environ.get('ELASTICSEARCH_PORT', 9200)),
        'scheme': os.environ.get('ELASTICSEARCH_SCHEME', 'http'),
        'username': os.environ.get('ELASTICSEARCH_USERNAME', 'elastic'),
        'password': os.environ.get('ELASTICSEARCH_PASSWORD', ''),
        'verify_certs': os.environ.get('ELASTICSEARCH_VERIFY_CERTS', 'false').lower() == 'true',
    }
    logging.info(f"Using production Elasticsearch at {ES_CONFIG['scheme']}://{ES_CONFIG['host']}:{ES_CONFIG['port']} with authentication")
    
else:
    # Development: Use hardcoded values (ignore environment variables)  
    logger.info("Using development configuration with hardcoded values")
    ES_CONFIG_BASE = {
        'index': 'veritrace_match_index_test_100',
        'basic_index': 'veritrace_basic_search',
        'timeout': 60, 'socket_timeout': 60, 'request_timeout': 60,
        'max_retries': 5, 'retry_on_timeout': True, 'scroll_timeout': '2m',
        'scroll_size': 500, 'max_result_window': 10000,
        'circuit_breaker_enabled': True, 'circuit_breaker_max_errors': 5,
        'circuit_breaker_reset_time': 300
    }
    
    # Development Elasticsearch connection settings
    ES_CONFIG = {
        **ES_CONFIG_BASE,
        'host': 'elasticsearch',  # Docker service name in development
        'port': 9200,
        'scheme': 'http',
    }
    logging.info(f"Using development Elasticsearch at {ES_CONFIG['scheme']}://{ES_CONFIG['host']}:{ES_CONFIG['port']} without authentication")

# Parse ELASTICSEARCH_URI if it exists (has priority over individual env vars)
es_uri = os.environ.get('ELASTICSEARCH_URI')
if es_uri:
    logger.info(f"Found ELASTICSEARCH_URI, parsing...")
    uri_parts = parse_elasticsearch_uri(es_uri)
    if uri_parts:
        # Update the ES_CONFIG with the parsed URI values
        ES_CONFIG.update(uri_parts)
        logger.info(f"Updated ES_CONFIG with values from ELASTICSEARCH_URI")
    else:
        logger.warning("Could not parse ELASTICSEARCH_URI correctly")

# Check for ELASTIC_PASSWORD as well (some Docker setups use this name)
if ('password' not in ES_CONFIG or not ES_CONFIG.get('password')) and os.environ.get('ELASTIC_PASSWORD'):
    ES_CONFIG['password'] = os.environ.get('ELASTIC_PASSWORD')
    if 'username' not in ES_CONFIG or not ES_CONFIG.get('username'):
        ES_CONFIG['username'] = 'elastic'  # Default username
    logger.info(f"Using password from ELASTIC_PASSWORD with username: {ES_CONFIG.get('username')}")

# Always use 'elasticsearch' as the hostname within Docker
if os.path.exists('/.dockerenv') and ES_CONFIG.get('host') == 'localhost':
    logger.info("Detected Docker environment, changing host from 'localhost' to 'elasticsearch'")
    ES_CONFIG['host'] = 'elasticsearch'

# Log final configuration (without password)
safe_config = {k: v for k, v in ES_CONFIG.items() if k != 'password'}
logger.info(f"Final Elasticsearch configuration: {safe_config}")
logger.info(f"Authentication configured: {'Yes' if 'username' in ES_CONFIG and ES_CONFIG.get('username') and 'password' in ES_CONFIG and ES_CONFIG.get('password') else 'No'}")

# Cache configuration optimized for large index
CACHE_CONFIG = {
    # Smaller caches to avoid memory pressure
    'search_cache_size': 50,       # Reduced from 100
    'search_cache_ttl': 180,       # 3 minutes instead of 5
    'document_cache_size': 30,     # Smaller document cache
    'document_cache_ttl': 300,     # 5 minutes
    'stats_cache_ttl': 1800        # 30 minutes
}

# Search configuration optimized for large index
SEARCH_CONFIG = {
    'results_per_page': 10,        # Reduced from 20
    'max_pages': 100,              # Maximum pagination depth
    'max_proximity_distance': 30,  # Reduced from 50
    'highlight_tags': {
        'pre_tag': '<span class="highlight">',
        'post_tag': '</span>'
    },
    # Fragment size reduced to improve highlight performance
    'highlight_fragment_size': 150,  # Reduced from 200
    'highlight_fragments': 2,        # Reduced from 3
    
    # Field selection for large documents
    'default_fields': [
        "filename", "path", "titles", "authors", 
        "date", "languages", "stats"
    ],
    
    # Configure search preference for shard allocation
    'search_preference': '_local',  # Prefer local shards to reduce network traffic
    
    # Progressive loading settings
    'enable_progressive_loading': True,
    'initial_batch_size': 10
}

# Vector embedding model configuration
EMBEDDING_MODELS = {
    "default": "intfloat/multilingual-e5-large",  # Set your preferred default model
    "labse": 768,
    "intfloat/multilingual-e5-large": 1024,
    "xlm-roberta-large": 1024
}

# Helper function to normalize model names for field names
def normalize_model_name_for_field(model_name):
    """Normalize model name for consistent field naming"""
    return model_name.replace('/', '_').lower()

# Helper function to get vector field name
def get_vector_field_name(model_name):
    """Get the standardized vector field name for a model"""
    normalized_name = normalize_model_name_for_field(model_name)
    return f"vector_{normalized_name}"

# Vector fields configuration
# you cannot remove this now, but after refactoring, this should just
# be in the match_config.py file - there is a copy there now

VECTOR_FIELDS = {
    "default": get_vector_field_name(EMBEDDING_MODELS["default"]),
    "available": [
        get_vector_field_name("default"),
        get_vector_field_name("intfloat/multilingual-e5-large"),
        get_vector_field_name("labse"),
        get_vector_field_name("xlm-roberta-large")
    ],
    "dimensions": {
        get_vector_field_name("default"): 768,
        get_vector_field_name("intfloat/multilingual-e5-large"): 1024,
        get_vector_field_name("labse"): 768, 
        get_vector_field_name("xlm-roberta-large"): 1024
    }
}

# API configuration
API_CONFIG = {
    'host': '127.0.0.1',
    'port': 5001,
    'debug': True
}

def setup_logging():
    logging.getLogger().handlers.clear()
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    return logging.getLogger(__name__)

# File paths
BASE_DIR = Path(__file__).resolve().parent.parent.parent
STATIC_DIR = BASE_DIR / 'frontend' / 'static'
TEMPLATE_DIR = BASE_DIR / 'frontend' / 'templates'

# Document viewer configuration
DOCUMENT_CONFIG = {
    'supported_formats': ['txt', 'md', 'html'],
    'max_file_size': 10 * 1024 * 1024  # 10MB
}

logger = setup_logging()