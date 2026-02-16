#!/usr/bin/env python3
# test_elasticsearch_client.py - Verify ElasticsearchClient in current environment

import os
import sys
import logging

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Add path to your project if needed
sys.path.insert(0, '/home/ubuntu/veritrace-web')

# Import your backend config and ElasticsearchClient
try:
    from veritrace_web.backend.backend_config import ES_CONFIG, logger as config_logger
    from veritrace_web.backend.es_client import ElasticsearchClient
    import elasticsearch
except ImportError as e:
    logger.error(f"Import error: {e}")
    logger.error("Make sure you're running this script from the correct directory or adjust sys.path")
    sys.exit(1)

def test_es_config():
    """Test ES_CONFIG values from backend_config.py"""
    logger.info("=== ES_CONFIG from backend_config.py ===")
    
    # Print all non-sensitive ES_CONFIG values
    for key, value in ES_CONFIG.items():
        if key not in ('password'):
            logger.info(f"{key}: {value}")
    
    # Check if authentication is configured
    has_auth = 'username' in ES_CONFIG and 'password' in ES_CONFIG and ES_CONFIG.get('username')
    logger.info(f"Authentication configured: {has_auth}")
    
    return has_auth

def test_elasticsearch_module_version():
    """Check the Elasticsearch module version"""
    logger.info(f"Elasticsearch module version: {elasticsearch.__version__}")
    logger.info(f"Elasticsearch module path: {elasticsearch.__file__}")

def test_elasticsearch_client():
    """Test ElasticsearchClient initialization and connection"""
    logger.info("\n=== Testing ElasticsearchClient ===")
    
    try:
        # Initialize client
        logger.info("Initializing ElasticsearchClient...")
        client = ElasticsearchClient()
        
        # Check ping
        logger.info("Testing ping...")
        ping_result = client.ping()
        logger.info(f"Ping result: {ping_result}")
        
        if not ping_result:
            logger.error("Ping failed. Elasticsearch may be unreachable or authentication failed.")
            return False
        
        # Get system info
        logger.info("Getting system info...")
        system_info = client.get_system_info()
        
        # Print relevant parts
        logger.info(f"Elasticsearch version: {system_info['elasticsearch']['version']}")
        logger.info(f"Cluster name: {system_info['elasticsearch']['cluster_name']}")
        logger.info(f"Index name: {system_info['index']['name']}")
        logger.info(f"Connection info: {system_info['configuration']}")
        
        # Try a basic search
        logger.info("\nTesting basic search...")
        query = {"query": {"match_all": {}}, "size": 1}
        search_result = client.search(query)
        
        # Check if search returned results
        if search_result and 'hits' in search_result and 'hits' in search_result['hits']:
            hits = search_result['hits']['hits']
            total = search_result['hits']['total']['value'] if 'total' in search_result['hits'] else 0
            logger.info(f"Search returned {total} total hits")
            
            if hits:
                logger.info(f"First document ID: {hits[0]['_id']}")
                return True
            else:
                logger.warning("Search returned no documents")
                return False
        else:
            logger.warning("Unexpected search result format")
            logger.info(f"Search result: {search_result}")
            return False
            
    except Exception as e:
        logger.error(f"Error testing ElasticsearchClient: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())
        return False

def test_environment_variables():
    """Test environment variables"""
    logger.info("\n=== Environment Variables ===")
    es_vars = [var for var in os.environ if 'ELASTIC' in var]
    
    if es_vars:
        logger.info("Elasticsearch Environment Variables:")
        for var in es_vars:
            # Don't show passwords
            if 'PASSWORD' in var:
                value = '<set>' if os.environ.get(var) else '<not set>'
            else:
                value = os.environ.get(var)
            logger.info(f"  {var}: {value}")
    else:
        logger.warning("No Elasticsearch environment variables found")

if __name__ == "__main__":
    logger.info("Starting Elasticsearch client test")
    
    # Test ES_CONFIG
    has_auth = test_es_config()
    
    # Test Elasticsearch module
    test_elasticsearch_module_version()
    
    # Test environment variables
    test_environment_variables()
    
    # Test client
    success = test_elasticsearch_client()
    
    # Print overall result
    if success:
        logger.info("\n✅ ElasticsearchClient test PASSED")
    else:
        logger.error("\n❌ ElasticsearchClient test FAILED")
        
    # Provide diagnostic information if things aren't working as expected
    if has_auth and not success:
        logger.warning("\nPossible issues:")
        logger.warning("1. The ES_CONFIG in backend_config.py may not be using environment variables correctly")
        logger.warning("2. The ElasticsearchClient may not be correctly accessing the authentication info")
        logger.warning("3. The Elasticsearch credentials may be incorrect")
        logger.warning("4. The Elasticsearch server may be unreachable or require SSL/TLS settings")