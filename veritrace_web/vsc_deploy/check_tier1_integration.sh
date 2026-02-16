#!/bin/bash

# Script to verify VSC Tier-1 infrastructure integration
# This checks if you're using any shared VSC resources beyond basic VM/network

echo "======================================================================"
echo "VSC Tier-1 Infrastructure Integration Check"
echo "======================================================================"
echo ""

REMOTE_HOST="veritrace-upgraded"

echo "Checking veritrace-db-upgraded for Tier-1 integration..."
echo ""

ssh $REMOTE_HOST << 'EOF'
echo "1. CHECKING NFS MOUNTS (Tier-1 Data Storage)"
echo "----------------------------------------------------------------------"
df -h | grep -E "(nfs|tier1|vsc)" && echo "✓ Found NFS/shared mounts" || echo "✗ No NFS/Tier-1 mounts detected"
echo ""
mount | grep -E "(nfs|tier1)" && echo "✓ NFS mounts active" || echo "✗ No NFS mounts found"
echo ""

echo "2. CHECKING /etc/fstab FOR PERSISTENT MOUNTS"
echo "----------------------------------------------------------------------"
grep -E "(nfs|tier1|vsc)" /etc/fstab 2>/dev/null && echo "✓ Found persistent mount config" || echo "✗ No Tier-1 storage in fstab"
echo ""

echo "3. CHECKING HPC/SLURM JOB SCHEDULER"
echo "----------------------------------------------------------------------"
which sbatch squeue srun 2>/dev/null && echo "✓ SLURM commands found" || echo "✗ No HPC job scheduler (SLURM) installed"
echo ""

echo "4. CHECKING MODULE SYSTEM (for HPC environment)"
echo "----------------------------------------------------------------------"
which module 2>/dev/null && echo "✓ Module system found" || echo "✗ No module system (typical for HPC)"
echo ""

echo "5. CHECKING NETWORK CONNECTIONS TO TIER-1 INFRASTRUCTURE"
echo "----------------------------------------------------------------------"
netstat -an | grep -E ":(6817|6818|2049)" && echo "✓ Potential Tier-1 connections" || echo "✗ No typical Tier-1 service ports detected"
echo ""

echo "6. CHECKING FOR SHARED/PROJECT DIRECTORIES"
echo "----------------------------------------------------------------------"
ls -la /data /scratch /project /tier1 /vsc* 2>/dev/null | head -20
if [ $? -eq 0 ]; then
    echo "✓ Found potential shared directories"
else
    echo "✗ No typical shared project directories found"
fi
echo ""

echo "7. CURRENT STORAGE USAGE (all local?)"
echo "----------------------------------------------------------------------"
df -h | grep -v tmpfs | grep -v devtmpfs
echo ""

echo "8. CHECKING FOR GRID/HPC AUTHENTICATION"
echo "----------------------------------------------------------------------"
ls -la ~/.globus ~/.vsc* ~/.ssh/config 2>/dev/null | head -10
[ -f ~/.globus/usercert.pem ] && echo "✓ Grid certificate found" || echo "✗ No grid certificates"
echo ""

echo "9. CHECKING ENVIRONMENT VARIABLES FOR HPC"
echo "----------------------------------------------------------------------"
env | grep -E "(VSC|SLURM|MODULE|TIER1)" | head -10
[ $? -eq 0 ] && echo "✓ HPC environment variables detected" || echo "✗ No HPC-specific environment variables"
echo ""

EOF

echo ""
echo "======================================================================"
echo "SUMMARY"
echo "======================================================================"
echo ""
echo "If all checks show '✗', then you are NOT currently using VSC Tier-1"
echo "infrastructure. You're just using:"
echo "  • 1 OpenStack VM (basic compute)"
echo "  • 1 Floating IP (network)"
echo "  • Local VM storage (no shared storage)"
echo ""
echo "This is a STANDALONE deployment with no Tier-1 dependencies."
echo ""
echo "Tier-1 integration would be needed for:"
echo "  • Running HPC/batch jobs on VSC compute clusters"
echo "  • Using centralized/shared data storage (NFS, Lustre)"
echo "  • Accessing project-wide file systems"
echo "  • Submitting computational jobs via SLURM/PBS"
echo ""