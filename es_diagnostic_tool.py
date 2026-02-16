import socket
import requests
import time
import os
import sys
import logging
from elasticsearch import Elasticsearch

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger("es_diagnostic")

# Basic networking diagnostic - DNS resolution
def check_dns_resolution(hostname):
    logger.info(f"Checking DNS resolution for '{hostname}'...")
    try:
        # Try to resolve the hostname to an IP address
        ip_address = socket.gethostbyname(hostname)
        logger.info(f"✅ DNS resolution successful: {hostname} → {ip_address}")
        return ip_address
    except socket.gaierror as e:
        logger.error(f"❌ DNS resolution failed: {hostname}, Error: {str(e)}")
        return None

# Test raw TCP socket connection
def test_tcp_connection(host, port):
    logger.info(f"Testing TCP connection to {host}:{port}...")
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(5)
    start_time = time.time()
    try:
        s.connect((host, port))
        elapsed = time.time() - start_time
        logger.info(f"✅ TCP connection successful ({elapsed:.2f}s)")
        s.close()
        return True
    except socket.error as e:
        elapsed = time.time() - start_time
        logger.error(f"❌ TCP connection failed after {elapsed:.2f}s: {str(e)}")
        s.close()
        return False

# Test HTTP connection using requests
def test_http_connection(url):
    logger.info(f"Testing HTTP connection to {url}...")
    try:
        start_time = time.time()
        response = requests.get(url, timeout=5)
        elapsed = time.time() - start_time
        logger.info(f"✅ HTTP connection successful ({elapsed:.2f}s): Status {response.status_code}")
        return True
    except requests.exceptions.RequestException as e:
        logger.error(f"❌ HTTP connection failed: {str(e)}")
        return False

# Test Elasticsearch client connection with different configurations
def test_es_connection(host, port, scheme="http"):
    url = f"{scheme}://{host}:{port}"
    logger.info(f"Testing Elasticsearch connection to {url}...")
    
    # Try with default settings
    try:
        start_time = time.time()
        es = Elasticsearch([url], request_timeout=10)
        if es.ping():
            elapsed = time.time() - start_time
            logger.info(f"✅ Elasticsearch ping successful ({elapsed:.2f}s)")
            
            # Check cluster info
            info = es.info()
            logger.info(f"Elasticsearch version: {info['version']['number']}")
            logger.info(f"Cluster name: {info['cluster_name']}")
            
            # Try listing indices
            indices = es.indices.get_alias(index="*")
            logger.info(f"Found indices: {list(indices.keys())}")
            return True
        else:
            logger.error("❌ Elasticsearch ping failed but no exception was raised")
            return False
    except Exception as e:
        logger.error(f"❌ Elasticsearch connection failed: {str(e)}")
        return False

# Network route tracing
def trace_route(hostname):
    logger.info(f"Tracing route to {hostname}...")
    try:
        output = os.popen(f"traceroute -n {hostname} 2>&1").read()
        if "command not found" in output:
            logger.info(f"traceroute command not available")
        else:
            logger.info(f"Route trace:\n{output}")
    except Exception as e:
        logger.error(f"Route tracing failed: {str(e)}")

# Display environment variables
def show_environment_variables():
    logger.info("Environment variables:")
    for key, value in os.environ.items():
        if 'ELASTICSEARCH' in key or 'ELASTIC' in key:
            # Mask passwords
            if 'PASSWORD' in key:
                logger.info(f"  {key}=****")
            else:
                logger.info(f"  {key}={value}")

# Alternative approaches to connection
def try_alternative_connections(hostname, port):
    # Try different variations of connection settings
    variations = []
    
    # Try hostname
    variations.append(("hostname", hostname, port))
    
    # Try IP address if DNS resolution works
    try:
        ip = socket.gethostbyname(hostname)
        variations.append(("IP address from DNS", ip, port))
    except:
        pass
    
    # Try localhost
    variations.append(("localhost", "localhost", port))
    variations.append(("127.0.0.1", "127.0.0.1", port))
    
    for name, host, p in variations:
        logger.info(f"\nTrying {name} connection method...")
        tcp_result = test_tcp_connection(host, p)
        if tcp_result:
            http_url = f"http://{host}:{p}"
            http_result = test_http_connection(http_url)
            if http_result:
                es_result = test_es_connection(host, p)
                if es_result:
                    logger.info(f"✅ {name} connection method SUCCESSFUL")
                    return True
        logger.info(f"❌ {name} connection method FAILED")
    
    return False

# Check for common proxy settings
def check_proxy_settings():
    logger.info("Checking proxy settings...")
    proxy_vars = ['http_proxy', 'https_proxy', 'HTTP_PROXY', 'HTTPS_PROXY', 'no_proxy', 'NO_PROXY']
    found_proxy = False
    
    for var in proxy_vars:
        if var in os.environ:
            found_proxy = True
            logger.info(f"  {var}={os.environ[var]}")
    
    if not found_proxy:
        logger.info("  No proxy settings found in environment variables")

# Check pip packages
def check_packages():
    logger.info("Checking installed packages...")
    try:
        import pkg_resources
        
        # Get elasticsearch package version
        es_pkg = pkg_resources.get_distribution("elasticsearch")
        logger.info(f"  elasticsearch package version: {es_pkg.version}")
        
        # Get requests package version
        requests_pkg = pkg_resources.get_distribution("requests")
        logger.info(f"  requests package version: {requests_pkg.version}")
        
        # Get urllib3 package version (used by elasticsearch client)
        urllib3_pkg = pkg_resources.get_distribution("urllib3")
        logger.info(f"  urllib3 package version: {urllib3_pkg.version}")
    except Exception as e:
        logger.error(f"  Failed to check packages: {str(e)}")

# Main diagnostics function
def run_diagnostics(hostname="elasticsearch", port=9200):
    logger.info("=== Elasticsearch Connection Diagnostic Tool ===")
    logger.info(f"Target: {hostname}:{port}")
    
    # Check Python and dependency versions
    logger.info(f"Python version: {sys.version}")
    
    # Check installed packages
    check_packages()
    
    # Show environment variables
    show_environment_variables()
    
    # Check proxy settings
    check_proxy_settings()
    
    # Basic DNS resolution
    ip_address = check_dns_resolution(hostname)
    if not ip_address:
        logger.error("DNS resolution failed - this is a critical issue!")
        return False
    
    # Try TCP connection
    tcp_success = test_tcp_connection(hostname, port)
    if not tcp_success:
        logger.error("TCP connection failed - this is a critical issue!")
        
        # Try alternative connection methods
        logger.info("\nTrying alternative connection methods...")
        alt_success = try_alternative_connections(hostname, port)
        if not alt_success:
            logger.error("All connection methods failed!")
            
            # Trace route for advanced diagnosis
            trace_route(hostname)
            return False
    
    # Continue with HTTP and Elasticsearch tests if TCP connection succeeds
    if tcp_success:
        # Test HTTP connection
        http_url = f"http://{hostname}:{port}"
        http_success = test_http_connection(http_url)
        if not http_success:
            logger.error("HTTP connection failed but TCP succeeded - possibly an HTTP configuration issue")
            return False
        
        # Test Elasticsearch connection
        es_success = test_es_connection(hostname, port)
        if not es_success:
            logger.error("Elasticsearch client connection failed but HTTP succeeded - possibly an Elasticsearch client issue")
            return False
    
    logger.info("\n=== Diagnostics Summary ===")
    logger.info(f"DNS Resolution: {'✅ Success' if ip_address else '❌ Failed'}")
    logger.info(f"TCP Connection: {'✅ Success' if tcp_success else '❌ Failed'}")
    logger.info(f"HTTP Connection: {'✅ Success' if tcp_success and http_success else '❌ Failed or Not Tested'}")
    logger.info(f"Elasticsearch Connection: {'✅ Success' if tcp_success and http_success and es_success else '❌ Failed or Not Tested'}")
    
    if tcp_success and http_success and es_success:
        logger.info("\n✅ ALL TESTS PASSED - Connection to Elasticsearch is working properly!")
        return True
    else:
        logger.info("\n❌ TESTS FAILED - Connection to Elasticsearch has issues!")
        return False

if __name__ == "__main__":
    # Run diagnostics with default values
    run_diagnostics()