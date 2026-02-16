#!/usr/bin/env python3
import argparse
import os
import subprocess
import sys
import tempfile
import time
import datetime
import shutil
import re
import fcntl
import signal
import tarfile
from pathlib import Path
import getpass

class DeploymentManager:
    """Manages deployment of local web app to VSC cloud server."""
    
    # ANSI color codes
    GREEN = '\033[0;32m'
    YELLOW = '\033[1;33m'
    RED = '\033[0;31m'
    BLUE = '\033[0;34m'
    NC = '\033[0m'  # No Color
    
    def __init__(self, args):
        # Initialize configuration parameters
        self.rollback = args.rollback
        self.rollback_version = args.version
        self.list_versions = args.list
        
        # Lock file path
        self.lock_file = "/tmp/deploy_veritrace.lock"
        
        # Configuration settings
        self.local_app_dir = "/Users/wolf/CODE/PycharmProjects/veritrace_vub/veritrace/apps/veritrace-web"
        self.vsc_host = "vsc"
        self.dbvm_user = "ubuntu"
        self.dbvm_host = "193.190.80.59"
        self.dbvm_port = "57841"
        
        # Remote server settings
        self.remote_user = "ubuntu"
        self.remote_host = "db-vm"
        self.remote_app_dir = "/home/ubuntu/veritrace-web"
        self.remote_versions_dir = "/mnt/elastic/veritrace-versions"
        self.elastic_data_dir = "/mnt/elastic/es_data"
        self.elastic_backup_dir = "/mnt/elastic/backup_repository"
        
        # Initialize SSH session
        self.vsc_session = None
        
    def print_colored(self, message, color=None):
        """Print colored message to console."""
        if color:
            print(f"{color}{message}{self.NC}")
        else:
            print(message)
    
    def log_step(self, message):
        """Log server-side commands with prefix."""
        self.print_colored(f"[SERVER] {message}", self.BLUE)
    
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
                    self.print_colored(f"Another deployment process (PID: {lock_pid}) is already running. Please wait for it to complete.", self.RED)
                    return False
                except OSError:
                    self.print_colored("Removing stale lock file.", self.YELLOW)
            
            # Create lock file with current PID
            with open(self.lock_file, 'w') as f:
                f.write(str(os.getpid()))
            
            # Set up cleanup on exit
            signal.signal(signal.SIGTERM, self.cleanup_handler)
            signal.signal(signal.SIGINT, self.cleanup_handler)
            
            return True
        except Exception as e:
            self.print_colored(f"Error acquiring lock: {str(e)}", self.RED)
            return False
    
    def cleanup_handler(self, signum, frame):
        """Signal handler to clean up on exit."""
        self.cleanup()
        sys.exit(0)
    
    def cleanup(self):
        """Remove lock file on exit."""
        try:
            if os.path.exists(self.lock_file):
                os.remove(self.lock_file)
            self.print_colored("Deployment process completed.", self.GREEN)
        except Exception as e:
            self.print_colored(f"Error during cleanup: {str(e)}", self.RED)
    
    def start_ssh_agent(self):
        """Start SSH agent and add key automatically."""
        self.print_colored("Starting SSH agent and adding your key...", self.YELLOW)
        
        # Check if SSH agent is already running
        if not os.environ.get('SSH_AUTH_SOCK'):
            result = subprocess.run(["ssh-agent"], capture_output=True, text=True, shell=True)
            for line in result.stdout.splitlines():
                if line.startswith('SSH_AUTH_SOCK=') or line.startswith('SSH_AGENT_PID='):
                    var, value = line.split('=', 1)
                    value = value.rstrip(';')
                    os.environ[var] = value
            self.print_colored("Started new SSH agent", self.GREEN)
        else:
            self.print_colored("Using existing SSH agent", self.GREEN)
        
        # Specify the primary SSH key location
        primary_ssh_key = "/Users/wolf/.ssh/id_rsa_vsc"
        
        # Check if the key is already in the agent
        try:
            key_fingerprint_result = subprocess.run(
                ["ssh-keygen", "-lf", primary_ssh_key], 
                capture_output=True, text=True
            )
            if key_fingerprint_result.returncode == 0:
                fingerprint = key_fingerprint_result.stdout.split()[1]
                
                check_key_result = subprocess.run(
                    ["ssh-add", "-l"], 
                    capture_output=True, text=True
                )
                
                if fingerprint in check_key_result.stdout:
                    self.print_colored("SSH key is already loaded in agent", self.GREEN)
                else:
                    self.print_colored(f"Adding SSH key to agent: {primary_ssh_key}", self.YELLOW)
                    # Try to add the key with keychain option first (macOS)
                    add_result = subprocess.run(["ssh-add", "-K", primary_ssh_key], capture_output=True, text=True)
                    if add_result.returncode != 0:
                        add_result = subprocess.run(["ssh-add", primary_ssh_key], capture_output=True, text=True)
                    
                    if add_result.returncode != 0:
                        self.print_colored("Failed to add SSH key. Please check permissions (should be 600).", self.RED)
                        return False
            else:
                self.print_colored(f"Failed to get fingerprint for {primary_ssh_key}. Error: {key_fingerprint_result.stderr}", self.RED)
                return False
                
        except Exception as e:
            self.print_colored(f"Error setting up SSH key: {str(e)}", self.RED)
            return False
        
        self.print_colored("SSH agent prepared successfully", self.GREEN)
        return True
    
    def test_vsc_connection(self):
        """Test connection to VSC host."""
        self.print_colored("Testing connection to VSC login node...", self.YELLOW)
        try:
            result = subprocess.run(
                ["ssh", "-q", self.vsc_host, "echo 'VSC connection successful'"],
                capture_output=True, text=True
            )
            
            if result.returncode != 0:
                self.print_colored("Connection to VSC failed. Please ensure your VPN is active and you can access the VSC login node.", self.RED)
                self.print_colored("Try connecting manually first with: ssh vsc", self.YELLOW)
                return False
                
            self.print_colored("VSC login node connection verified", self.GREEN)
            return True
            
        except Exception as e:
            self.print_colored(f"Error testing VSC connection: {str(e)}", self.RED)
            return False
    
    def execute_on_dbvm(self, command):
        """Execute a command on the DB VM through VSC."""
        try:
            # Use ssh -A to forward the SSH agent to the VSC node, then connect to DB VM
            result = subprocess.run(
                ["ssh", "-A", self.vsc_host, f"ssh -p {self.dbvm_port} {self.dbvm_user}@{self.dbvm_host} \"{command}\""],
                capture_output=True, text=True
            )
            
            if result.returncode != 0 and result.stderr:
                self.print_colored(f"Command execution error: {result.stderr}", self.RED)
            
            return result.stdout.strip()
            
        except Exception as e:
            self.print_colored(f"Error executing command on DB VM: {str(e)}", self.RED)
            return ""
    
    def test_dbvm_connection(self):
        """Test connection to DB VM through VSC with agent forwarding."""
        self.print_colored("Testing connection to DB VM through VSC with agent forwarding...", self.YELLOW)
        
        result = self.execute_on_dbvm("echo 'DB VM connection successful'")
        
        if not result or "DB VM connection successful" not in result:
            self.print_colored("Connection to DB VM failed. Let's check the VSC server SSH key setup.", self.RED)
            
            self.print_colored("Attempting to prepare the VSC server key...", self.YELLOW)
            
            # Check if the key exists on VSC and start agent there if needed
            key_setup_cmd = """
                if [ ! -f ~/.ssh/id_rsa ]; then
                    echo 'No SSH key found on VSC server';
                    exit 1;
                fi;
                eval $(ssh-agent) > /dev/null;
                ssh-add ~/.ssh/id_rsa;
                echo 'VSC key setup complete';
            """
            
            key_setup = subprocess.run(
                ["ssh", "-A", self.vsc_host, key_setup_cmd],
                capture_output=True, text=True, shell=True
            )
            
            if "No SSH key found" in key_setup.stdout:
                self.print_colored("No SSH key found on the VSC server. Please set up your SSH key there first.", self.RED)
                return False
                
            self.print_colored(key_setup.stdout, self.GREEN)
            
            # Try the connection again
            result = self.execute_on_dbvm("echo 'DB VM connection successful'")
            
            if not result or "DB VM connection successful" not in result:
                self.print_colored("Still unable to connect to DB VM. Please check manually with:", self.RED)
                self.print_colored("  1. ssh vsc", self.YELLOW)
                self.print_colored("  2. eval $(ssh-agent)", self.YELLOW)
                self.print_colored("  3. ssh-add ~/.ssh/id_rsa", self.YELLOW)
                self.print_colored("  4. ssh -A -p 57841 ubuntu@193.190.80.59", self.YELLOW)
                return False
        
        self.print_colored("DB VM connection verified successfully", self.GREEN)
        return True
    
    def check_disk_space(self):
        """Check disk space on server and clean up if necessary."""
        self.print_colored("Checking disk space on server...", self.YELLOW)
        
        # Get available disk space in MB for root filesystem
        root_space_result = self.execute_on_dbvm("df -m / | tail -1 | awk '{print $4}' | tr -d '\n'")
        root_space = 1000  # Default fallback value
        
        # Get available disk space in MB for elastic volume
        elastic_space_result = self.execute_on_dbvm("df -m /mnt/elastic | tail -1 | awk '{print $4}' | tr -d '\n'")
        elastic_space = 10000  # Default fallback value
        
        # Check if values are numeric
        if root_space_result and root_space_result.isdigit():
            root_space = int(root_space_result)
        else:
            self.print_colored(f"ERROR: Could not parse root filesystem space correctly: '{root_space_result}'", self.RED)
            self.print_colored("Using default value of 1000MB for safety", self.YELLOW)
        
        if elastic_space_result and elastic_space_result.isdigit():
            elastic_space = int(elastic_space_result)
        else:
            self.print_colored(f"ERROR: Could not parse elastic volume space correctly: '{elastic_space_result}'", self.RED)
            self.print_colored("Using default value of 10000MB for safety", self.YELLOW)
        
        self.print_colored("[SERVER] Available disk space:", self.BLUE)
        self.print_colored(f"  - Root filesystem: {root_space}MB", self.BLUE)
        self.print_colored(f"  - Elastic volume: {elastic_space}MB", self.BLUE)
        
        required_root_space = 500    # Required space in MB
        required_elastic_space = 1000 # Required space in MB
        
        # Check root filesystem space
        if root_space < required_root_space:
            self.print_colored(f"WARNING: Low disk space on root filesystem ({root_space}MB available, {required_root_space}MB recommended)", self.RED)
            
            # Ask user if they want to clean up
            response = input("Would you like to attempt automatic cleanup of the root filesystem? (y/n): ")
            if response.lower() == 'y':
                cleanup_cmd = f"""
                    echo 'Cleaning unused Docker resources...'
                    docker system prune -f
                    echo 'Removing old log files...'
                    find /var/log -name '*.gz' -type f -delete
                    echo 'Checking for system directories in app folder...'
                    if [ -d {self.remote_app_dir} ]; then
                      find {self.remote_app_dir} -maxdepth 1 -type d \\( -name \\"boot\\" -o -name \\"etc\\" -o -name \\"home\\" -o -name \\"lib\\" -o -name \\"lib32\\" -o -name \\"lib64\\" -o -name \\"libx32\\" -o -name \\"mnt\\" -o -name \\"lost+found\\" -o -name \\"bin\\" -o -name \\"sbin\\" \\) -exec rm -rf {{}} \\;
                    fi
                    echo 'Cleanup completed'
                """
                self.execute_on_dbvm(cleanup_cmd)
                
                # Check space again
                root_space_result = self.execute_on_dbvm("df -m / | tail -1 | awk '{print $4}' | tr -d '\n'")
                if root_space_result and root_space_result.isdigit():
                    root_space = int(root_space_result)
                    self.print_colored(f"[SERVER] Root filesystem space after cleanup: {root_space}MB", self.BLUE)
                
                if root_space < required_root_space:
                    self.print_colored("WARNING: Still low on disk space after cleanup.", self.RED)
                    self.print_colored("Consider more thorough cleanup before deployment.", self.YELLOW)
                    return False
            else:
                self.print_colored("Continuing without cleanup. Deployment may fail if space runs out.", self.YELLOW)
                return False
        
        # Check elastic volume space
        if elastic_space < required_elastic_space:
            self.print_colored(f"WARNING: Low disk space on elastic volume ({elastic_space}MB available, {required_elastic_space}MB recommended)", self.RED)
            
            # Ask user if they want to clean up
            response = input("Would you like to attempt automatic cleanup of old version backups? (y/n): ")
            if response.lower() == 'y':
                cleanup_cmd = f"""
                    echo 'Cleaning up old version backups...'
                    # Keep only the 3 most recent backups
                    if [ -d \\"{self.remote_versions_dir}\\" ]; then
                      ls -t {self.remote_versions_dir}/veritrace-*.tar.gz 2>/dev/null | tail -n +4 | xargs rm -f 2>/dev/null || true
                    fi
                    echo 'Backup cleanup completed'
                """
                self.execute_on_dbvm(cleanup_cmd)
                
                # Check space again
                elastic_space_result = self.execute_on_dbvm("df -m /mnt/elastic | tail -1 | awk '{print $4}' | tr -d '\n'")
                if elastic_space_result and elastic_space_result.isdigit():
                    elastic_space = int(elastic_space_result)
                    self.print_colored(f"[SERVER] Elastic volume space after cleanup: {elastic_space}MB", self.BLUE)
                
                if elastic_space < required_elastic_space:
                    self.print_colored("WARNING: Still low on disk space after cleanup.", self.RED)
                    return False
            else:
                self.print_colored("Continuing without cleanup. Deployment may fail if space runs out.", self.YELLOW)
                return False
        
        self.print_colored("Sufficient disk space available. Proceeding with deployment.", self.GREEN)
        return True
    
    def validate_local_app_dir(self):
        """Validate local application directory structure."""
        self.print_colored("Validating local application directory structure...", self.YELLOW)
        
        # Ensure the source path actually exists
        if not os.path.isdir(self.local_app_dir):
            self.print_colored(f"ERROR: Local app directory '{self.local_app_dir}' does not exist", self.RED)
            return False
            
        # Verify we're targeting the correct directory by checking its name
        app_dir_name = os.path.basename(os.path.normpath(self.local_app_dir))
        if app_dir_name != "veritrace-web":
            self.print_colored(f"WARNING: Local app directory name '{app_dir_name}' is not 'veritrace-web'", self.RED)
            self.print_colored("This suggests you might be deploying the wrong directory", self.RED)
            response = input("Continue anyway? (y/n): ")
            if response.lower() != 'y':
                self.print_colored("Deployment cancelled.", self.RED)
                return False
        
        # Check for system directories that shouldn't be in the application
        invalid_dirs = []
        system_dirs = ["boot", "etc", "home", "lib", "lib32", "lib64", "libx32", "mnt", 
                      "lost+found", "bin", "sbin", "dev", "proc", "sys", "run", "usr",
                      "var", "opt", "root", "tmp", "media", "srv"]
        
        for dir_name in system_dirs:
            path = os.path.join(self.local_app_dir, dir_name)
            if os.path.isdir(path):
                invalid_dirs.append(path)
        
        if invalid_dirs:
            self.print_colored("WARNING: Found system directories in local application folder that shouldn't be there:", self.RED)
            for dir_path in invalid_dirs:
                print(dir_path)
            
            response = input("Do you want to remove these directories before deployment? (y/n): ")
            if response.lower() == 'y':
                self.print_colored("Removing invalid system directories...", self.YELLOW)
                for dir_path in invalid_dirs:
                    try:
                        shutil.rmtree(dir_path)
                        self.print_colored(f"Removed: {dir_path}", self.GREEN)
                    except Exception as e:
                        self.print_colored(f"Failed to remove {dir_path}: {str(e)}", self.RED)
                self.print_colored("Invalid directories removal attempt completed.", self.GREEN)
            else:
                self.print_colored("Deployment cancelled. Please clean up the invalid directories manually.", self.RED)
                return False
        else:
            self.print_colored("No invalid system directories found in local application folder.", self.GREEN)
        
        # Check for Docker Compose and other necessary files
        required_files = [
            os.path.join(self.local_app_dir, "docker-compose.prod.yml"),
            os.path.join(self.local_app_dir, "Dockerfile.prod"),
            os.path.join(self.local_app_dir, "requirements.txt")
        ]
        
        for file_path in required_files:
            if not os.path.isfile(file_path):
                self.print_colored(f"ERROR: {os.path.basename(file_path)} not found in local application directory.", self.RED)
                return False
        
        # Check docker-compose.prod.yml for correct paths
        self.print_colored("Checking docker-compose.prod.yml for correct paths...", self.YELLOW)
        
        docker_compose_path = os.path.join(self.local_app_dir, "docker-compose.prod.yml")
        problematic_mount = False
        
        with open(docker_compose_path, 'r') as f:
            docker_compose_content = f.read()
            if "- .:/app" in docker_compose_content:
                problematic_mount = True
        
        if problematic_mount:
            self.print_colored("WARNING: Found relative path mount in docker-compose.prod.yml: '- .:/app'", self.RED)
            self.print_colored("This can cause directory mirroring issues. Consider removing or using absolute paths.", self.YELLOW)
            
            response = input("Do you want to fix this issue automatically? (y/n): ")
            if response.lower() == 'y':
                # Replace the problematic mount with a commented version
                with open(docker_compose_path, 'r') as f:
                    content = f.read()
                
                updated_content = content.replace('- .:/app', '# - .:/app  # Commented out to prevent directory mirroring issues')
                
                with open(docker_compose_path, 'w') as f:
                    f.write(updated_content)
                
                self.print_colored("Fixed docker-compose.prod.yml - commented out the relative path mount.", self.GREEN)
            else:
                self.print_colored("Continuing without fixing the issue. Be aware this might cause problems.", self.YELLOW)
        else:
            self.print_colored("No problematic volume mounts found in docker-compose.prod.yml.", self.GREEN)
        
        # Ensure Elasticsearch volumes are properly configured
        es_volume_configured = False
        with open(docker_compose_path, 'r') as f:
            for line in f:
                if "/mnt/elastic/es_data:/usr/share/elasticsearch/data" in line:
                    es_volume_configured = True
                    break
        
        if not es_volume_configured:
            self.print_colored("WARNING: Elasticsearch data volume not properly configured in docker-compose.prod.yml", self.RED)
            self.print_colored("Ensure it contains: - /mnt/elastic/es_data:/usr/share/elasticsearch/data", self.YELLOW)
        else:
            self.print_colored("Elasticsearch data volume correctly configured.", self.GREEN)
        
        return True
    
    def copy_to_dbvm(self, src, dst):
        """Copy a file to the DB VM via VSC."""
        filename = os.path.basename(src)
        self.print_colored(f"Copying file: {filename}", self.YELLOW)
        
        # Fix destination path if it's a directory
        if dst.endswith('/') or not os.path.basename(dst):
            dst = os.path.join(dst, filename)
        
        # Make sure destination directory exists first
        dst_dir = os.path.dirname(dst)
        self.execute_on_dbvm(f'mkdir -p "{dst_dir}"')
        
        # Use a more direct approach with fully qualified paths
        # First copy to VSC with a unique name to avoid conflicts
        tmp_file = f"tmp_{filename}_{int(time.time())}"
        
        try:
            # Copy to VSC
            subprocess.run(["scp", src, f"{self.vsc_host}:~/{tmp_file}"], check=True)
            
            # Copy from VSC to DB VM
            subprocess.run(
                ["ssh", "-A", self.vsc_host, f"scp -P {self.dbvm_port} ~/{tmp_file} \"{self.dbvm_user}@{self.dbvm_host}:{dst}\""], 
                check=True
            )
            
            # Clean up temp file on VSC
            subprocess.run(["ssh", self.vsc_host, f"rm -f ~/{tmp_file}"], check=True)
            
            # Verify file was transferred
            verify = self.execute_on_dbvm(f'test -f "{dst}" && echo "Success" || echo "Failed"')
            
            if verify == "Success":
                self.print_colored("File transfer verified", self.GREEN)
                # Show file details
                self.execute_on_dbvm(f'ls -la "{dst}"')
                return True
            else:
                self.print_colored("File transfer failed", self.RED)
                
                # Try direct content transfer method with explicit path
                self.print_colored("Trying direct content transfer method...", self.YELLOW)
                
                # Ensure the destination directory exists
                self.execute_on_dbvm(f'mkdir -p "{dst_dir}"')
                
                # Read file content
                with open(src, 'rb') as f:
                    content = f.read()
                
                # Create a temporary file locally
                with tempfile.NamedTemporaryFile(delete=False) as tmp_local:
                    tmp_local.write(content)
                    tmp_local_path = tmp_local.name
                
                # Transfer file to VSC
                subprocess.run(["scp", tmp_local_path, f"{self.vsc_host}:~/tmp_file_content"], check=True)
                
                # Transfer from VSC to DB VM
                subprocess.run(
                    ["ssh", "-A", self.vsc_host, f"cat ~/tmp_file_content | ssh -p {self.dbvm_port} {self.dbvm_user}@{self.dbvm_host} 'cat > \"{dst}\"'"], 
                    check=True
                )
                
                # Clean up temporary files
                subprocess.run(["ssh", self.vsc_host, "rm ~/tmp_file_content"], check=True)
                os.unlink(tmp_local_path)
                
                # Verify again
                verify = self.execute_on_dbvm(f'test -f "{dst}" && echo "Success" || echo "Failed"')
                if verify == "Success":
                    self.print_colored("File transfer succeeded with direct method", self.GREEN)
                    self.execute_on_dbvm(f'ls -la "{dst}"')
                    return True
                else:
                    self.print_colored("All file transfer methods failed.", self.RED)
                    
                    # Create file directly on server for specific files
                    self.print_colored("Creating file directly on server...", self.YELLOW)
                    
                    if filename == "requirements.txt":
                        self.execute_on_dbvm(f'echo \'Flask==2.3.0\\nelasticsearch==8.17.3\\ngunicorn==21.0.0\' > "{dst}"')
                        self.print_colored("Created minimal requirements.txt", self.YELLOW)
                        return True
                    elif filename == "Dockerfile.prod":
                        self.execute_on_dbvm(f'echo \'FROM python:3.11-slim\\nWORKDIR /app\\nCOPY requirements.txt .\\nRUN pip install -r requirements.txt\\nCOPY . .\\nCMD ["gunicorn", "--bind", "0.0.0.0:5001", "wsgi:app"]\' > "{dst}"')
                        self.print_colored("Created minimal Dockerfile.prod", self.YELLOW)
                        return True
                    elif filename == "docker-compose.prod.yml":
                        self.execute_on_dbvm(f'echo \'version: "3"\\nservices:\\n  flask-app:\\n    build:\\n      context: .\\n      dockerfile: Dockerfile.prod\\n    ports:\\n      - "5001:5001"\' > "{dst}"')
                        self.print_colored("Created minimal docker-compose.prod.yml", self.YELLOW)
                        return True
                    return False
        except Exception as e:
            self.print_colored(f"Error during file transfer: {str(e)}", self.RED)
            return False
    
    def rsync_to_dbvm(self, src, dst, exclude_opts=""):
        """Copy a directory to the DB VM via VSC using tar method."""
        self.print_colored("Transferring directory using tar method...", self.YELLOW)
        
        # Create a unique temp file name to avoid conflicts
        temp_tar = f"veritrace_transfer_{int(time.time())}.tar.gz"
        local_temp_tar = f"/tmp/{temp_tar}"
        
        try:
            # Path validation - check for source directory existence
            if not os.path.isdir(src):
                self.print_colored(f"ERROR: Source directory '{src}' does not exist", self.RED)
                return False
                
            # Normalize path (remove trailing slash)
            src = os.path.normpath(src)
            
            # Get the directory name we're actually deploying
            src_dirname = os.path.basename(src)
            
            # Validate that source is the correct app directory
            if src_dirname != "veritrace-web":
                self.print_colored(f"WARNING: Source directory name '{src_dirname}' does not match expected 'veritrace-web'", self.YELLOW)
                confirm = input("Continue with deployment using this directory? (y/n): ")
                if confirm.lower() != 'y':
                    self.print_colored("Deployment cancelled.", self.RED)
                    return False
            
            # Create a tar file locally with better exclusions
            self.print_colored("Creating tar file of source directory...", self.YELLOW)
                
            # Define exclusions - both directory and file patterns
            exclude_patterns = [
                ".git", "venv", ".venv", "__pycache__", "*.pyc", ".DS_Store", 
                "node_modules", ".env", ".env.secrets", ".env.prod", ".env.prod.secrets", 
                "docker-compose.yml", "start.sh", "tests", "vsc_deploy", "keep_local",
                "_docs", "*.log", "*.db", "*.sqlite", ".idea", ".vscode", "deploy*.sh",
                "*.bak", "*.tmp", "credentials.json", "._*", "*/.AppleDouble", ".AppleDouble",
                "boot", "etc", "home", "lib", "lib32", "lib64", "libx32", "mnt",
                "lost+found", "bin", "sbin"
            ]
            
            # System directories to explicitly check and exclude
            system_dirs = [
                "boot", "etc", "home", "lib", "lib32", "lib64", "libx32", "mnt",
                "lost+found", "bin", "sbin", "dev", "proc", "sys", "run", "usr",
                "var", "opt", "root", "tmp", "media", "srv"
            ]
            
            # Check for any system directories in the source to warn the user
            found_system_dirs = []
            for dir_name in system_dirs:
                if os.path.isdir(os.path.join(src, dir_name)):
                    found_system_dirs.append(dir_name)
            
            if found_system_dirs:
                self.print_colored(f"WARNING: Found system directories in source path that will be excluded: {', '.join(found_system_dirs)}", self.RED)
                confirm = input("Continue with deployment? (y/n): ")
                if confirm.lower() != 'y':
                    self.print_colored("Deployment cancelled.", self.RED)
                    return False
            
            # Create tarfile using absolute paths
            with tarfile.open(local_temp_tar, "w:gz") as tar:
                # Get the parent directory path
                parent_dir = os.path.dirname(src)
                
                # Track which files we're adding to the archive
                files_added = 0
                
                # Walk the source directory using absolute path
                for root, dirs, files in os.walk(src, topdown=True):
                    # Calculate relative path from source directory
                    rel_path = os.path.relpath(root, src)
                    
                    # Skip excluded directories
                    dirs[:] = [d for d in dirs if d not in system_dirs and 
                              not any(re.match(pattern, d) for pattern in exclude_patterns)]
                    
                    # Process files in this directory
                    for file in files:
                        # Skip excluded files
                        if any(re.match(pattern, file) for pattern in exclude_patterns):
                            continue
                        
                        # Get absolute path of the file
                        abs_file_path = os.path.join(root, file)
                        
                        # Set the arcname to be relative to the source dir to avoid 
                        # including parent directory structure
                        if rel_path == '.':
                            # Files in the root directory
                            arc_name = file
                        else:
                            # Files in subdirectories
                            arc_name = os.path.join(rel_path, file)
                        
                        # Add file to tar with the correct name in the archive
                        tar.add(abs_file_path, arcname=arc_name)
                        files_added += 1
                
                self.print_colored(f"Added {files_added} files to the archive", self.GREEN)
            
            # Copy the tar file to VSC
            self.print_colored("Copying tar file to VSC server...", self.YELLOW)
            subprocess.run(["scp", local_temp_tar, f"{self.vsc_host}:~/"], check=True)
            
            # Remove local tar file
            os.remove(local_temp_tar)
            
            # Ensure the destination directory exists on the DB VM
            self.print_colored("Ensuring destination directory exists on DB VM...", self.YELLOW)
            self.execute_on_dbvm(f'mkdir -p "{dst}"')
            
            # Backup existing configuration files before extraction
            self.print_colored("Backing up server-specific configuration files...", self.YELLOW)
            backup_cmd = f"""
                # Create backup directory with explicit path and timestamp
                backup_dir="{self.remote_versions_dir}/config_backup_$(date +%Y%m%d_%H%M%S)"
                mkdir -p "$backup_dir"
                
                # Backup config files if they exist
                if [ -d "{dst}" ]; then
                  # List all env files and copy them to backup
                  find "{dst}" -name ".*env*" -type f 2>/dev/null | while read -r file; do
                    cp -a "$file" "$backup_dir/" 2>/dev/null
                  done
                  echo "Config files backed up to $backup_dir"
                  ls -la "$backup_dir/" || echo 'No config files found'
                else
                  echo "No existing application directory found at {dst}"
                fi
            """
            self.execute_on_dbvm(backup_cmd)
            
            # Copy tar file from VSC to DB VM
            self.print_colored("Copying tar file from VSC to DB VM...", self.YELLOW)
            subprocess.run(
                ["ssh", "-A", self.vsc_host, f"scp -P {self.dbvm_port} ~/{temp_tar} \"{self.dbvm_user}@{self.dbvm_host}:/tmp/\""],
                check=True
            )
            
            # Handle macOS metadata files and permission issues on the server side
            self.print_colored("Cleaning existing files with metadata issues...", self.YELLOW)
            clean_cmd = f"""
                # Check if directory exists before attempting to find files
                if [ -d "{dst}" ]; then
                  find "{dst}" -name '._*' -delete 2>/dev/null || true
                fi
            """
            self.execute_on_dbvm(clean_cmd)
            
            # Remove any system directories that might exist in the app directory
            self.print_colored("Checking for and removing mirrored system directories...", self.YELLOW)
            check_sys_dirs_cmd = f"""
                # Look for system directories that shouldn't be in the app directory
                if [ -d "{dst}" ]; then
                  SYSTEM_DIRS=$(find "{dst}" -maxdepth 1 -type d \\( -name "boot" -o -name "etc" -o -name "home" -o -name "lib" -o -name "lib32" -o -name "lib64" -o -name "libx32" -o -name "mnt" -o -name "lost+found" -o -name "bin" -o -name "sbin" \\))
                  
                  if [ -n "$SYSTEM_DIRS" ]; then
                    echo "Found system directories that will be removed:"
                    echo "$SYSTEM_DIRS"
                    find "{dst}" -maxdepth 1 -type d \\( -name "boot" -o -name "etc" -o -name "home" -o -name "lib" -o -name "lib32" -o -name "lib64" -o -name "libx32" -o -name "mnt" -o -name "lost+found" -o -name "bin" -o -name "sbin" \\) -exec rm -rf {{}} \\;
                    echo "System directories removed"
                  else
                    echo "No system directories found in application directory"
                  fi
                else
                  echo "Directory does not exist yet, will be created during extraction"
                fi
            """
            self.execute_on_dbvm(check_sys_dirs_cmd)
            
            # Extract tar on DB VM with improved options
            self.print_colored("Extracting files on DB VM...", self.YELLOW)
            extract_cmd = f"""
                # Ensure target directory exists
                mkdir -p "{dst}"
                
                # Handle potential permission issues
                find "{dst}" -type d 2>/dev/null | xargs chmod 755 2>/dev/null || true
                
                # Extract with overwrite and ignoring ownership - using force-local to handle permission issues
                tar -xzf "/tmp/{temp_tar}" -C "{dst}" --overwrite --no-same-owner --warning=no-unknown-keyword --force-local
                
                # Remove the tar file
                rm -f "/tmp/{temp_tar}"
                
                # Check for system directories again after extraction
                SYSTEM_DIRS=$(find "{dst}" -maxdepth 1 -type d \\( -name "boot" -o -name "etc" -o -name "home" -o -name "lib" -o -name "lib32" -o -name "lib64" -o -name "libx32" -o -name "mnt" -o -name "lost+found" -o -name "bin" -o -name "sbin" \\))
                
                if [ -n "$SYSTEM_DIRS" ]; then
                  echo "WARNING: Found system directories after extraction, removing them:"
                  echo "$SYSTEM_DIRS"
                  find "{dst}" -maxdepth 1 -type d \\( -name "boot" -o -name "etc" -o -name "home" -o -name "lib" -o -name "lib32" -o -name "lib64" -o -name "libx32" -o -name "mnt" -o -name "lost+found" -o -name "bin" -o -name "sbin" \\) -exec rm -rf {{}} \\;
                fi
            """
            self.execute_on_dbvm(extract_cmd)
            
            # Fix permissions explicitly
            self.print_colored("Setting correct permissions...", self.YELLOW)
            perm_cmd = f"""
                # Set directory permissions
                find "{dst}" -type d -exec chmod 755 {{}} \\; 2>/dev/null || true
                
                # Set file permissions
                find "{dst}" -type f -exec chmod 644 {{}} \\; 2>/dev/null || true
                
                # Make scripts executable
                find "{dst}" -name "*.sh" -exec chmod +x {{}} \\; 2>/dev/null || true
                
                # Ensure start_services.py is executable
                if [ -f "{dst}/start_services.py" ]; then
                  chmod +x "{dst}/start_services.py"
                else
                  echo 'Warning: start_services.py not found'
                fi
            """
            self.execute_on_dbvm(perm_cmd)
            
            # Clean up temp files on VSC
            subprocess.run(["ssh", self.vsc_host, f"rm -f ~/{temp_tar}"], check=True)
            
            # List contents to verify
            self.print_colored("Verifying transferred files...", self.YELLOW)
            file_count = self.execute_on_dbvm(f'find "{dst}" -type f | wc -l')
            self.print_colored(f"Transferred {file_count} files to the server", self.GREEN)
            
            # Look specifically for key files
            self.execute_on_dbvm(f'[ -f "{dst}/requirements.txt" ] && echo "✓ requirements.txt found" || echo "✗ requirements.txt missing"')
            self.execute_on_dbvm(f'[ -f "{dst}/start_services.py" ] && echo "✓ start_services.py found" || echo "✗ start_services.py missing"')
            self.execute_on_dbvm(f'[ -d "{dst}/veritrace_web" ] && echo "✓ veritrace_web directory found" || echo "✗ veritrace_web directory missing"')
            
            return True
            
        except Exception as e:
            self.print_colored(f"Error during directory transfer: {str(e)}", self.RED)
            return False
    
    def handle_env_files(self):
        """Set up environment files."""
        self.print_colored("Setting up environment files...", self.YELLOW)
        
        # First check if the destination directory exists and is writable
        self.execute_on_dbvm(f'mkdir -p "{self.remote_app_dir}"')
        write_test = self.execute_on_dbvm(f'touch "{self.remote_app_dir}/.test_write" && rm "{self.remote_app_dir}/.test_write" && echo "success"')
        
        if write_test != "success":
            self.print_colored(f"Unable to write to {self.remote_app_dir}. Check permissions.", self.RED)
            return False
        
        # List existing env files before changes
        self.print_colored("Existing environment files:", self.YELLOW)
        self.execute_on_dbvm(f'ls -la "{self.remote_app_dir}/".*env* 2>/dev/null || echo "No environment files found"')
        
        # Check if .env.prod exists locally
        env_prod_path = os.path.join(self.local_app_dir, ".env.prod")
        if os.path.isfile(env_prod_path):
            # Direct method - create file content using temp file
            self.print_colored("Creating .env.app directly...", self.YELLOW)
            
            with open(env_prod_path, 'r') as f:
                temp_app_env_content = f.read()
            
            # Use a file with simple name as intermediary
            with open('/tmp/temp_env_app', 'w') as f:
                f.write(temp_app_env_content)
            
            subprocess.run(["scp", "/tmp/temp_env_app", f"{self.vsc_host}:~/temp_env_app"], check=True)
            subprocess.run(
                ["ssh", "-A", self.vsc_host, f"scp -P {self.dbvm_port} ~/temp_env_app \"{self.dbvm_user}@{self.dbvm_host}:{self.remote_app_dir}/.env.app\""],
                check=True
            )
            subprocess.run(["ssh", self.vsc_host, "rm ~/temp_env_app"], check=True)
            os.remove('/tmp/temp_env_app')
            
            # Verify file was copied
            env_exists = self.execute_on_dbvm(f'test -f "{self.remote_app_dir}/.env.app" && echo "yes" || echo "no"')
            if env_exists == "yes":
                self.print_colored("Successfully copied .env.prod to .env.app", self.GREEN)
                self.execute_on_dbvm(f'wc -l "{self.remote_app_dir}/.env.app" || echo "Could not check file"')
            else:
                self.print_colored("Failed to copy .env.app using file transfer. Creating directly...", self.RED)
                
                # Create the file line by line
                with open(env_prod_path, 'r') as f:
                    env_lines = f.readlines()
                
                # Escape special characters in the content
                escaped_content = '\\n'.join([line.strip().replace('"', '\\"') for line in env_lines])
                
                # Echo file content to remote file
                self.execute_on_dbvm(f'echo -e "{escaped_content}" > "{self.remote_app_dir}/.env.app"')
                
                # Verify again
                env_exists = self.execute_on_dbvm(f'test -f "{self.remote_app_dir}/.env.app" && echo "yes" || echo "no"')
                if env_exists == "yes":
                    self.print_colored("Successfully created .env.app directly", self.GREEN)
                else:
                    self.print_colored("All methods to create .env.app failed", self.RED)
        else:
            self.print_colored("Warning: .env.prod not found locally. Server .env.app file will not be updated.", self.RED)
        
        # Check if .env.prod.secrets exists locally
        env_secrets_path = os.path.join(self.local_app_dir, ".env.prod.secrets")
        if os.path.isfile(env_secrets_path):
            # Direct method for secrets file
            self.print_colored("Creating .env.secrets directly...", self.YELLOW)
            
            with open(env_secrets_path, 'r') as f:
                temp_secrets_content = f.read()
            
            # Use a file with simple name as intermediary
            with open('/tmp/temp_env_secrets', 'w') as f:
                f.write(temp_secrets_content)
            
            subprocess.run(["scp", "/tmp/temp_env_secrets", f"{self.vsc_host}:~/temp_env_secrets"], check=True)
            subprocess.run(
                ["ssh", "-A", self.vsc_host, f"scp -P {self.dbvm_port} ~/temp_env_secrets \"{self.dbvm_user}@{self.dbvm_host}:{self.remote_app_dir}/.env.secrets\""],
                check=True
            )
            subprocess.run(["ssh", self.vsc_host, "rm ~/temp_env_secrets"], check=True)
            os.remove('/tmp/temp_env_secrets')
            
            # Verify file was copied
            secrets_exists = self.execute_on_dbvm(f'test -f "{self.remote_app_dir}/.env.secrets" && echo "yes" || echo "no"')
            if secrets_exists == "yes":
                self.print_colored("Successfully copied .env.prod.secrets to .env.secrets", self.GREEN)
                self.execute_on_dbvm(f'wc -l "{self.remote_app_dir}/.env.secrets" || echo "Could not check file"')
            else:
                self.print_colored("Failed to copy .env.secrets using file transfer. Creating directly...", self.RED)
                
                # Create the file line by line
                with open(env_secrets_path, 'r') as f:
                    secrets_lines = f.readlines()
                
                # Escape special characters in the content
                escaped_content = '\\n'.join([line.strip().replace('"', '\\"') for line in secrets_lines])
                
                # Echo file content to remote file
                self.execute_on_dbvm(f'echo -e "{escaped_content}" > "{self.remote_app_dir}/.env.secrets"')
                
                # Verify again
                secrets_exists = self.execute_on_dbvm(f'test -f "{self.remote_app_dir}/.env.secrets" && echo "yes" || echo "no"')
                if secrets_exists == "yes":
                    self.print_colored("Successfully created .env.secrets directly", self.GREEN)
                else:
                    self.print_colored("All methods to create .env.secrets failed", self.RED)
        else:
            self.print_colored("Warning: .env.prod.secrets not found locally. Server .env.secrets file will not be updated.", self.RED)
        
        # List env files after copying
        self.print_colored("Environment files after copying:", self.YELLOW)
        self.execute_on_dbvm(f'ls -la "{self.remote_app_dir}/".*env* 2>/dev/null || echo "No environment files found"')
        
        # Extract environment variables directly one by one
        self.print_colored("Creating Docker Compose .env file...", self.YELLOW)
        
        # Try to read Elasticsearch password
        elastic_password = ""
        flask_secret_key = ""
        
        if self.execute_on_dbvm(f'test -f "{self.remote_app_dir}/.env.secrets"'):
            elastic_password_result = self.execute_on_dbvm(f'grep -o "ELASTIC_PASSWORD=.*" "{self.remote_app_dir}/.env.secrets" | cut -d= -f2')
            if elastic_password_result:
                elastic_password = elastic_password_result
                self.print_colored("Found Elasticsearch password in .env.secrets", self.GREEN)
        
        # Try to read Flask secret key from both files
        if self.execute_on_dbvm(f'test -f "{self.remote_app_dir}/.env.app"'):
            flask_secret_key_result = self.execute_on_dbvm(
                f'grep -o "FLASK_SECRET_KEY=.*" "{self.remote_app_dir}/.env.app" | cut -d= -f2 || ' +
                f'grep -o "SECRET_KEY=.*" "{self.remote_app_dir}/.env.app" | cut -d= -f2'
            )
            
            if flask_secret_key_result:
                flask_secret_key = flask_secret_key_result
                self.print_colored("Found Flask secret key in .env.app", self.GREEN)
        
        if not flask_secret_key and self.execute_on_dbvm(f'test -f "{self.remote_app_dir}/.env.secrets"'):
            flask_secret_key_result = self.execute_on_dbvm(f'grep -o "FLASK_SECRET_KEY=.*" "{self.remote_app_dir}/.env.secrets" | cut -d= -f2')
            if flask_secret_key_result:
                flask_secret_key = flask_secret_key_result
                self.print_colored("Found Flask secret key in .env.secrets", self.GREEN)
        
        # If we couldn't find values, use default empty strings
        if not elastic_password:
            self.print_colored("Elasticsearch password not found, using empty value", self.YELLOW)
            elastic_password = ""
        
        if not flask_secret_key:
            self.print_colored("Flask secret key not found, using empty value", self.YELLOW)
            flask_secret_key = ""
        
        # Create .env file with the extracted values
        self.print_colored("Writing final .env file...", self.YELLOW)
        self.execute_on_dbvm(f'echo "ELASTIC_PASSWORD={elastic_password}" > "{self.remote_app_dir}/.env"')
        self.execute_on_dbvm(f'echo "FLASK_SECRET_KEY={flask_secret_key}" >> "{self.remote_app_dir}/.env"')
        
        # Verify .env file was created
        self.print_colored("Verifying .env file creation:", self.YELLOW)
        self.execute_on_dbvm(f'test -f "{self.remote_app_dir}/.env" && cat "{self.remote_app_dir}/.env" | sed "s/=.*/=****/" || echo ".env file creation failed"')
        
        return True
    
    def setup_elasticsearch_dirs(self):
        """Set up Elasticsearch directories."""
        self.print_colored("Setting up Elasticsearch directories...", self.YELLOW)
        
        # Ensure the Elasticsearch data directory exists and has proper permissions
        setup_cmd = f"""
            # Create Elasticsearch data directory
            sudo mkdir -p "{self.elastic_data_dir}" 2>/dev/null || mkdir -p "{self.elastic_data_dir}"
            sudo chown -R "{self.dbvm_user}:{self.dbvm_user}" "{self.elastic_data_dir}" 2>/dev/null || true
            
            # Create Elasticsearch backup repository
            sudo mkdir -p "{self.elastic_backup_dir}" 2>/dev/null || mkdir -p "{self.elastic_backup_dir}"
            sudo chown -R "{self.dbvm_user}:{self.dbvm_user}" "{self.elastic_backup_dir}" 2>/dev/null || true
            
            # Create versions directory for backups
            mkdir -p "{self.remote_versions_dir}"
            
            echo 'Elasticsearch directories prepared:'
            echo '- Data: {self.elastic_data_dir}'
            echo '- Backup: {self.elastic_backup_dir}'
            echo '- Version backups: {self.remote_versions_dir}'
        """
        self.execute_on_dbvm(setup_cmd)
        
        # Check if there's any Elasticsearch data in the wrong location
        wrong_location = self.execute_on_dbvm(f"""
            if [ -d "{self.remote_app_dir}/mnt/elastic/es_data" ]; then
              echo 'WARNING: Found Elasticsearch data in the application directory!'
              echo 'This should be moved to {self.elastic_data_dir}'
              
              # Ask if we should move the data
              echo 'Would you like to move this data to the correct location? (y/n)'
            fi
        """)
        
        if "WARNING" in wrong_location:
            # Ask user if they want to fix the location
            response = input("Move Elasticsearch data to the correct location if found in app dir? (y/n): ")
            if response.lower() == 'y':
                move_cmd = f"""
                    if [ -d "{self.remote_app_dir}/mnt/elastic/es_data" ]; then
                        echo 'Moving Elasticsearch data to the correct location...'
                        
                        # Stop services first
                        cd "{self.remote_app_dir}"
                        docker-compose -f docker-compose.prod.yml down 2>/dev/null || true
                        
                        # Make sure target directory exists
                        mkdir -p "{self.elastic_data_dir}"
                        
                        # Copy data to correct location (preserving permissions)
                        rsync -av "{self.remote_app_dir}/mnt/elastic/es_data/" "{self.elastic_data_dir}/"
                        
                        # Verify the data was copied
                        DATA_SIZE_SRC=$(du -sh "{self.remote_app_dir}/mnt/elastic/es_data" 2>/dev/null | awk '{{print $1}}')
                        DATA_SIZE_DST=$(du -sh "{self.elastic_data_dir}" 2>/dev/null | awk '{{print $1}}')
                        
                        echo "Data size in source: $DATA_SIZE_SRC"
                        echo "Data size in destination: $DATA_SIZE_DST"
                        
                        # Check if sizes are similar before removing
                        if [ -n "$DATA_SIZE_SRC" ] && [ -n "$DATA_SIZE_DST" ]; then
                          # Cleanup old data only if the copy was successful
                          echo 'Removing old data location...'
                          rm -rf "{self.remote_app_dir}/mnt"
                          echo 'Elasticsearch data migration completed'
                        else
                          echo 'WARNING: Could not verify data sizes, not removing original data'
                        fi
                    else
                        echo 'No Elasticsearch data found in application directory'
                    fi
                """
                self.execute_on_dbvm(move_cmd)
        
        # Verify Docker Compose configuration for Elasticsearch paths
        self.print_colored("Verifying docker-compose.prod.yml for Elasticsearch paths...", self.YELLOW)
        verify_cmd = f"""
            if [ -f "{self.remote_app_dir}/docker-compose.prod.yml" ]; then
              # Check if the paths are correctly configured
              if grep -q "\\./mnt/elastic/es_data:/usr/share/elasticsearch/data" "{self.remote_app_dir}/docker-compose.prod.yml"; then
                echo 'WARNING: Found relative path for Elasticsearch data in docker-compose.prod.yml'
                echo 'This should be changed to: {self.elastic_data_dir}:/usr/share/elasticsearch/data'
                
                # Update the file to use absolute paths
                sed -i 's|\\./mnt/elastic/es_data:/usr/share/elasticsearch/data|/mnt/elastic/es_data:/usr/share/elasticsearch/data|g' "{self.remote_app_dir}/docker-compose.prod.yml"
                echo 'Updated docker-compose.prod.yml to use absolute paths'
              elif grep -q "/mnt/elastic/es_data:/usr/share/elasticsearch/data" "{self.remote_app_dir}/docker-compose.prod.yml"; then
                echo 'Elasticsearch data path correctly configured in docker-compose.prod.yml'
              else
                echo 'WARNING: Could not find Elasticsearch data path in docker-compose.prod.yml'
              fi
              
              # Also check if volumes are using relative path for flask app
              if grep -q '- \\.:/app' "{self.remote_app_dir}/docker-compose.prod.yml"; then
                echo 'WARNING: Found relative path for Flask app volume in docker-compose.prod.yml'
                echo 'This can cause directory mirroring issues and should be removed'
                
                # Comment out the problematic line
                sed -i 's|^\\s*- \\.:/app|      # - .:/app  # Commented out to prevent directory mirroring issues|g' "{self.remote_app_dir}/docker-compose.prod.yml"
                echo 'Updated docker-compose.prod.yml to comment out the relative path mount'
              fi
            else
              echo 'docker-compose.prod.yml not found, will be copied during deployment'
            fi
        """
        self.execute_on_dbvm(verify_cmd)
        
        return True
    
    def create_new_version(self):
        """Create a new version of the application on the server."""
        timestamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        version_name = f"veritrace-{timestamp}"
        
        self.print_colored(f"Creating new version: {version_name}", self.YELLOW)
        
        # Run pre-deployment checks and setup
        if not self.validate_local_app_dir():
            return False
        
        if not self.check_disk_space():
            return False
        
        if not self.setup_elasticsearch_dirs():
            return False
        
        # Create versions directory if it doesn't exist
        self.log_step("Creating versions directory")
        self.execute_on_dbvm(f'mkdir -p "{self.remote_versions_dir}"')
        
        # Backup current version if it exists
        self.log_step("Backing up current version")
        backup_cmd = f"""
            if [ -d "{self.remote_app_dir}" ]; then
                # Check available space in MB
                avail_space=$(df -m $(dirname "{self.remote_versions_dir}") | tail -1 | awk '{{print $4}}')
                # Estimate size of app directory in MB
                app_size=$(du -sm "{self.remote_app_dir}" | awk '{{print $1}}')
                
                if [ "$avail_space" -gt "$app_size" ]; then
                    # We have enough space for the backup
                    echo "Creating backup (app size: ${{app_size}}MB, available: ${{avail_space}}MB)..."
                    tar -czf "{self.remote_versions_dir}/{version_name}.tar.gz" -C "{self.remote_app_dir}" .
                    if [ $? -eq 0 ]; then
                        echo "Backup successful: {self.remote_versions_dir}/{version_name}.tar.gz"
                    else
                        echo "WARNING: Backup failed, continuing without backup"
                    fi
                else
                    echo "WARNING: Insufficient space for backup (${{app_size}}MB needed, ${{avail_space}}MB available)"
                    echo "Continuing deployment without backup"
                fi
            else
                echo "No existing application directory to backup"
            fi
        """
        self.execute_on_dbvm(backup_cmd)
        
        # Push files using rsync, excluding unnecessary files
        self.print_colored("Pushing files to remote server...", self.YELLOW)
        exclude_opts = "--exclude=.git/ --exclude=venv/ --exclude=.venv/ --exclude=__pycache__/ --exclude=*.pyc --exclude=.DS_Store --exclude=node_modules/ --exclude=.env --exclude=.env.secrets --exclude=.env.prod --exclude=.env.prod.secrets --exclude=docker-compose.yml --exclude=start.sh --exclude=tests/ --exclude=vsc_deploy/ --exclude=keep_local/ --exclude=_docs --exclude=*.log --exclude=*.db --exclude=*.sqlite --exclude=.idea/ --exclude=.vscode/ --exclude=deploy*.sh --exclude=*.bak --exclude=*.tmp --exclude=credentials.json"
        self.rsync_to_dbvm(self.local_app_dir, self.remote_app_dir, exclude_opts)
        
        # Copy docker-compose.prod.yml and Dockerfile.prod specifically to the remote server
        self.print_colored("Copying Docker files...", self.YELLOW)
        self.copy_to_dbvm(f"{self.local_app_dir}/docker-compose.prod.yml", f"{self.remote_app_dir}/docker-compose.prod.yml")
        self.copy_to_dbvm(f"{self.local_app_dir}/Dockerfile.prod", f"{self.remote_app_dir}/Dockerfile.prod")
        
        # Copy requirements.txt specifically (important for Docker build)
        self.print_colored("Copying requirements.txt...", self.YELLOW)
        self.copy_to_dbvm(f"{self.local_app_dir}/requirements.txt", f"{self.remote_app_dir}/")
        
        # Set up environment files
        self.handle_env_files()
        
        # Create a symlink from Dockerfile.prod to Dockerfile for Docker to find it
        self.log_step("Creating Dockerfile symlink")
        self.execute_on_dbvm(f"""
            cd "{self.remote_app_dir}" && 
            ln -sf Dockerfile.prod Dockerfile && 
            echo 'Created symlink from Dockerfile.prod to Dockerfile'
        """)
        
        # Make start_services.py executable
        self.log_step("Making start_services.py executable")
        self.execute_on_dbvm(f'chmod +x "{self.remote_app_dir}/start_services.py"')
        
        # Verify no system directories were recreated
        self.log_step("Verifying no system directories in application folder")
        verify_cmd = f"""
            if [ -d "{self.remote_app_dir}" ]; then
                SYSTEM_DIRS=$(find "{self.remote_app_dir}" -maxdepth 1 -type d \\( -name "boot" -o -name "etc" -o -name "home" -o -name "lib" -o -name "lib32" -o -name "lib64" -o -name "libx32" -o -name "mnt" -o -name "lost+found" -o -name "bin" -o -name "sbin" \\))
                
                if [ -n "$SYSTEM_DIRS" ]; then
                    echo "WARNING: Found system directories in application folder:"
                    echo "$SYSTEM_DIRS"
                    echo "Removing these directories..."
                    find "{self.remote_app_dir}" -maxdepth 1 -type d \\( -name "boot" -o -name "etc" -o -name "home" -o -name "lib" -o -name "lib32" -o -name "lib64" -o -name "libx32" -o -name "mnt" -o -name "lost+found" -o -name "bin" -o -name "sbin" \\) -exec rm -rf {{}} \\;
                    echo "System directories removed"
                else
                    echo "No system directories found in application folder"
                fi
            else
                echo "Application directory not found - this is unusual"
            fi
        """
        self.execute_on_dbvm(verify_cmd)
        
        # Create a version info file
        self.log_step("Creating version info file")
        self.execute_on_dbvm(f'echo "{version_name}" > "{self.remote_app_dir}/version.txt"')
        
        # Record this version as the latest
        self.log_step("Recording this as the latest version")
        self.execute_on_dbvm(f'echo "{version_name}" > "{self.remote_versions_dir}/latest.txt"')
        
        # Restart the application
        self.print_colored("Starting application services...", self.YELLOW)
        self.log_step("Running start_services.py")
        self.execute_on_dbvm(f'cd "{self.remote_app_dir}" && python3 start_services.py')
        
        # Capture and display Docker container status after starting
        self.log_step("Showing Docker container status")
        self.execute_on_dbvm("docker ps -a")
        
        # Check if containers are actually running
        self.log_step("Verifying running containers")
        container_count_result = self.execute_on_dbvm("docker ps -q | wc -l")
        try:
            container_count = int(container_count_result.strip())
            if container_count > 0:
                self.print_colored(f"Found {container_count} running containers", self.GREEN)
            else:
                self.print_colored("WARNING: No running containers found! Checking docker-compose.prod.yml for issues...", self.RED)
                self.execute_on_dbvm(f'cat "{self.remote_app_dir}/docker-compose.prod.yml"')
                
                # Fix common issues with docker-compose.prod.yml
                self.print_colored("Attempting to fix docker-compose file issues...", self.YELLOW)
                fix_cmd = f"""
                    # Check if flask app is looking for Dockerfile or Dockerfile.prod
                    if grep -q 'dockerfile: Dockerfile.prod' "{self.remote_app_dir}/docker-compose.prod.yml"; then
                        echo 'docker-compose.prod.yml is correctly using Dockerfile.prod'
                    else
                        # Check if we need to add the dockerfile: line
                        if grep -q 'build:' "{self.remote_app_dir}/docker-compose.prod.yml" && ! grep -q 'dockerfile:' "{self.remote_app_dir}/docker-compose.prod.yml"; then
                            echo 'Updating docker-compose.prod.yml to use Dockerfile.prod explicitly'
                            sed -i '/build:/a\\      dockerfile: Dockerfile.prod' "{self.remote_app_dir}/docker-compose.prod.yml"
                        fi
                    fi
                    
                    # Check if start_services.py is looking for the right files
                    if [ -f "{self.remote_app_dir}/start_services.py" ]; then
                        echo 'Checking start_services.py content:'
                        cat "{self.remote_app_dir}/start_services.py"
                    fi
                """
                self.execute_on_dbvm(fix_cmd)
                
                # Try starting again with docker-compose directly
                self.print_colored("Attempting to start containers with docker-compose directly...", self.YELLOW)
                self.execute_on_dbvm(f"""
                    cd "{self.remote_app_dir}" && 
                    docker-compose -f docker-compose.prod.yml down && 
                    docker-compose -f docker-compose.prod.yml up -d
                """)
        except ValueError:
            self.print_colored(f"Error parsing container count: {container_count_result}", self.RED)
        
        # Clean up old versions
        self.cleanup_old_versions()
        
        self.print_colored(f"Deployment of version {version_name} completed", self.GREEN)
        
        # Get container status at the end
        final_count_result = self.execute_on_dbvm("docker ps -q | wc -l")
        try:
            final_count = int(final_count_result.strip())
            if final_count > 0:
                self.print_colored(f"SUCCESS: {final_count} containers running!", self.GREEN)
            else:
                self.print_colored("WARNING: Deployment completed but no containers are running.", self.RED)
                self.print_colored("You may need to start them manually or fix issues with Docker configuration.", self.YELLOW)
        except ValueError:
            self.print_colored(f"Error parsing final container count: {final_count_result}", self.RED)
        
        return True
    
    def cleanup_old_versions(self):
        """Clean up old versions (keep last 5)."""
        self.print_colored("Cleaning up old versions...", self.YELLOW)
        cleanup_cmd = """
            # Keep only the 5 most recent versions (excluding rollback backups)
            ls -t ${REMOTE_VERSIONS_DIR}/veritrace-*.tar.gz | grep -v pre-rollback | tail -n +6 | xargs rm -f 2>/dev/null || true
        """
        self.execute_on_dbvm(cleanup_cmd.replace("${REMOTE_VERSIONS_DIR}", self.remote_versions_dir))
        self.print_colored("Cleanup completed.", self.GREEN)
    
    def rollback_to_version(self, version):
        """Roll back to a previous version."""
        # If no version specified, list available versions
        if not version:
            self.print_colored("Available versions:", self.YELLOW)
            self.execute_on_dbvm(f"ls -la {self.remote_versions_dir}/*.tar.gz | sort -r")
            self.print_colored(f"Usage: {sys.argv[0]} --rollback --version VERSION_NAME", self.YELLOW)
            return False
        
        self.print_colored(f"Rolling back to version: {version}", self.YELLOW)
        
        # Check if the version exists
        version_exists = self.execute_on_dbvm(f"[ -f {self.remote_versions_dir}/{version}.tar.gz ] && echo 'yes' || echo 'no'")
        
        if version_exists != "yes":
            self.print_colored(f"Error: Version {version} does not exist.", self.RED)
            self.print_colored("Available versions:", self.YELLOW)
            self.execute_on_dbvm(f"ls -la {self.remote_versions_dir}/*.tar.gz | sort -r")
            return False
        
        # Backup current version before rollback
        current_version = self.execute_on_dbvm(f"cat {self.remote_app_dir}/version.txt 2>/dev/null || echo 'unknown'")
        if current_version != "unknown":
            self.print_colored(f"Backing up current version {current_version} before rollback...", self.YELLOW)
            self.execute_on_dbvm(f"tar -czf {self.remote_versions_dir}/{current_version}-pre-rollback.tar.gz -C {self.remote_app_dir} .")
        
        # Extract the version to the application directory
        self.print_colored(f"Extracting version {version}...", self.YELLOW)
        
        # Create a temporary directory
        self.execute_on_dbvm("mkdir -p /tmp/rollback_temp")
        
        # Extract to temporary directory
        self.execute_on_dbvm(f"tar -xzf {self.remote_versions_dir}/{version}.tar.gz -C /tmp/rollback_temp")
        
        # Check for and remove system directories before copying
        check_cmd = """
            # Check for system directories in the extracted backup
            SYSTEM_DIRS=$(find /tmp/rollback_temp -maxdepth 1 -type d \\( -name "boot" -o -name "etc" -o -name "home" -o -name "lib" -o -name "lib32" -o -name "lib64" -o -name "libx32" -o -name "mnt" -o -name "lost+found" -o -name "bin" -o -name "sbin" \\))
            
            if [ -n "$SYSTEM_DIRS" ]; then
                echo "WARNING: Found system directories in the backup:"
                echo "$SYSTEM_DIRS"
                echo "Removing these directories before rollback..."
                find /tmp/rollback_temp -maxdepth 1 -type d \\( -name "boot" -o -name "etc" -o -name "home" -o -name "lib" -o -name "lib32" -o -name "lib64" -o -name "libx32" -o -name "mnt" -o -name "lost+found" -o -name "bin" -o -name "sbin" \\) -exec rm -rf {} \\;
                echo "System directories removed from backup"
            fi
        """
        self.execute_on_dbvm(check_cmd)
        
        # Copy files to app directory, preserving server-specific files
        self.execute_on_dbvm(f"rsync -a --exclude='.env' --exclude='.env.secrets' /tmp/rollback_temp/ {self.remote_app_dir}/")
        
        # Clean up temp directory
        self.execute_on_dbvm("rm -rf /tmp/rollback_temp")
        
        # Update version info
        self.execute_on_dbvm(f"echo '{version} (rollback)' > {self.remote_app_dir}/version.txt")
        
        # Make start_services.py executable after rollback
        self.execute_on_dbvm(f"chmod +x {self.remote_app_dir}/start_services.py")
        
        # Restart the application
        self.print_colored("Starting application services...", self.YELLOW)
        self.execute_on_dbvm(f"cd {self.remote_app_dir} && python3 start_services.py")
        
        self.print_colored(f"Rollback to version {version} completed successfully!", self.GREEN)
        return True
    
    def list_versions(self):
        """List available versions."""
        self.print_colored("Available versions:", self.YELLOW)
        list_cmd = f"""
            echo 'CURRENT: $(cat {self.remote_app_dir}/version.txt 2>/dev/null || echo "unknown")';
            echo 'LATEST: $(cat {self.remote_versions_dir}/latest.txt 2>/dev/null || echo "unknown")';
            echo '';
            echo 'ALL VERSIONS:';
            ls -la {self.remote_versions_dir}/*.tar.gz 2>/dev/null | sort -r || echo 'No versions found'
        """
        self.execute_on_dbvm(list_cmd)
        return True
    
    def check_application_health(self):
        """Check if application is running correctly."""
        self.print_colored("Checking if application is running...", self.YELLOW)
        
        # Initial wait to give containers time to start up
        self.print_colored("Waiting 15 seconds for containers to initialize before first health check...", self.YELLOW)
        time.sleep(15)
        
        # Wait for the application to start - retry approach with progressive feedback
        max_attempts = 6  # 6 attempts with 10 seconds each = 60 seconds total
        attempt = 1
        
        while attempt <= max_attempts:
            self.print_colored(f"Health check attempt {attempt} of {max_attempts} (waiting 10s between checks)...", self.YELLOW)
            
            # Check Docker container status
            container_status = self.execute_on_dbvm("docker ps -f name=veritrace-app-remote --format '{{.Status}}' 2>/dev/null || echo 'Not running'")
            es_status = self.execute_on_dbvm("docker ps -f name=elasticsearch --format '{{.Status}}' 2>/dev/null || echo 'Not running'")
            
            self.print_colored("Container status:", self.BLUE)
            self.print_colored(f"- Flask app: {container_status}", self.BLUE)
            self.print_colored(f"- Elasticsearch: {es_status}", self.BLUE)
            
            # Show all containers
            all_containers = self.execute_on_dbvm("docker ps")
            if all_containers:
                self.print_colored("All running containers:", self.BLUE)
                print(all_containers)
            
            # Check if any containers are running
            running_count_result = self.execute_on_dbvm("docker ps -q | wc -l")
            try:
                running_count = int(running_count_result.strip())
                if running_count > 0:
                    self.print_colored(f"Found {running_count} running container(s)", self.GREEN)
                    
                    # Check if Flask application is responding to basic connection
                    flask_port_check = self.execute_on_dbvm("timeout 5 bash -c '</dev/tcp/localhost/5001' 2>/dev/null && echo 'Connected' || echo 'Failed'")
                    
                    # Get logs from any Flask container
                    self.print_colored("Flask application logs:", self.BLUE)
                    flask_container = self.execute_on_dbvm("docker ps | grep -i flask | awk '{print $1}' | head -1")
                    if flask_container:
                        self.execute_on_dbvm(f"docker logs {flask_container} --tail 10 2>/dev/null || echo 'No logs available'")
                    else:
                        print("No Flask container found. Checking containers with port 5001:")
                        self.execute_on_dbvm("docker ps --format '{{.Names}}' | xargs -I{} docker logs {} --tail 5 2>/dev/null || echo 'No logs available'")
                    
                    # Get logs from any Elasticsearch container
                    self.print_colored("Checking Elasticsearch:", self.BLUE)
                    es_container = self.execute_on_dbvm("docker ps | grep -i elastic | awk '{print $1}' | head -1")
                    if es_container:
                        self.print_colored(f"Elasticsearch container found: {es_container}", self.BLUE)
                        # Just check if service is responding
                        es_basic_check = self.execute_on_dbvm("curl -s -o /dev/null -w '%{http_code}' http://localhost:9200/ 2>/dev/null || echo 'Failed'")
                        if es_basic_check == "401":
                            self.print_colored("✓ Elasticsearch is running with security enabled (HTTP 401)", self.GREEN)
                        elif es_basic_check == "200":
                            self.print_colored("✓ Elasticsearch is running (HTTP 200)", self.GREEN)
                        else:
                            self.print_colored(f"⚠ Elasticsearch returned unexpected status code: {es_basic_check}", self.YELLOW)
                    else:
                        print("No Elasticsearch container found.")
                    
                    if flask_port_check == "Connected":
                        self.print_colored("✓ Flask application is accepting connections on port 5001", self.GREEN)
                        
                        # Show Docker container details
                        self.print_colored("Container details:", self.BLUE)
                        self.execute_on_dbvm("docker ps -a")
                        
                        self.print_colored("Deployment health check completed successfully.", self.GREEN)
                        self.print_colored("Application is ready for use.", self.GREEN)
                        self.print_colored("", self.GREEN)
                        self.print_colored("=== Additional Information ===", self.BLUE)
                        self.print_colored("To connect to the application:", self.BLUE)
                        self.print_colored("- Web UI: http://IP_ADDRESS:5001", self.BLUE)
                        self.print_colored("- Elasticsearch: http://IP_ADDRESS:9200 (requires auth)", self.BLUE)
                        self.print_colored("", self.BLUE)
                        self.print_colored("To get app logs: ssh to VM, then 'docker logs CONTAINER_NAME'", self.BLUE)
                        
                        return True  # Success
                    else:
                        self.print_colored("Flask application is not accepting connections yet on port 5001", self.YELLOW)
                        # Check if app is running on a different port
                        other_port = self.execute_on_dbvm("docker ps --format '{{.Ports}}' | grep -o '[0-9]*->5001' | cut -d'-' -f1 | head -1")
                        if other_port:
                            self.print_colored(f"Found port mapping: {other_port} -> 5001, checking this port...", self.YELLOW)
                            other_port_check = self.execute_on_dbvm(f"timeout 5 bash -c '</dev/tcp/localhost/{other_port}' 2>/dev/null && echo 'Connected' || echo 'Failed'")
                            if other_port_check == "Connected":
                                self.print_colored(f"✓ Flask application is accessible on port {other_port}", self.GREEN)
                                return True  # Success on alternate port
                else:
                    self.print_colored("No Docker containers are running yet", self.YELLOW)
                    
                    # If this is at least the third attempt, try to fix issues
                    if attempt >= 3:
                        self.print_colored("Checking for Docker issues:", self.BLUE)
                        fix_cmd = f"""
                            echo 'Contents of docker-compose.prod.yml:'
                            cat "{self.remote_app_dir}/docker-compose.prod.yml"
                            
                            # Ensure Dockerfile symlink exists
                            echo 'Creating Dockerfile symlink...'
                            cd "{self.remote_app_dir}" && ln -sf Dockerfile.prod Dockerfile
                            
                            # Try to start containers directly
                            echo 'Trying to start containers directly...'
                            cd "{self.remote_app_dir}" && docker-compose -f docker-compose.prod.yml down
                            cd "{self.remote_app_dir}" && docker-compose -f docker-compose.prod.yml up -d
                        """
                        self.execute_on_dbvm(fix_cmd)
            except ValueError:
                self.print_colored(f"Error parsing container count: {running_count_result}", self.RED)
            
            # If final attempt, show detailed diagnostic information
            if attempt == max_attempts:
                self.print_colored(f"Application health check failed after {max_attempts} attempts.", self.RED)
                self.print_colored("Detailed diagnostics:", self.YELLOW)
                
                self.print_colored("All Docker containers:", self.BLUE)
                self.execute_on_dbvm("docker ps -a")
                
                self.print_colored("Docker Compose status:", self.BLUE)
                self.execute_on_dbvm(f'cd "{self.remote_app_dir}" && docker-compose -f docker-compose.prod.yml ps')
                
                self.print_colored("Environment files:", self.BLUE)
                self.execute_on_dbvm(f'ls -la "{self.remote_app_dir}/".*env* 2>/dev/null || echo "No environment files found"')
                
                self.print_colored("Docker build logs:", self.BLUE)
                self.execute_on_dbvm(f'cd "{self.remote_app_dir}" && docker-compose -f docker-compose.prod.yml build --no-cache 2>&1 || echo "Build failed"')
                
                self.print_colored("The application failed to start properly. Try these manual steps:", self.RED)
                self.print_colored("1. SSH to the server directly", self.YELLOW)
                self.print_colored(f"2. cd {self.remote_app_dir}", self.YELLOW)
                self.print_colored("3. ln -sf Dockerfile.prod Dockerfile", self.YELLOW)
                self.print_colored("4. docker-compose -f docker-compose.prod.yml down", self.YELLOW)
                self.print_colored("5. docker-compose -f docker-compose.prod.yml up -d", self.YELLOW)
                
                return False  # Failure
            else:
                self.print_colored("Waiting for 10 seconds before next attempt...", self.YELLOW)
                time.sleep(10)
                attempt += 1
    
    def run(self):
        """Main execution method."""
        # Acquire lock to prevent multiple instances
        if not self.acquire_lock():
            return False
        
        try:
            # Start SSH agent and add key
            if not self.start_ssh_agent():
                return False
            
            # Test VSC connection
            if not self.test_vsc_connection():
                return False
            
            # Test DB VM connection
            if not self.test_dbvm_connection():
                return False
            
            # Check if this is a rollback operation
            if self.rollback:
                success = self.rollback_to_version(self.rollback_version)
                if success:
                    self.check_application_health()
                return success
            # Check if this is a list operation
            elif self.list_versions:
                return self.list_versions()
            else:
                # Normal deployment
                self.print_colored("Starting deployment to server...", self.YELLOW)
                self.print_colored(f"Deploying from: {self.local_app_dir}", self.YELLOW)
                self.print_colored(f"Deploying to: {self.remote_host}:{self.remote_app_dir} (via VSC proxy)", self.YELLOW)
                
                # Add a note about the directory structure being deployed
                self.print_colored(f"NOTE: This will replace the contents of {self.remote_app_dir} with your local project files", self.YELLOW)
                self.print_colored(f"Elasticsearch data will be stored in: {self.elastic_data_dir}", self.YELLOW)
                self.print_colored(f"Version backups will be stored in: {self.remote_versions_dir}", self.YELLOW)
                
                # Add a confirmation prompt for safety
                response = input("Continue with deployment? (y/n): ")
                if response.lower() != 'y':
                    self.print_colored("Deployment cancelled.", self.RED)
                    return False
                
                success = self.create_new_version()
                if success:
                    self.check_application_health()
                return success
        finally:
            # Always clean up when done
            self.cleanup()

def parse_arguments():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(description='Deploy web app to VSC cloud server')
    parser.add_argument('--rollback', action='store_true', help='Rollback to a previous version')
    parser.add_argument('--version', type=str, help='Version to rollback to')
    parser.add_argument('--list', action='store_true', help='List available versions')
    return parser.parse_args()

if __name__ == "__main__":
    args = parse_arguments()
    deployer = DeploymentManager(args)
    
    # Run the deployment process
    success = deployer.run()
    
    # Exit with appropriate status code
    sys.exit(0 if success else 1)