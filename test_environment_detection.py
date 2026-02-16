#!/usr/bin/env python3
# test_environment_detection.py

import os
import socket
import platform

def check_environment():
    """Comprehensive environment detection for debugging"""
    print("=== Environment Detection Tool ===\n")
    
    # System information
    print(f"Hostname: {socket.gethostname()}")
    print(f"Platform: {platform.platform()}")
    try:
        print(f"IP Addresses: {socket.gethostbyname_ex(socket.gethostname())[2]}")
    except:
        print("Could not determine IP addresses")
    
    # Docker detection
    in_docker = os.path.exists('/.dockerenv')
    print(f"Running in Docker: {in_docker}")
    
    # Environment variables
    print("\n=== Environment Variables ===")
    es_vars = [var for var in os.environ if 'ELASTIC' in var]
    veritrace_vars = [var for var in os.environ if 'VERITRACE' in var]
    
    if es_vars:
        print("\nElasticsearch Environment Variables:")
        for var in es_vars:
            # Don't show passwords
            if 'PASSWORD' in var:
                value = '****' if os.environ.get(var) else '<not set>'
            else:
                value = os.environ.get(var)
            print(f"  {var}: {value}")
    else:
        print("\nNo Elasticsearch environment variables found")
    
    if veritrace_vars:
        print("\nVeritrace Environment Variables:")
        for var in veritrace_vars:
            print(f"  {var}: {os.environ.get(var)}")
    else:
        print("\nNo Veritrace environment variables found")
    
    # Production markers
    print("\n=== Production Markers ===")
    prod_file = '/etc/veritrace/production'
    print(f"Production file ({prod_file}): {os.path.exists(prod_file)}")
    print(f"VERITRACE_ENV: {os.environ.get('VERITRACE_ENV', '<not set>')}")
    
    # Determine environment based on heuristics
    is_prod = False
    
    if os.path.exists('/etc/veritrace/production'):
        is_prod = True
        reason = "Production marker file found"
    elif os.environ.get('VERITRACE_ENV') == 'production':
        is_prod = True
        reason = "VERITRACE_ENV environment variable is set to 'production'"
    elif 'veritrace-db' in socket.gethostname():
        is_prod = True
        reason = "Hostname contains 'veritrace-db'"
    elif 'ELASTICSEARCH_PASSWORD' in os.environ:
        is_prod = True
        reason = "Elasticsearch credentials are configured"
    else:
        reason = "No production markers found"
    
    print(f"\nEnvironment Detection Result: {'PRODUCTION' if is_prod else 'DEVELOPMENT'}")
    print(f"Reason: {reason}")
    
    return is_prod

if __name__ == "__main__":
    check_environment()