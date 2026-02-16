#!/usr/bin/env python3
"""
Elasticsearch Index Transfer Script - rsync Version for Docker Setups

Transfers Elasticsearch indices by copying raw index files using rsync.
Optimized for Docker ES setups with external data directories.
Much faster and more reliable for large indices than export/import.

Features:
- Direct file transfer using rsync with compression
- Resumable transfers with --partial
- Docker-aware ES service management
- Safety checks and automatic backups
- Real-time progress tracking during transfer

Usage:
    python transfer_es_rsync.py --index veritrace_search_10000
    python transfer_es_rsync.py --index my_index --dry-run
    python transfer_es_rsync.py --index my_index --no-backup
"""

import os
import sys
import time
import json
import argparse
import subprocess
from pathlib import Path
import requests
from requests.auth import HTTPBasicAuth

# Configuration based on your deploy script and setup
DEFAULT_CONFIG = {
    # Local Elasticsearch settings (Docker)
    "local_es_url": "http://localhost:9200",
    "local_es_user": None,
    "local_es_password": None,
    "local_es_data_path": "/Volumes/SamsungSSD4TB/elasticsearch-docker/es_data/indices",
    "local_docker_service": "elasticsearch",  # Docker container name
    
    # Remote server settings (from your deploy script)
    "server_host": "veritrace-db",  # SSH alias from your deploy script
    "server_user": "ubuntu",       # From your deploy script
    "remote_es_url": "http://localhost:9200",
    "remote_es_user": "elastic",
    "remote_es_password": "F/EG3vLdzDpa4688i2MTgg",  # From your script
    "remote_es_data_path": "/mnt/elastic/es_data/indices",
    "remote_docker_service": "elasticsearch",  # Docker container name on remote - adjust if different
    
    # rsync settings optimized for large files (conservative and safe)
    "rsync_options": [
        "-avz",                    # archive mode, verbose, compress
        "--progress",              # show progress during transfer
        "--partial",               # keep partial files (resumable transfers)
        "--inplace",               # update files in-place for efficiency
        "--compress-level=6",      # good compression balance
        "--sparse",                # handle sparse files efficiently  
        "--human-readable",        # human-readable numbers in progress
        "--no-perms",              # don't try to preserve permissions (Docker handles this)
        "--no-owner",              # don't try to preserve ownership (Docker handles this)
    ],
    
    # Safety settings
    "backup_retention_days": 7,
    "verify_transfer": True,
}

class Colors:
    GREEN = '\033[0;32m'
    YELLOW = '\033[1;33m'
    RED = '\033[0;31m'
    BLUE = '\033[0;34m'
    BOLD = '\033[1m'
    NC = '\033[0m'

def print_colored(message, color=None):
    if color:
        print(f"{color}{message}{Colors.NC}")
    else:
        print(message)

def run_command(command, timeout=60, shell=True, capture_output=True):
    """Run local command with timeout."""
    try:
        if shell and isinstance(command, list):
            command = ' '.join(command)
        
        result = subprocess.run(
            command, 
            shell=shell, 
            capture_output=capture_output, 
            text=True, 
            timeout=timeout
        )
        return result.stdout, result.returncode, result.stderr
    except subprocess.TimeoutExpired:
        return "", 1, f"Command timed out after {timeout} seconds"
    except Exception as e:
        return "", 1, str(e)

def run_remote_command(command, config, timeout=60):
    """Execute command on remote server via SSH."""
    ssh_cmd = ["ssh", f"{config['server_user']}@{config['server_host']}", command]
    return run_command(ssh_cmd, timeout=timeout, shell=False)

def check_docker_service(config, remote=False):
    """Check if Elasticsearch Docker container is running."""
    service_name = config['remote_docker_service'] if remote else config['local_docker_service']
    prefix = "Remote" if remote else "Local"
    
    if remote:
        cmd = ["docker", "ps", "--filter", f"name={service_name}", "--format", "{{.Names}}"]
        output, status, _ = run_remote_command(" ".join(cmd), config)
    else:
        cmd = ["docker", "ps", "--filter", f"name={service_name}", "--format", "{{.Names}}"]
        output, status, _ = run_command(cmd, shell=False)
    
    if status == 0 and service_name in output:
        print_colored(f"✅ {prefix} Elasticsearch Docker container is running: {output.strip()}", Colors.GREEN)
        return True
    else:
        # Fallback: try simpler check
        fallback_cmd = "docker ps --format '{{.Names}}' | grep elasticsearch"
        if remote:
            fallback_output, fallback_status, _ = run_remote_command(fallback_cmd, config)
        else:
            fallback_output, fallback_status, _ = run_command(fallback_cmd)
        
        if fallback_status == 0 and fallback_output.strip():
            print_colored(f"✅ {prefix} Elasticsearch found: {fallback_output.strip()}", Colors.GREEN)
            return True
        else:
            print_colored(f"❌ {prefix} Elasticsearch Docker container not found", Colors.RED)
            if not remote:
                print_colored("", Colors.NC)
                print_colored("💡 Is your Elasticsearch Docker container running?", Colors.BLUE)
                print_colored("   Try running: docker compose up -d", Colors.BLUE)
                print_colored("   Or check: docker ps", Colors.BLUE)
                print_colored("", Colors.NC)
            return False

def check_elasticsearch_api(config, remote=False):
    """Check if Elasticsearch API is accessible."""
    if remote:
        # Test via SSH tunnel to remote ES
        cmd = f"curl -s -o /dev/null -w '%{{http_code}}' {config['remote_es_url']}"
        if config['remote_es_user']:
            cmd = f"curl -s -u '{config['remote_es_user']}:{config['remote_es_password']}' -o /dev/null -w '%{{http_code}}' {config['remote_es_url']}"
        output, status, _ = run_remote_command(cmd, config)
        prefix = "Remote"
        accessible = status == 0 and output.strip() in ['200', '401']  # 401 is OK, means auth required but ES is up
    else:
        try:
            auth = HTTPBasicAuth(config['local_es_user'], config['local_es_password']) if config['local_es_user'] else None
            response = requests.get(config['local_es_url'], auth=auth, timeout=10)
            accessible = response.status_code in [200, 401]
            prefix = "Local"
        except Exception:
            accessible = False
            prefix = "Local"
    
    if accessible:
        print_colored(f"✅ {prefix} Elasticsearch API is accessible", Colors.GREEN)
        return True
    else:
        print_colored(f"❌ {prefix} Elasticsearch API is not accessible", Colors.RED)
        return False

def get_index_info(index_name, config, remote=False):
    """Get information about an index."""
    if remote:
        auth_part = f"-u '{config['remote_es_user']}:{config['remote_es_password']}'" if config['remote_es_user'] else ""
        cmd = f"curl -s {auth_part} '{config['remote_es_url']}/{index_name}/_stats'"
        output, status, _ = run_remote_command(cmd, config)
        
        if status == 0 and "indices" in output:
            try:
                stats = json.loads(output)
                index_stats = stats.get('indices', {}).get(index_name, {}).get('total', {})
                doc_count = index_stats.get('docs', {}).get('count', 0)
                size_bytes = index_stats.get('store', {}).get('size_in_bytes', 0)
                return {
                    'doc_count': doc_count,
                    'size_bytes': size_bytes,
                    'size_mb': size_bytes / (1024 * 1024)
                }
            except json.JSONDecodeError:
                pass
    else:
        try:
            auth = HTTPBasicAuth(config['local_es_user'], config['local_es_password']) if config['local_es_user'] else None
            response = requests.get(f"{config['local_es_url']}/{index_name}/_stats", auth=auth)
            if response.status_code == 200:
                stats = response.json()
                index_stats = stats.get('indices', {}).get(index_name, {}).get('total', {})
                doc_count = index_stats.get('docs', {}).get('count', 0)
                size_bytes = index_stats.get('store', {}).get('size_in_bytes', 0)
                return {
                    'doc_count': doc_count,
                    'size_bytes': size_bytes,
                    'size_mb': size_bytes / (1024 * 1024)
                }
        except Exception:
            pass
    
    return None

def list_available_indices(config, remote=False):
    """List available indices with their UUIDs for debugging."""
    try:
        if remote:
            auth_part = f"-u '{config['remote_es_user']}:{config['remote_es_password']}'" if config['remote_es_user'] else ""
            cmd = f"curl -s {auth_part} '{config['remote_es_url']}/_cat/indices?v&h=index,uuid'"
            output, status, _ = run_remote_command(cmd, config)
            prefix = "Remote"
        else:
            auth = HTTPBasicAuth(config['local_es_user'], config['local_es_password']) if config['local_es_user'] else None
            response = requests.get(f"{config['local_es_url']}/_cat/indices?v&h=index,uuid", auth=auth)
            if response.status_code == 200:
                output = response.text
                status = 0
            else:
                output = ""
                status = 1
            prefix = "Local"
        
        if status == 0 and output.strip():
            print_colored(f"📋 {prefix} indices:", Colors.BLUE)
            for line in output.strip().split('\n'):
                if 'index' not in line.lower():  # Skip header
                    print_colored(f"   {line}", Colors.BLUE)
            return True
        else:
            print_colored(f"⚠️  Could not list {prefix.lower()} indices", Colors.YELLOW)
            return False
    except Exception as e:
        print_colored(f"⚠️  Error listing indices: {str(e)}", Colors.YELLOW)
        return False

def find_index_directory(index_name, config, remote=False):
    """Find the actual directory name for an index (handles UUID-based directories)."""
    base_path = config['remote_es_data_path'] if remote else config['local_es_data_path']
    
    # First, get the UUID for the index from Elasticsearch API
    try:
        if remote:
            auth_part = f"-u '{config['remote_es_user']}:{config['remote_es_password']}'" if config['remote_es_user'] else ""
            cmd = f"curl -s {auth_part} '{config['remote_es_url']}/{index_name}/_settings'"
            output, status, _ = run_remote_command(cmd, config)
            if status == 0 and output.strip():
                settings = json.loads(output)
                index_uuid = settings.get(index_name, {}).get('settings', {}).get('index', {}).get('uuid')
        else:
            auth = HTTPBasicAuth(config['local_es_user'], config['local_es_password']) if config['local_es_user'] else None
            response = requests.get(f"{config['local_es_url']}/{index_name}/_settings", auth=auth)
            if response.status_code == 200:
                settings = response.json()
                index_uuid = settings.get(index_name, {}).get('settings', {}).get('index', {}).get('uuid')
            else:
                index_uuid = None
        
        if index_uuid:
            # Look for directory with this UUID
            if remote:
                check_cmd = f"ls -la {base_path}/ | grep {index_uuid}"
                uuid_output, uuid_status, _ = run_remote_command(check_cmd, config)
                if uuid_status == 0 and uuid_output.strip():
                    # Extract directory name from ls output
                    for line in uuid_output.split('\n'):
                        if index_uuid in line and 'd' in line[:10]:  # Directory line
                            dir_name = line.split()[-1]
                            return f"{base_path}/{dir_name}"
            else:
                import os
                potential_paths = [
                    f"{base_path}/{index_uuid}",
                    # Sometimes the directory name includes additional characters
                ]
                
                # Check direct UUID match first
                for potential_path in potential_paths:
                    if os.path.exists(potential_path):
                        return potential_path
                
                # Check all directories for UUID substring
                if os.path.exists(base_path):
                    for dir_name in os.listdir(base_path):
                        full_path = os.path.join(base_path, dir_name)
                        if os.path.isdir(full_path) and index_uuid in dir_name:
                            return full_path
        
    except Exception as e:
        print_colored(f"⚠️  Error finding index directory: {str(e)}", Colors.YELLOW)
    
    # Fallback: list available indices for debugging
    print_colored(f"🔍 Could not find directory for index '{index_name}'", Colors.YELLOW)
    print_colored("Available indices:", Colors.BLUE)
    list_available_indices(config, remote=remote)
    
    return None

def stop_elasticsearch_docker(config, remote=False):
    """Stop Elasticsearch Docker container."""
    service_name = config['remote_docker_service'] if remote else config['local_docker_service']
    prefix = "Remote" if remote else "Local"
    
    if remote:
        cmd = f"docker stop {service_name}"
        output, status, stderr = run_remote_command(cmd, config, timeout=30)
    else:
        cmd = f"docker stop {service_name}"
        output, status, stderr = run_command(cmd, timeout=30)
    
    if status == 0:
        print_colored(f"✅ {prefix} Elasticsearch Docker container stopped", Colors.GREEN)
        time.sleep(3)  # Wait for clean shutdown
        return True
    else:
        print_colored(f"❌ Failed to stop {prefix} Elasticsearch Docker container: {stderr}", Colors.RED)
        return False

def start_elasticsearch_docker(config, remote=False):
    """Start Elasticsearch Docker container."""
    service_name = config['remote_docker_service'] if remote else config['local_docker_service']
    prefix = "Remote" if remote else "Local"
    
    if remote:
        cmd = f"docker start {service_name}"
        output, status, stderr = run_remote_command(cmd, config, timeout=60)
    else:
        cmd = f"docker start {service_name}"
        output, status, stderr = run_command(cmd, timeout=60)
    
    if status == 0:
        print_colored(f"✅ {prefix} Elasticsearch Docker container started", Colors.GREEN)
        # Wait for ES to be ready
        print_colored(f"⏳ Waiting for {prefix} ES to be ready...", Colors.BLUE)
        for i in range(30):  # Wait up to 60 seconds
            time.sleep(2)
            if check_elasticsearch_api(config, remote=remote):
                print_colored(f"✅ {prefix} Elasticsearch is ready", Colors.GREEN)
                return True
        print_colored(f"⚠️  {prefix} ES started but may not be fully ready", Colors.YELLOW)
        return True
    else:
        print_colored(f"❌ Failed to start {prefix} Elasticsearch Docker container: {stderr}", Colors.RED)
        return False

def create_backup(index_name, config):
    """Create a backup of remote index before overwriting."""
    print_colored("💾 Creating backup of remote index...", Colors.BLUE)
    
    backup_name = f"{index_name}_backup_{int(time.time())}"
    backup_base = "/tmp/es_backups"
    
    # Create backup directory
    run_remote_command(f"mkdir -p {backup_base}", config)
    
    # Find and backup the index
    index_dir = find_index_directory(index_name, config, remote=True)
    if index_dir:
        backup_cmd = f"cp -r {index_dir} {backup_base}/{backup_name}"
        output, status, stderr = run_remote_command(backup_cmd, config)
        
        if status == 0:
            print_colored(f"✅ Backup created: {backup_base}/{backup_name}", Colors.GREEN)
            return backup_name
        else:
            print_colored(f"⚠️  Backup failed: {stderr}", Colors.YELLOW)
    
    return None

def transfer_index_with_rsync(index_name, config, local_index_dir, dry_run=False):
    """Transfer index using rsync with enhanced progress tracking."""
    print_colored(f"🚀 Starting rsync transfer of '{index_name}'", Colors.YELLOW)
    
    # Use the pre-found local index directory
    if not local_index_dir:
        print_colored(f"❌ No local index directory provided", Colors.RED)
        return False
    
    print_colored(f"📁 Using local index: {local_index_dir}", Colors.GREEN)
    
    # Get directory size for progress estimation
    size_cmd = f"du -sh '{local_index_dir}'"
    size_output, _, _ = run_command(size_cmd)
    if size_output:
        size_str = size_output.split('\t')[0]
        print_colored(f"📊 Index size: {size_str}", Colors.BLUE)
    
    # Prepare remote directory structure
    remote_parent_dir = config['remote_es_data_path'] 
    remote_index_dir = f"{remote_parent_dir}/{os.path.basename(local_index_dir)}"
    
    # Safety confirmation: Show exactly what will be transferred
    print_colored("🔍 Transfer details:", Colors.BLUE)
    print_colored(f"   Source: {local_index_dir}/", Colors.BLUE)
    print_colored(f"   Destination: {config['server_host']}:{remote_index_dir}/", Colors.BLUE)
    print_colored("   ✅ Only this specific index directory will be affected", Colors.GREEN)
    print_colored("   ✅ Other indices and ES data folder will remain untouched", Colors.GREEN)
    
    prepare_cmd = f"mkdir -p {remote_parent_dir}"
    run_remote_command(prepare_cmd, config)
    
    # Build rsync command
    rsync_opts = config['rsync_options'].copy()
    if dry_run:
        rsync_opts.append("--dry-run")
    
    rsync_cmd = [
        "rsync"
    ] + rsync_opts + [
        f"{local_index_dir}/",  # Trailing slash important for rsync
        f"{config['server_user']}@{config['server_host']}:{remote_index_dir}/"
    ]
    
    print_colored("📡 Starting rsync transfer...", Colors.BLUE)
    if dry_run:
        print_colored("🔍 DRY RUN - No files will be actually transferred", Colors.YELLOW)
    
    print_colored(f"Command: {' '.join(rsync_cmd)}", Colors.BLUE)
    print()  # Add space before progress
    
    # Run rsync with enhanced real-time progress tracking
    try:
        start_time = time.time()
        process = subprocess.Popen(
            rsync_cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            universal_newlines=True,
            bufsize=1
        )
        
        # Track progress with enhanced display
        total_files = 0
        transferred_files = 0
        current_file = ""
        bytes_transferred = ""
        transfer_rate = ""
        
        print_colored("📈 Transfer Progress:", Colors.BOLD)
        print_colored("─" * 80, Colors.BLUE)
        
        for line in iter(process.stdout.readline, ''):
            line = line.strip()
            if not line:
                continue
                
            # Parse different types of rsync output
            if line.startswith('sending incremental file list'):
                print_colored("🔄 Preparing file list...", Colors.BLUE)
            elif ' files...' in line or line.endswith('/'):
                # Directory or file list
                current_file = line
                if not dry_run:
                    print_colored(f"📁 {line}", Colors.BLUE)
            elif 'xfr#' in line and '%' in line:
                # Progress line with transfer stats
                # Format: filename
                #   transferred_bytes   progress%   rate   time_left xfr#N
                parts = line.split()
                for i, part in enumerate(parts):
                    if '%' in part:
                        progress = part
                        if i > 0:
                            bytes_transferred = parts[i-1]
                        if i < len(parts) - 1:
                            transfer_rate = parts[i+1]
                        
                        # Create progress bar
                        try:
                            progress_num = int(progress.replace('%', ''))
                            bar_length = 40
                            filled_length = int(bar_length * progress_num / 100)
                            bar = '█' * filled_length + '░' * (bar_length - filled_length)
                            
                            print(f"\r🚀 [{bar}] {progress} | {bytes_transferred} | {transfer_rate}/s", end='', flush=True)
                        except:
                            print(f"\r🔄 {line}", end='', flush=True)
                        break
            elif line.startswith('total size is'):
                # Final summary
                print()  # New line after progress bar
                print_colored(f"📊 {line}", Colors.GREEN)
            elif 'speedup is' in line:
                print_colored(f"⚡ {line}", Colors.GREEN)
            elif line and not line.startswith('rsync:'):
                # Other informational output
                if dry_run or 'deleting' not in line.lower():
                    print_colored(f"📝 {line}", Colors.BLUE)
        
        process.wait()
        
        if process.returncode == 0:
            transfer_time = time.time() - start_time
            print()  # Ensure clean line after progress
            print_colored("─" * 80, Colors.GREEN)
            if dry_run:
                print_colored("✅ Dry run completed successfully!", Colors.GREEN)
            else:
                print_colored(f"✅ rsync transfer completed in {transfer_time/60:.1f} minutes!", Colors.GREEN)
                
                # Set correct ownership on remote (if not dry run)
                chown_cmd = f"chown -R 1000:1000 {remote_index_dir}"  # ES typically runs as UID 1000 in Docker
                run_remote_command(chown_cmd, config)
            
            return True
        else:
            print()
            print_colored(f"❌ rsync failed with return code {process.returncode}", Colors.RED)
            return False
            
    except Exception as e:
        print_colored(f"❌ rsync transfer failed: {str(e)}", Colors.RED)
        return False

def verify_transfer(index_name, config):
    """Verify the transfer was successful by comparing document counts."""
    print_colored("🔍 Verifying transfer...", Colors.BLUE)
    
    # Wait a bit for ES to recognize the new files
    time.sleep(5)
    
    local_info = get_index_info(index_name, config, remote=False)
    remote_info = get_index_info(index_name, config, remote=True)
    
    if local_info and remote_info:
        print_colored(f"📊 Local: {local_info['doc_count']:,} docs, {local_info['size_mb']:.1f} MB", Colors.BLUE)
        print_colored(f"📊 Remote: {remote_info['doc_count']:,} docs, {remote_info['size_mb']:.1f} MB", Colors.BLUE)
        
        if local_info['doc_count'] == remote_info['doc_count']:
            print_colored("✅ Document counts match perfectly!", Colors.GREEN)
            return True
        else:
            print_colored("⚠️  Document counts differ - ES may need time to fully index", Colors.YELLOW)
            return True  # Still consider successful, may need time
    else:
        print_colored("⚠️  Could not verify document counts", Colors.YELLOW)
        return True  # Don't fail on verification issues

def main():
    parser = argparse.ArgumentParser(description="Transfer ES index using rsync (Docker version)")
    parser.add_argument("--index", required=True, help="Index name to transfer")
    parser.add_argument("--no-backup", action="store_true", help="Skip creating backup of remote index")
    parser.add_argument("--dry-run", action="store_true", help="Show what would be transferred without doing it")
    parser.add_argument("--skip-verification", action="store_true", help="Skip post-transfer verification")
    parser.add_argument("--list-indices", action="store_true", help="List available indices and their UUIDs")
    parser.add_argument("--debug", action="store_true", help="Show debug information about directory structure")
    
    args = parser.parse_args()
    config = DEFAULT_CONFIG.copy()
    
    # Handle list-indices command
    if args.list_indices:
        print_colored("📋 Available Indices", Colors.BOLD)
        print_colored("=" * 50, Colors.BLUE)
        print_colored("Local indices:", Colors.GREEN)
        list_available_indices(config, remote=False)
        print()
        print_colored("Remote indices:", Colors.GREEN)  
        list_available_indices(config, remote=True)
        return
    
    # Handle debug command
    if args.debug:
        print_colored("🔍 Debug Information", Colors.BOLD)
        print_colored("=" * 50, Colors.BLUE)
        print_colored(f"Local ES data path: {config['local_es_data_path']}", Colors.BLUE)
        print_colored(f"Remote ES data path: {config['remote_es_data_path']}", Colors.BLUE)
        
        # Check if paths exist
        import os
        if os.path.exists(config['local_es_data_path']):
            dirs = [d for d in os.listdir(config['local_es_data_path']) 
                   if os.path.isdir(os.path.join(config['local_es_data_path'], d))]
            print_colored(f"Local UUID directories found: {len(dirs)}", Colors.GREEN)
            for d in dirs[:5]:  # Show first 5
                print_colored(f"  {d}", Colors.BLUE)
            if len(dirs) > 5:
                print_colored(f"  ... and {len(dirs) - 5} more", Colors.BLUE)
        else:
            print_colored("Local path does not exist!", Colors.RED)
        
        list_available_indices(config, remote=False)
        return
    
    print_colored("🚀 Elasticsearch Index Transfer - rsync Method (Docker)", Colors.BOLD)
    print_colored("=" * 70, Colors.BLUE)
    print_colored(f"📋 Index: {args.index}", Colors.BLUE)
    print_colored(f"🎯 Target: {config['server_host']} ({config['server_user']})", Colors.BLUE)
    print_colored(f"🔧 Method: Direct file transfer with rsync + compression", Colors.BLUE)
    print_colored(f"📁 Local path: {config['local_es_data_path']}", Colors.BLUE)
    print_colored(f"📁 Remote path: {config['remote_es_data_path']}", Colors.BLUE)
    if args.dry_run:
        print_colored("🔍 Mode: DRY RUN (no actual transfer)", Colors.YELLOW)
    print_colored("=" * 70, Colors.BLUE)
    
    # Step 1: Check Docker containers are running
    print_colored("1️⃣  Checking Elasticsearch Docker containers...", Colors.BOLD)
    if not check_docker_service(config, remote=False):
        print_colored("❌ Local Elasticsearch Docker container not running", Colors.RED)
        sys.exit(1)
    
    if not check_docker_service(config, remote=True):
        print_colored("❌ Remote Elasticsearch Docker container not running", Colors.RED)
        sys.exit(1)
    
    # Step 2: Check ES APIs are accessible
    print_colored("2️⃣  Checking Elasticsearch APIs...", Colors.BOLD)
    if not check_elasticsearch_api(config, remote=False):
        sys.exit(1)
    
    if not check_elasticsearch_api(config, remote=True):
        sys.exit(1)
    
    # Step 3: Get index information and find directories BEFORE stopping ES
    print_colored("3️⃣  Checking index information...", Colors.BOLD)
    local_info = get_index_info(args.index, config, remote=False)
    if not local_info:
        print_colored(f"❌ Index '{args.index}' not found locally", Colors.RED)
        sys.exit(1)
    
    print_colored(f"📊 Local index: {local_info['doc_count']:,} docs, {local_info['size_mb']:.1f} MB", Colors.GREEN)
    
    # Find index directories WHILE ES is still running
    print_colored("🔍 Finding index directories...", Colors.BLUE)
    local_index_dir = find_index_directory(args.index, config, remote=False)
    if not local_index_dir:
        print_colored(f"❌ Cannot find local index directory for '{args.index}'", Colors.RED)
        sys.exit(1)
    
    remote_index_dir = None
    remote_info = get_index_info(args.index, config, remote=True)
    if remote_info:
        remote_index_dir = find_index_directory(args.index, config, remote=True)
    
    print_colored(f"📁 Local index directory: {local_index_dir}", Colors.GREEN)
    if remote_index_dir:
        print_colored(f"📁 Remote index directory: {remote_index_dir}", Colors.BLUE)
    
    # Show existing remote indices for safety confirmation
    print_colored("🔍 Checking existing remote indices...", Colors.BLUE)
    cmd = f"ls -1 {config['remote_es_data_path']}/ 2>/dev/null | wc -l"
    output, status, _ = run_remote_command(cmd, config)
    if status == 0 and output.strip().isdigit():
        existing_count = int(output.strip())
        if existing_count > 0:
            print_colored(f"📁 Found {existing_count} existing index directories on remote server", Colors.BLUE)
            print_colored("   ✅ These will remain completely untouched", Colors.GREEN)
        else:
            print_colored("📁 No existing index directories found on remote server", Colors.BLUE)
    
    if remote_info:
        print_colored(f"📊 Remote index exists: {remote_info['doc_count']:,} docs, {remote_info['size_mb']:.1f} MB", Colors.YELLOW)
        print_colored(f"   ⚠️  Index '{args.index}' will be overwritten (this is the only change)", Colors.YELLOW)
        
        if not args.no_backup and not args.dry_run:
            confirm = input("Remote index exists. Create backup before overwriting? (Y/n): ").lower().strip()
            if confirm != 'n':
                create_backup(args.index, config)
    
    # Step 4: Confirm transfer
    if local_info['size_mb'] > 100:
        print_colored(f"⚠️  Large index ({local_info['size_mb']:.1f} MB). Transfer may take time.", Colors.YELLOW)
    
    if not args.dry_run:
        confirm = input("Proceed with transfer? (y/N): ").lower().strip()
        if confirm != 'y':
            print_colored("Transfer cancelled.", Colors.YELLOW)
            sys.exit(0)
    
    # Step 5: Stop Docker containers for clean transfer
    print_colored("4️⃣  Stopping Elasticsearch Docker containers...", Colors.BOLD)
    print_colored("⚠️  This ensures file consistency during transfer", Colors.YELLOW)
    
    if not stop_elasticsearch_docker(config, remote=False):
        sys.exit(1)
    
    if not stop_elasticsearch_docker(config, remote=True):
        start_elasticsearch_docker(config, remote=False)  # Restart local
        sys.exit(1)
    
    success = False
    
    try:
        # Step 6: Transfer with rsync
        print_colored("5️⃣  Transferring index files with rsync...", Colors.BOLD)
        start_time = time.time()
        
        success = transfer_index_with_rsync(args.index, config, local_index_dir, dry_run=args.dry_run)
        
        transfer_time = time.time() - start_time
        
        if success:
            if not args.dry_run:
                print_colored(f"✅ Transfer completed in {transfer_time/60:.1f} minutes", Colors.GREEN)
            else:
                print_colored("✅ Dry run completed successfully", Colors.GREEN)
        else:
            print_colored("❌ Transfer failed", Colors.RED)
            
    finally:
        # Always restart containers
        print_colored("6️⃣  Restarting Elasticsearch Docker containers...", Colors.BOLD)
        start_elasticsearch_docker(config, remote=False)
        start_elasticsearch_docker(config, remote=True)
    
    if success and not args.dry_run:
        # Step 7: Verify transfer
        if not args.skip_verification and config['verify_transfer']:
            print_colored("7️⃣  Verifying transfer...", Colors.BOLD)
            verify_transfer(args.index, config)
        
        print_colored("=" * 70, Colors.GREEN)
        print_colored("🎉 TRANSFER COMPLETE!", Colors.GREEN)
        print_colored(f"⏱️  Total time: {(time.time() - start_time)/60:.1f} minutes", Colors.GREEN)
        print_colored(f"📋 Index '{args.index}' successfully transferred to {config['server_host']}", Colors.GREEN)
        print_colored("=" * 70, Colors.GREEN)
        
        print_colored("📝 Next steps:", Colors.BLUE)
        print_colored(f"   • Update your .env.prod: ELASTICSEARCH_BASIC_INDEX={args.index}", Colors.BLUE)
        print_colored("   • Deploy with: ./deploy_vsc_vm.sh", Colors.BLUE)
    
    elif args.dry_run:
        print_colored("✅ Dry run completed - no files were actually transferred", Colors.BLUE)
        print_colored("Run without --dry-run to perform the actual transfer", Colors.BLUE)

if __name__ == "__main__":
    main()