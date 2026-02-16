#!/usr/bin/env python3
import os
import subprocess
import datetime
import sys
import re

# Application directory and log file
APP_DIR = "/home/ubuntu/veritrace-web"
LOG_FILE = os.path.join(APP_DIR, "deployment.log")

# Colors for output
GREEN = '\033[0;32m'
YELLOW = '\033[1;33m'
RED = '\033[0;31m'
NC = '\033[0m'  # No Color

def log(message):
    """Log message to both console and log file."""
    timestamp = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    log_message = f"[{timestamp}] {message}"
    
    # Print to console with colors
    print(log_message)
    
    # Write to log file without ANSI color codes
    clean_message = re.sub(r'\033\[\d+(;\d+)?m', '', log_message)
    with open(LOG_FILE, 'a') as f:
        f.write(clean_message + '\n')

def run_command(command, check=True, shell=True):
    """Run a shell command and return the result."""
    try:
        result = subprocess.run(
            command,
            shell=shell,
            check=check,
            text=True,
            capture_output=True
        )
        return result.stdout.strip()
    except subprocess.CalledProcessError as e:
        log(f"{RED}Command failed: {command}{NC}")
        log(f"{RED}Error: {e.stderr}{NC}")
        if check:
            sys.exit(1)
        return None

def check_docker_installed():
    """Check if Docker is installed."""
    docker_check = subprocess.run(
        ["which", "docker"],
        capture_output=True,
        text=True
    )
    
    if docker_check.returncode != 0:
        log(f"{RED}Error: Docker is not installed.{NC}")
        sys.exit(1)

def check_file_exists(file_path, error_message):
    """Check if a file exists and exit if it doesn't."""
    if not os.path.isfile(file_path):
        log(f"{RED}Error: {error_message}{NC}")
        sys.exit(1)

def check_env_var_in_file(file_path, var_name):
    """Check if an environment variable exists in a file."""
    try:
        with open(file_path, 'r') as f:
            content = f.read()
            if var_name not in content:
                log(f"{RED}Error: {var_name} not found in {file_path}{NC}")
                sys.exit(1)
    except Exception as e:
        log(f"{RED}Error reading {file_path}: {str(e)}{NC}")
        sys.exit(1)

def setup_elasticsearch_dirs():
    """Setup Elasticsearch directories with proper permissions."""
    log(f"{YELLOW}Checking Elasticsearch directories...{NC}")
    
    # Define directories to check
    dirs = [
        "/mnt/elastic/es_data",
        "/mnt/elastic/backup_repository"
    ]
    
    for directory in dirs:
        # Check if directory exists first
        dir_exists = run_command(f"test -d {directory} && echo 'yes' || echo 'no'", check=False)
        
        if dir_exists.strip() == "no":
            log(f"{YELLOW}Creating directory: {directory}{NC}")
            run_command(f"sudo mkdir -p {directory}")
            
            # Set initial permissions for new directory
            run_command(f"sudo chown -R 1000:1000 {directory}")
        else:
            # Check current permissions
            owner = run_command(f"stat -c '%u:%g' {directory}", check=False)
            
            # Only change permissions if needed
            if owner.strip() != "1000:1000":
                log(f"{YELLOW}Updating permissions for: {directory}{NC}")
                run_command(f"sudo chown -R 1000:1000 {directory}")
            else:
                log(f"{GREEN}Directory already exists with correct permissions: {directory}{NC}")
    
    log(f"{GREEN}Elasticsearch directories are ready{NC}")
def get_docker_compose_command():
    """Determine whether to use 'docker compose' or 'docker-compose'."""
    # Try 'docker compose' (newer versions)
    try:
        result = subprocess.run(
            ["docker", "compose", "version"],
            capture_output=True,
            text=True
        )
        if result.returncode == 0:
            return "docker compose"
    except:
        pass
    
    # Fall back to 'docker-compose'
    try:
        result = subprocess.run(
            ["docker-compose", "--version"],
            capture_output=True,
            text=True
        )
        if result.returncode == 0:
            return "docker-compose"
    except:
        pass
    
    # If neither is available
    log(f"{RED}Error: Neither 'docker compose' nor 'docker-compose' is available.{NC}")
    sys.exit(1)

def stop_existing_containers(docker_compose_cmd):
    """Stop any existing containers."""
    log(f"{YELLOW}Stopping existing containers...{NC}")
    run_command(f"cd {APP_DIR} && {docker_compose_cmd} -f docker-compose.prod.yml down", check=False)

def start_services(docker_compose_cmd):
    """Build and start containers in detached mode."""
    log(f"{YELLOW}Starting services...{NC}")
    run_command(f"cd {APP_DIR} && {docker_compose_cmd} -f docker-compose.prod.yml up -d")

def check_container_running(container_name, service_name=None, docker_compose_cmd=None):
    """Check if a container is running."""
    container_check = run_command(f"docker ps -q -f name={container_name}", check=False)
    
    if container_check:
        log(f"{GREEN}{container_name} container is running.{NC}")
        return True
    else:
        log(f"{RED}{container_name} container failed to start.{NC}")
        if service_name and docker_compose_cmd:
            run_command(f"cd {APP_DIR} && {docker_compose_cmd} -f docker-compose.prod.yml logs {service_name}", check=False)
        elif docker_compose_cmd:
            run_command(f"cd {APP_DIR} && {docker_compose_cmd} -f docker-compose.prod.yml logs", check=False)
        return False

def main():
    """Main function to start services."""
    # Check if Docker is installed
    check_docker_installed()
    
    # Determine docker compose command
    docker_compose_cmd = get_docker_compose_command()
    
    # Change to application directory
    try:
        os.chdir(APP_DIR)
    except Exception as e:
        log(f"{RED}Error: Could not change to directory {APP_DIR}: {str(e)}{NC}")
        sys.exit(1)
    
    # Check if the .env files exist
    check_file_exists(os.path.join(APP_DIR, ".env"), ".env file not found")
    check_file_exists(os.path.join(APP_DIR, ".env.secrets"), ".env.secrets file not found")
    
    # Check for minimum required variables
    check_env_var_in_file(os.path.join(APP_DIR, ".env.secrets"), "ELASTIC_PASSWORD")
    check_env_var_in_file(os.path.join(APP_DIR, ".env"), "FLASK_SECRET_KEY")
    
    # Make sure docker-compose.prod.yml exists
    check_file_exists(os.path.join(APP_DIR, "docker-compose.prod.yml"), "docker-compose.prod.yml not found!")
    
    # Setup Elasticsearch directories
    setup_elasticsearch_dirs()
    
    # Stop existing containers
    stop_existing_containers(docker_compose_cmd)
    
    # Start services
    start_services(docker_compose_cmd)
    
    # Check if containers are running
    flask_running = check_container_running("veritrace-app-remote", docker_compose_cmd=docker_compose_cmd)
    es_running = check_container_running("elasticsearch", "elasticsearch", docker_compose_cmd)
    
    if flask_running and es_running:
        log(f"{GREEN}Services started successfully!{NC}")
        return 0
    else:
        log(f"{RED}Some services failed to start. Check the logs above.{NC}")
        return 1

if __name__ == "__main__":
    sys.exit(main())