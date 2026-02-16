
## NEW with UPGRADED-VERITRACE-DB

ubuntu@veritrace-db-upgraded:~$ hostname -I

New VM IP: 10.113.51.53 

## STEPS TO CONNECT TO VSC CLOUD

1. # Log in to VUB VPN to connect from Germany (Ivanti Secure Access)
   
2. # Login to the UGent VPN Firewall
- Log in to the HPC Firewall webpage: https://firewall.vscentrum.be

3. # Login and connect to a Ugent VS Code Remote Tunnel
- https://login.hpc.ugent.be/pun/sys/dashboard/batch_connect/sys/codetunnel/session_contexts/new
- Once launched, click 'Connect'. Keep in mind the following as you will have to copy and past:
- Select & Copy to Clipboard
Line: Shift+LeftClick & Drag
Block: Shift+Alt+LeftClick & Drag
- Paste From Clipboard
Shift+Insert
Ctrl+Shift+V

* I can't get the copy/paste to work, so fastest way is to do a screenshot of the code and keep that open as you type it in manually...

OR: you can log in directly (no Tunnel) in Terminal:

Open Terminal on your Mac and can simply type: ssh vsc
Enter your VSC account passphrase.

1. # Now move to VS Code and open a new Window for your remote connection

- Open the Command Palette, and choose: Remote-Tunnels: Connect to Tunnel...
- Do NOT agree to any updates to VS Code or VS Code CLI
- You are now connected to your VSC account on the Ugent Login Node/VSC Cloud

5. # To get to your VM, you have to login in securely via SSH to that

- In Terminal, start an SSH Agent and add your SSH key:

eval $(ssh-agent) 
ssh-add ~/.ssh/id_rsa_vsc

6. # Now you can Open Remote Explorer and access veritrace-db vm filesystem in new Window

- Open Command Pallette, and choose 'Show Remote Explorer'
- In the Remote Explorer, choose to open the 'ubuntu' folder within the 'db-vm' VM in a new window
- Enter your Passphrase for VSC Cloud (have this ready before hand as you will have to copy it quickly)
- Now you should be logged in to the DB VM and see the entire filesystem and can write code here for as long as you are connected to the Remote Tunnel



- Now you should see 'ubuntu@veritrace-db:~$' or similar, which confirms connection


1. Once successful, you then can:

Open Terminal on your Mac and can simply type: ssh vsc

You might need to enter your passphrase.

This will apply the command to login: ssh -A vsc11015@login.hpc.ugent.be

3. The working directory for terraform commands seems to be: /vscmnt/brussel_cerberus_home/_user_brussel/110/vsc11015/openstack-templates/terraform/environment 
or just 'cd openstack-templates/terraform/environment'

4. Once you are logged in to the VSC Cloud, you can access your instances via these steps:

Accessing VSC Cloud VMs: Quick Reference Guide
Initial Setup (One-Time)

On the login node, create your SSH config file:
echo "Host dbvm
  HostName 193.190.80.59
  Port 57841
  User ubuntu
  ForwardAgent yes

Host webappvm
  HostName 10.113.51.124
  User ubuntu
  ProxyJump dbvm

Host webappvm-direct
  HostName 193.190.80.59
  Port 54922
  User ubuntu
  ForwardAgent yes" > ~/.ssh/config

Set proper permissions for the config file:
chmod 600 ~/.ssh/config

Logging In (Each New Terminal Session)

Start SSH Agent and Add Key (you are doing this from the UGent Login node, which is why it's different from loggin in to the login node to start)

# Start SSH agent
eval $(ssh-agent)

# Add your SSH key from within your UGent VSC account
ssh-add ~/.ssh/id_rsa

# Option 1: Access Database VM
ssh dbvm

# Option 2: Access Webapp VM (Through Database VM)
ssh webappvm

# Option 3: Access Webapp VM Directly
ssh webappvm-direct

# Option 4: Access Both VMs in Separate Sessions
For two terminal tabs/windows:
Terminal 1:
eval $(ssh-agent)
ssh-add ~/.ssh/id_rsa
ssh dbvm
Terminal 2:
# No need to start agent again if using same computer
ssh webappvm-direct
Manual Connection (Without SSH Config)
If you encounter issues with the SSH config file:

For Database VM:
eval $(ssh-agent)
ssh-add ~/.ssh/id_rsa
ssh -A -p 57841 ubuntu@193.190.80.59

For Webapp VM (Directly):
eval $(ssh-agent)
ssh-add ~/.ssh/id_rsa
ssh -A -p 54922 ubuntu@193.190.80.59
For Webapp VM (via Database VM):
# First connect to the database VM
eval $(ssh-agent)
ssh-add ~/.ssh/id_rsa
ssh -A -p 57841 ubuntu@193.190.80.59

# Then from the database VM, connect to the webapp VM
ssh ubuntu@10.113.51.124
File Transfer
To copy files to webapp VM:
# Direct transfer to webapp VM
scp -P 54922 your_file.txt ubuntu@193.190.80.59:~/destination/

# Using SSH config
scp your_file.txt webappvm-direct:~/destination/

# Via database VM using SSH config
scp -o ProxyJump=dbvm your_file.txt webappvm:~/destination/
Troubleshooting
If you get "Permission denied" errors:

Verify agent is running: echo $SSH_AUTH_SOCK
Check if key is added: ssh-add -l
If needed, add key again: ssh-add ~/.ssh/id_rsa

If port numbers change (connection refused):

Check current port assignments: cd ~/openstack-templates/terraform/environment && terraform output
Update your SSH config file with the new port numbers


Remember: For each new terminal session, you must start the SSH agent and add your key before connecting
