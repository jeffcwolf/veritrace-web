#!/usr/bin/env python3
"""
Docker-centric deployment script for Veritrace Web Application.

This script:
1. Builds multi-architecture Docker images locally (for both ARM64 and AMD64)
2. Pushes them to Docker Hub
3. Connects to the remote server via SSH
4. Updates docker-compose files to use the image
5. Pulls the image and starts the containers

Author: May 2025
"""

import os
import sys
import shutil
import argparse
import subprocess
import time
import datetime
import signal
import getpass
import re
import json
import tempfile
from pathlib import Path

class Colors:
    """ANSI color codes for terminal output."""
    GREEN = '\033[0;32m'
    YELLOW = '\033[1;33m'
    RED = '\033[0;31m'
    BLUE = '\033[0;34m'
    BOLD = '\033[1m'
    NC = '\033[0m'  # No Color

class DockerDeployer:
    """Docker-centric deployment manager for web applications."""
    
    def __init__(self, args):
        """Initialize deployer with command line arguments."""
        # Process command-line arguments
        self.repo = args.repo
        self.tag = args.tag or datetime.datetime.now().strftime('%Y%m%d%H%M%S')
        self.full_image_name = f"{self.repo}:{self.tag}"
        self.skip_build = args.skip_build
        self.skip_push = args.skip_push
        self.force_restart = args.force_restart
        self.verbose = args.verbose
        
        # Local paths
        self.local_app_dir = args.local_dir
        self.dockerfile = args.dockerfile
        
        # SSH connection settings
        self.jump_host = args.jump_host
        self.server_host = args.server_host
        self.server_user = args.server_user
        self.server_port = args.server_port
        
        # Remote server paths
        self.remote_app_dir = args.remote_dir
        
        # Lock file to prevent multiple instances
        self.lock_file = "/tmp/docker_deploy.lock"
        
        # Set up signal handlers
        signal.signal(signal.SIGINT, self.cleanup_handler)
        signal.signal(signal.SIGTERM, self.cleanup_handler)
    
    def print_colored(self, message, color=None):
        """Print colored message to console."""
        if color:
            print(f"{color}{message}{Colors.NC}")
        else:
            print(message)
    
    def log_step(self, message):
        """Log a deployment step."""
        self.print_colored(f"[DEPLOY] {message}", Colors.BLUE)
    
    def log_verbose(self, message):
        """Log detailed information when verbose mode is enabled."""
        if self.verbose:
            self.print_colored(f"[VERBOSE] {message}", Colors.BLUE)
    
    def run_local_command(self, command, check=True, shell=True, cwd=None, capture_output=True):
        """Run a command locally and return the result."""
        try:
            self.log_verbose(f"Local command: {command}")
            
            result = subprocess.run(
                command,
                shell=shell,
                check=check,
                text=True,
                capture_output=capture_output,
                cwd=cwd
            )
            
            if capture_output and result.stdout and self.verbose:
                self.log_verbose(f"Output: {result.stdout.strip()}")
                
            return result
            
        except subprocess.CalledProcessError as e:
            self.print_colored(f"Command failed: {command}", Colors.RED)
            self.print_colored(f"Error: {e.stderr if e.stderr else str(e)}", Colors.RED)
            
            if not check:
                return e
                
            raise
    
    def run_server_command(self, command):
        """Run a command on the remote server using SSH with jump host."""
        try:
            # Use ssh with ProxyJump to connect through the jump host
            ssh_command = [
                "ssh", "-A",
                self.jump_host,
                f"ssh -p {self.server_port} {self.server_user}@{self.server_host} \"{command}\""
            ]
            
            self.log_verbose(f"Server command: {command}")
            
            result = subprocess.run(
                ssh_command,
                capture_output=True,
                text=True,
                check=False
            )
            
            if result.returncode != 0 and result.stderr:
                self.print_colored(f"Remote command error: {result.stderr}", Colors.RED)
            
            if result.stdout and self.verbose:
                self.log_verbose(f"Output: {result.stdout.strip()}")
                
            return result.stdout.strip()
            
        except Exception as e:
            self.print_colored(f"Error executing remote command: {str(e)}", Colors.RED)
            return ""
    
    def acquire_lock(self):
        """Create a lock file to prevent multiple instances from running."""
        try:
            # Check if lock file exists
            if os.path.exists(self.lock_file):
                with open(self.lock_file, 'r') as f:
                    lock_pid = f.read().strip()
                    
                # Check if process is still running
                try:
                    os.kill(int(lock_pid), 0)
                    self.print_colored(
                        f"Another deployment process (PID: {lock_pid}) is already running. "
                        f"Please wait for it to complete.",
                        Colors.RED
                    )
                    return False
                except OSError:
                    self.print_colored("Removing stale lock file.", Colors.YELLOW)
            
            # Create lock file with current PID
            with open(self.lock_file, 'w') as f:
                f.write(str(os.getpid()))
                
            return True
            
        except Exception as e:
            self.print_colored(f"Error acquiring lock: {str(e)}", Colors.RED)
            return False
    
    def cleanup(self):
        """Remove lock file on exit."""
        try:
            if os.path.exists(self.lock_file):
                os.remove(self.lock_file)
            self.print_colored("Deployment process completed.", Colors.GREEN)
        except Exception as e:
            self.print_colored(f"Error during cleanup: {str(e)}", Colors.RED)
    
    def cleanup_handler(self, signum, frame):
        """Signal handler to clean up on exit."""
        self.print_colored("\nReceived termination signal. Cleaning up...", Colors.YELLOW)
        self.cleanup()
        sys.exit(1)
    
    def check_prerequisites(self):
        """Check that all prerequisites are met before deployment."""
        self.log_step("Checking prerequisites...")
        
        # Check local app directory
        if not os.path.isdir(self.local_app_dir):
            self.print_colored(f"Local app directory not found: {self.local_app_dir}", Colors.RED)
            return False
            
        # Check Dockerfile
        dockerfile_path = os.path.join(self.local_app_dir, self.dockerfile)
        if not os.path.isfile(dockerfile_path):
            self.print_colored(f"Dockerfile not found: {dockerfile_path}", Colors.RED)
            return False
            
        # Check docker-compose file
        compose_file = os.path.join(self.local_app_dir, "docker-compose.prod.yml")
        if not os.path.isfile(compose_file):
            self.print_colored(f"docker-compose.prod.yml not found: {compose_file}", Colors.RED)
            return False
        
        # Check Docker is installed and running
        try:
            docker_result = self.run_local_command("docker info", capture_output=False)
            if docker_result.returncode != 0:
                self.print_colored("Docker daemon is not running or accessible", Colors.RED)
                return False
                
            self.print_colored("Docker is available", Colors.GREEN)
        except:
            self.print_colored("Docker is not installed or not accessible", Colors.RED)
            return False
        
        # Check SSH connectivity
        self.print_colored("Testing SSH connectivity...", Colors.YELLOW)
        
        # Check jump host connectivity
        try:
            jump_result = self.run_local_command(f"ssh -o ConnectTimeout=5 -q {self.jump_host} exit", check=False)
            if jump_result.returncode != 0:
                self.print_colored(f"Cannot connect to jump host: {self.jump_host}", Colors.RED)
                self.print_colored("Make sure you're on VPN and have SSH access to the jump host", Colors.YELLOW)
                return False
                
            self.print_colored(f"Jump host connection successful: {self.jump_host}", Colors.GREEN)
        except Exception as e:
            self.print_colored(f"Error connecting to jump host: {str(e)}", Colors.RED)
            return False
        
        # Check server connectivity through jump host
        server_check = self.run_server_command("echo 'Connection successful'")
        if "Connection successful" not in server_check:
            self.print_colored("Cannot connect to server through jump host", Colors.RED)
            return False
            
        self.print_colored(f"Server connection successful: {self.server_user}@{self.server_host}", Colors.GREEN)
        
        # Check Docker on server
        docker_version = self.run_server_command("docker --version")
        if docker_version:
            self.print_colored(f"Docker available on server: {docker_version}", Colors.GREEN)
        else:
            self.print_colored("Docker not available on server", Colors.RED)
            return False
        
        self.print_colored("All prerequisites satisfied", Colors.GREEN)
        return True
    
    def check_docker_hub_auth(self):
        """Check if we're authenticated to Docker Hub."""
        self.log_step("Checking Docker Hub authentication...")
        
        # Check local Docker Hub auth
        auth_check = self.run_local_command("docker info", check=False)
        auth_ok = False
        
        if auth_check.returncode == 0 and "Username:" in auth_check.stdout:
            self.print_colored("Already logged in to Docker Hub", Colors.GREEN)
            auth_ok = True
        else:
            self.print_colored("Not logged in to Docker Hub. Logging in now...", Colors.YELLOW)
            
            # Interactive login
            login_result = self.run_local_command("docker login", check=False, capture_output=False)
            
            if login_result.returncode == 0:
                self.print_colored("Successfully logged in to Docker Hub", Colors.GREEN)
                auth_ok = True
            else:
                self.print_colored("Failed to log in to Docker Hub", Colors.RED)
                return False
        
        # Check server Docker Hub auth
        server_auth = self.run_server_command("grep -l docker.io ~/.docker/config.json 2>/dev/null || echo 'not-logged-in'")
        
        if server_auth != "not-logged-in":
            self.print_colored("Server is already authenticated to Docker Hub", Colors.GREEN)
        else:
            self.print_colored("Server needs to authenticate to Docker Hub", Colors.YELLOW)
            username = input("Docker Hub username: ")
            password = getpass.getpass("Docker Hub password: ")
            
            # Login on server
            login_result = self.run_server_command(f"echo '{password}' | docker login --username {username} --password-stdin")
            
            if "Login Succeeded" in login_result:
                self.print_colored("Server successfully authenticated to Docker Hub", Colors.GREEN)
            else:
                self.print_colored(f"Server authentication failed: {login_result}", Colors.RED)
                self.print_colored("Continuing anyway, but image pull might fail", Colors.YELLOW)
        
        return auth_ok
    
    def build_multiarch_image(self):
        """Build a multi-architecture Docker image."""
        if self.skip_build:
            self.print_colored("Skipping build as requested", Colors.YELLOW)
            return True
            
        self.log_step(f"Building multi-architecture image: {self.full_image_name}")
        
        # Check if buildx is available
        buildx_check = self.run_local_command("docker buildx version", check=False)
        
        if buildx_check.returncode != 0:
            self.print_colored("Docker Buildx not available. Attempting to install/enable...", Colors.YELLOW)
            
            # Try to enable buildx
            self.run_local_command("docker buildx create --use", check=False)
            
            # Check again
            buildx_check = self.run_local_command("docker buildx version", check=False)
            if buildx_check.returncode != 0:
                self.print_colored("Failed to enable Docker Buildx. Using standard build instead.", Colors.RED)
                return self.build_standard_image()
        
        # Create or use a builder for multi-arch builds
        builder_check = self.run_local_command("docker buildx ls | grep multiarch-builder", check=False)
        
        if builder_check.returncode != 0:
            self.print_colored("Creating a new multi-architecture builder", Colors.YELLOW)
            create_result = self.run_local_command("docker buildx create --name multiarch-builder --use", check=False)
            
            if create_result.returncode != 0:
                self.print_colored("Failed to create multi-architecture builder", Colors.RED)
                return self.build_standard_image()
        else:
            self.print_colored("Using existing multiarch-builder", Colors.GREEN)
            self.run_local_command("docker buildx use multiarch-builder")
        
        # Build for both amd64 (server) and arm64 (Mac) platforms
        self.print_colored("Building for multiple architectures (linux/amd64,linux/arm64)", Colors.YELLOW)
        self.print_colored("This may take several minutes...", Colors.YELLOW)
        
        build_cmd = f"docker buildx build --platform linux/amd64,linux/arm64 -t {self.full_image_name} -f {self.dockerfile} --push ."
        build_result = self.run_local_command(build_cmd, check=False, cwd=self.local_app_dir, capture_output=False)
        
        if build_result.returncode == 0:
            self.print_colored(f"Successfully built and pushed multi-architecture image: {self.full_image_name}", Colors.GREEN)
            # Skip regular push since buildx does it directly
            self.skip_push = True
            return True
        else:
            self.print_colored("Failed to build multi-architecture image", Colors.RED)
            self.print_colored("Falling back to standard build", Colors.YELLOW)
            return self.build_standard_image()
    
    def build_standard_image(self):
        """Build a standard Docker image (single architecture)."""
        self.log_step(f"Building standard image: {self.full_image_name}")
        
        build_cmd = f"docker build -t {self.full_image_name} -f {self.dockerfile} ."
        build_result = self.run_local_command(build_cmd, check=False, cwd=self.local_app_dir, capture_output=False)
        
        if build_result.returncode == 0:
            self.print_colored(f"Successfully built image: {self.full_image_name}", Colors.GREEN)
            self.print_colored("WARNING: This is a single-architecture image", Colors.YELLOW)
            self.print_colored("It may not work on servers with a different architecture", Colors.YELLOW)
            return True
        else:
            self.print_colored("Failed to build image", Colors.RED)
            return False
    
    def push_image(self):
        """Push the Docker image to Docker Hub."""
        if self.skip_push:
            self.print_colored("Skipping push as requested", Colors.YELLOW)
            return True
            
        self.log_step(f"Pushing image to Docker Hub: {self.full_image_name}")
        
        push_cmd = f"docker push {self.full_image_name}"
        push_result = self.run_local_command(push_cmd, check=False, capture_output=False)
        
        if push_result.returncode == 0:
            self.print_colored(f"Successfully pushed image: {self.full_image_name}", Colors.GREEN)
            return True
        else:
            self.print_colored("Failed to push image", Colors.RED)
            return False
    
    def update_docker_compose(self):
        """Update the docker-compose.prod.yml file on the server to use our image."""
        self.log_step("Updating docker-compose.prod.yml on server...")
        
        # First, check if the file exists on the server
        file_check = self.run_server_command(f"test -f {self.remote_app_dir}/docker-compose.prod.yml && echo 'exists' || echo 'missing'")
        
        if file_check == "missing":
            self.print_colored(f"docker-compose.prod.yml not found on server: {self.remote_app_dir}", Colors.RED)
            
            # Upload the file from local
            self.print_colored("Uploading docker-compose.prod.yml from local directory", Colors.YELLOW)
            
            # First read and modify the file
            compose_path = os.path.join(self.local_app_dir, "docker-compose.prod.yml")
            with open(compose_path, 'r') as f:
                compose_content = f.read()
            
            # Adapt the compose file to use our image
            compose_content = self.modify_compose_content(compose_content)
            
            # Create a temporary file
            with tempfile.NamedTemporaryFile(mode='w', delete=False) as temp:
                temp.write(compose_content)
                temp_path = temp.name
            
            # Upload to server
            self.upload_file_to_server(temp_path, f"{self.remote_app_dir}/docker-compose.prod.yml")
            
            # Clean up temp file
            os.unlink(temp_path)
        else:
            # File exists on server, modify it directly
            self.print_colored("Updating existing docker-compose.prod.yml on server", Colors.YELLOW)
            
            # Get file content from server
            compose_content = self.run_server_command(f"cat {self.remote_app_dir}/docker-compose.prod.yml")
            
            # Create backup of original file
            timestamp = datetime.datetime.now().strftime('%Y%m%d%H%M%S')
            self.run_server_command(f"cp {self.remote_app_dir}/docker-compose.prod.yml {self.remote_app_dir}/docker-compose.prod.yml.bak.{timestamp}")
            
            # Modify content
            modified_content = self.modify_compose_content(compose_content)
            
            # Write back to server
            # We need to handle newlines properly, so write to a temp file and upload
            with tempfile.NamedTemporaryFile(mode='w', delete=False) as temp:
                temp.write(modified_content)
                temp_path = temp.name
            
            # Upload the modified file
            self.upload_file_to_server(temp_path, f"{self.remote_app_dir}/docker-compose.prod.yml")
            
            # Clean up temp file
            os.unlink(temp_path)
        
        # Verify the file was updated correctly
        updated_content = self.run_server_command(f"cat {self.remote_app_dir}/docker-compose.prod.yml")
        
        if self.full_image_name in updated_content:
            self.print_colored("Successfully updated docker-compose.prod.yml on server", Colors.GREEN)
            return True
        else:
            self.print_colored("Failed to update docker-compose.prod.yml on server", Colors.RED)
            return False
    
    def modify_compose_content(self, content):
        """Modify docker-compose content to use our image."""
        if 'build:' in content:
            # Strategy: Find the service (we assume it's either the first service or named 'app' or 'flask-app')
            # Then replace its build section with our image
            
            lines = content.split('\n')
            modified_lines = []
            in_service = False
            in_build_section = False
            build_section_indentation = ""
            
            for line in lines:
                stripped = line.strip()
                
                # Detect the start of a service definition
                if re.match(r'^[a-zA-Z0-9_-]+:$', stripped) or stripped.startswith('app:') or stripped.startswith('flask-app:'):
                    in_service = True
                    modified_lines.append(line)
                    continue
                
                # If we're in a service definition and find a build section
                if in_service and 'build:' in line and not line.strip().startswith('#'):
                    in_build_section = True
                    build_section_indentation = line[:line.index('build:')]
                    # Add our image instead
                    image_line = f"{build_section_indentation}image: {self.full_image_name}  # Updated by deploy script"
                    modified_lines.append(image_line)
                    # Add comment for the original line
                    comment_line = f"{build_section_indentation}# {line.strip()}  # Commented out by deploy script"
                    modified_lines.append(comment_line)
                    continue
                
                # Skip the content of the build section
                if in_build_section and line.strip() and len(line) - len(line.lstrip()) >= len(build_section_indentation):
                    # Check if this line is part of the build section (by indentation)
                    if line.strip().startswith('context:') or line.strip().startswith('dockerfile:'):
                        modified_lines.append(f"{build_section_indentation}# {line.strip()}  # Commented out by deploy script")
                        continue
                
                # End of build section
                if in_build_section and (not line.strip() or len(line) - len(line.lstrip()) < len(build_section_indentation)):
                    in_build_section = False
                
                # End of service
                if in_service and line.strip() and not line.startswith(' ') and not line.startswith('\t'):
                    in_service = False
                
                # Add all other lines unchanged
                modified_lines.append(line)
            
            return '\n'.join(modified_lines)
        elif 'image:' in content:
            # If there's already an image directive, update it
            return re.sub(
                r'(^\s*image:\s*).*$',
                fr'\1{self.full_image_name}  # Updated by deploy script',
                content,
                flags=re.MULTILINE
            )
        else:
            # No build or image directive found
            self.print_colored("WARNING: Could not find build: or image: in docker-compose.prod.yml", Colors.YELLOW)
            self.print_colored("Using original file", Colors.YELLOW)
            return content
    
    def upload_file_to_server(self, local_path, remote_path):
        """Upload a file to the server using SCP through the jump host."""
        try:
            # First, copy to the jump host
            temp_name = f"tmp_deploy_{os.path.basename(remote_path)}_{int(time.time())}"
            self.run_local_command(f"scp {local_path} {self.jump_host}:~/{temp_name}")
            
            # Then from jump host to server - make sure to properly escape paths and quotes
            # Use relative path with $HOME to avoid path expansion issues
            jump_cmd = f"ssh {self.jump_host} \"scp -P {self.server_port} $HOME/{temp_name} {self.server_user}@{self.server_host}:{remote_path}\""
            self.run_local_command(jump_cmd)
            
            # Clean up temp file on jump host
            self.run_local_command(f"ssh {self.jump_host} rm ~/{temp_name}")
            
            return True
        except Exception as e:
            self.print_colored(f"Error uploading file: {str(e)}", Colors.RED)
            return False
    
    def pull_and_start_containers(self):
        """Pull the image and start containers on the server."""
        self.log_step("Deploying to server...")
        
        # Determine docker-compose command
        compose_cmd = self.run_server_command("command -v docker-compose || echo docker compose")
        if compose_cmd == "docker compose":
            self.print_colored("Using 'docker compose' command", Colors.GREEN)
        else:
            self.print_colored("Using 'docker-compose' command", Colors.GREEN)
        
        # Pull the image on server
        self.print_colored(f"Pulling image on server: {self.full_image_name}", Colors.YELLOW)
        self.print_colored("This may take several minutes for the first pull...", Colors.YELLOW)
        
        pull_cmd = f"docker pull {self.full_image_name}"
        pull_result = self.run_server_command(pull_cmd)
        
        # Check if pull was successful by checking if the image exists
        image_check = self.run_server_command(f"docker image ls | grep {self.repo} | grep {self.tag} || echo 'not-found'")
        
        if image_check == "not-found":
            self.print_colored("Failed to pull image on server", Colors.RED)
            self.print_colored("This could be due to authentication issues or architecture mismatch", Colors.RED)
            self.print_colored("Please check server logs for more details", Colors.YELLOW)
            
            # Show the pull logs if available
            pull_logs = self.run_server_command("docker system info --format '{{.Architecture}}'")
            self.print_colored(f"Server architecture: {pull_logs}", Colors.YELLOW)
            
            response = input("Continue anyway? (y/n): ")
            if response.lower() != 'y':
                return False
        else:
            self.print_colored("Successfully pulled image on server", Colors.GREEN)
            self.print_colored(f"Image details: {image_check}", Colors.GREEN)
        
        # Stop existing containers
        self.print_colored("Stopping existing containers...", Colors.YELLOW)
        stop_cmd = f"cd {self.remote_app_dir} && {compose_cmd} -f docker-compose.prod.yml down"
        self.run_server_command(stop_cmd)
        
        # Start containers
        self.print_colored("Starting containers...", Colors.YELLOW)
        start_cmd = f"cd {self.remote_app_dir} && {compose_cmd} -f docker-compose.prod.yml up -d"
        start_result = self.run_server_command(start_cmd)
        
        # Print the startup log
        self.print_colored("Startup log:", Colors.BLUE)
        print(start_result)
        
        # Check if containers are running
        self.print_colored("Checking container status...", Colors.YELLOW)
        ps_cmd = f"cd {self.remote_app_dir} && {compose_cmd} -f docker-compose.prod.yml ps"
        ps_result = self.run_server_command(ps_cmd)
        
        if not ps_result or "Exit" in ps_result:
            self.print_colored("Containers failed to start properly", Colors.RED)
            
            # Show logs
            logs_cmd = f"cd {self.remote_app_dir} && {compose_cmd} -f docker-compose.prod.yml logs"
            logs_result = self.run_server_command(logs_cmd)
            self.print_colored("Container logs:", Colors.YELLOW)
            print(logs_result)
            
            if not self.force_restart:
                response = input("Force restart containers? (y/n): ")
                if response.lower() == 'y':
                    self.print_colored("Forcing restart...", Colors.YELLOW)
                    force_cmd = f"cd {self.remote_app_dir} && {compose_cmd} -f docker-compose.prod.yml down --remove-orphans && {compose_cmd} -f docker-compose.prod.yml up -d"
                    self.run_server_command(force_cmd)
            
            # Check one more time
            ps_result = self.run_server_command(ps_cmd)
            if not ps_result or "Exit" in ps_result:
                self.print_colored("Containers still not running after restart", Colors.RED)
                return False
        
        self.print_colored("Containers are running!", Colors.GREEN)
        return True
    
    def verify_deployment(self):
        """Verify the deployment is working correctly."""
        self.log_step("Verifying deployment...")
        
        # Wait a bit for services to initialize
        self.print_colored("Waiting for services to initialize...", Colors.YELLOW)
        time.sleep(10)
        
        # Check if the application is responding
        health_check = self.run_server_command("curl -s http://localhost:5001/ || echo 'Connection failed'")
        
        if "Connection failed" in health_check:
            self.print_colored("Application is not responding on port 5001", Colors.RED)
            
            # Check if it's listening on a different port
            ports_check = self.run_server_command("docker ps --format '{{.Ports}}'")
            self.print_colored(f"Container ports: {ports_check}", Colors.YELLOW)
            
            # Wait longer and try again
            self.print_colored("Waiting 20 more seconds and trying again...", Colors.YELLOW)
            time.sleep(20)
            
            health_check = self.run_server_command("curl -s http://localhost:5001/ || echo 'Connection failed'")
            if "Connection failed" in health_check:
                self.print_colored("Application is still not responding after waiting", Colors.RED)
                
                # Show logs for flask container
                flask_container = self.run_server_command("docker ps | grep -i flask | awk '{print $1}' | head -1")
                if flask_container:
                    logs = self.run_server_command(f"docker logs {flask_container}")
                    self.print_colored("Container logs:", Colors.YELLOW)
                    print(logs)
                
                return False
        
        self.print_colored("Application is responding successfully!", Colors.GREEN)
        
        # Show running containers
        containers = self.run_server_command("docker ps")
        self.print_colored("Running containers:", Colors.GREEN)
        print(containers)
        
        return True
    
    def run(self):
        """Main execution method."""
        print("\n" + "="*80)
        self.print_colored("DOCKER DEPLOYMENT", Colors.BOLD)
        print("="*80)
        
        # Acquire lock
        if not self.acquire_lock():
            return False
            
        try:
            # Phase 1: Preparation
            print("\n" + "="*80)
            self.print_colored("PHASE 1: PREPARATION", Colors.BLUE)
            print("="*80)
            
            if not self.check_prerequisites():
                return False
                
            if not self.check_docker_hub_auth():
                return False
            
            # Phase 2: Build and Push
            print("\n" + "="*80)
            self.print_colored("PHASE 2: BUILD AND PUSH", Colors.BLUE)
            print("="*80)
            
            if not self.build_multiarch_image():
                return False
                
            if not self.skip_push and not self.push_image():
                return False
            
            # Phase 3: Server Deployment
            print("\n" + "="*80)
            self.print_colored("PHASE 3: SERVER DEPLOYMENT", Colors.BLUE)
            print("="*80)
            
            if not self.update_docker_compose():
                return False
                
            if not self.pull_and_start_containers():
                return False
            
            # Phase 4: Verification
            print("\n" + "="*80)
            self.print_colored("PHASE 4: VERIFICATION", Colors.BLUE)
            print("="*80)
            
            if not self.verify_deployment():
                self.print_colored("Deployment verification failed", Colors.RED)
                self.print_colored("Application may still be starting or there may be an issue", Colors.YELLOW)
                return False
            
            # Success!
            print("\n" + "="*80)
            self.print_colored("DEPLOYMENT SUCCESSFUL!", Colors.GREEN)
            print("="*80)
            self.print_colored(f"Application deployed using image: {self.full_image_name}", Colors.GREEN)
            
            return True
            
        except Exception as e:
            self.print_colored(f"Deployment failed with error: {str(e)}", Colors.RED)
            import traceback
            traceback.print_exc()
            return False
            
        finally:
            # Clean up
            self.cleanup()


def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description='Docker-centric deployment for Veritrace',
        formatter_class=argparse.ArgumentDefaultsHelpFormatter
    )
    
    parser.add_argument('--repo', required=True,
                        help='Docker Hub repository (e.g., username/veritrace)')
    
    parser.add_argument('--tag', default=None,
                        help='Docker image tag (default: current timestamp)')
    
    parser.add_argument('--local-dir', default='/Users/wolf/CODE/PycharmProjects/veritrace_vub/veritrace/apps/veritrace-web',
                        help='Local application directory')
    
    parser.add_argument('--dockerfile', default='Dockerfile.prod',
                        help='Dockerfile name (relative to local-dir)')
    
    parser.add_argument('--jump-host', default='vsc',
                        help='SSH jump host')
    
    parser.add_argument('--server-host', default='193.190.80.59',
                        help='Target server hostname or IP')
    
    parser.add_argument('--server-user', default='ubuntu',
                        help='Target server username')
    
    parser.add_argument('--server-port', default='57841',
                        help='Target server SSH port')
    
    parser.add_argument('--remote-dir', default='/home/ubuntu/veritrace-web',
                        help='Remote application directory')
    
    parser.add_argument('--skip-build', action='store_true',
                        help='Skip building the Docker image')
    
    parser.add_argument('--skip-push', action='store_true',
                        help='Skip pushing the Docker image')
    
    parser.add_argument('--force-restart', action='store_true',
                        help='Force restart containers if they fail to start')
    
    parser.add_argument('-v', '--verbose', action='store_true',
                        help='Enable verbose output')
    
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    deployer = DockerDeployer(args)
    success = deployer.run()
    sys.exit(0 if success else 1)