# Deploying Veritrace Flask App with Docker on VSC Cloud

This guide begins after you've already installed Docker and Docker Compose on your VSC Cloud server.

## Table of Contents

1. [Database Verification](#database-verification)
2. [Application Deployment](#application-deployment)
3. [Data Migration](#data-migration)
4. [Configuration Management](#configuration-management)
5. [Updating the Application](#updating-the-application)
6. [Monitoring and Logs](#monitoring-and-logs)
7. [Troubleshooting](#troubleshooting)

## Database Verification

### 1. Verify Connection to Database VM

```bash
# Try to connect to MongoDB on database VM
ping -c 3 10.113.51.119

# Test MongoDB connectivity
nc -zv 10.113.51.119 27017

# Test Elasticsearch connectivity
nc -zv 10.113.51.119 9200

# If needed, check the exact IP with:
ip addr show
```

Note the exact IP address of your database server for later use in configuration.

## Application Deployment

### 1. Create Project Directory

```bash
mkdir -p ~/veritrace-web
cd ~/veritrace-web
```

### 2. Create a Production docker-compose.yml File

```bash
cat > docker-compose.yml << 'EOF'
services:
  # Your Flask application
  flask-app:
    build: .
    container_name: veritrace-app
    restart: always
    ports:
      - "5001:5001"
    volumes:
      - ./app:/app
    environment:
      - FLASK_APP=app
      - FLASK_CONFIG=production
      - MONGODB_URI=mongodb://10.113.51.119:27017/veritrace
      - ELASTICSEARCH_URI=http://10.113.51.119:9200
    networks:
      - veritrace-network

networks:
  veritrace-network:
    driver: bridge
EOF
```

### 3. Create Production Dockerfile

```bash
cat > Dockerfile << 'EOF'
FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    build-essential \
    libffi-dev \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY ./app /app

# Set environment variables
ENV FLASK_APP=app
ENV FLASK_CONFIG=production
ENV PYTHONUNBUFFERED=1

# Expose port
EXPOSE 5001

# Command to run the application
CMD ["gunicorn", "--bind", "0.0.0.0:5001", "wsgi:app"]
EOF
```

### 4. Create a .gitignore File

```bash
cat > .gitignore << 'EOF'
__pycache__/
*.py[cod]
*$py.class
*.so
.env
.venv
env/
venv/
ENV/
.env.local
.env.development.local
.env.test.local
.env.production.local
node_modules/
.DS_Store
EOF
```

### 5. Create app Directory for Source Code

```bash
mkdir -p app
```

### 6. Create a wsgi.py File

```bash
cat > app/wsgi.py << 'EOF'
from app import create_app

app = create_app()

if __name__ == "__main__":
    app.run()
EOF
```

### 7. Create Nginx Configuration

```bash
sudo cat > /etc/nginx/sites-available/veritrace << 'EOF'
server {
    listen 80;
    server_name _;

    location / {
        proxy_pass http://127.0.0.1:5001;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
EOF

sudo ln -sf /etc/nginx/sites-available/veritrace /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl restart nginx
```

## Data Migration

### 1. Create a Script to Sync Files from Local to Remote

Create this script locally on your development machine:

```bash
#!/bin/bash
# deploy.sh - Script to synchronize your local Flask app with the production server

# Configuration
LOCAL_APP_DIR="/Users/wolf/CODE/PycharmProjects/veritrace_vub/veritrace/apps/veritrace_web"
REMOTE_USER="ubuntu"
REMOTE_HOST="193.190.80.59"
REMOTE_PORT="54922"
REMOTE_APP_DIR="~/veritrace-web/app"

# Exclusions for rsync
EXCLUDES=(
  "--exclude=__pycache__"
  "--exclude=*.pyc"
  "--exclude=.git"
  "--exclude=.gitignore"
  "--exclude=.DS_Store"
  "--exclude=venv"
  "--exclude=node_modules"
  "--exclude=.env"
)

# Colors for output
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${YELLOW}Starting deployment to VSC Cloud...${NC}"

# Sync files using rsync
echo -e "${YELLOW}Syncing files to server...${NC}"
rsync -avz -e "ssh -p $REMOTE_PORT" ${EXCLUDES[@]} "$LOCAL_APP_DIR/" "$REMOTE_USER@$REMOTE_HOST:$REMOTE_APP_DIR"

# Update requirements.txt
echo -e "${YELLOW}Updating requirements.txt...${NC}"
scp -P $REMOTE_PORT "$LOCAL_APP_DIR/requirements.txt" "$REMOTE_USER@$REMOTE_HOST:~/veritrace-web/"

# SSH into the server to restart the application
echo -e "${YELLOW}Restarting application...${NC}"
ssh -p $REMOTE_PORT $REMOTE_USER@$REMOTE_HOST "cd ~/veritrace-web && docker-compose down && docker-compose up -d --build"

echo -e "${GREEN}Deployment completed successfully!${NC}"
```

Make the script executable:

```bash
chmod +x deploy.sh
```

### 2. Run the Initial Deployment

```bash
./deploy.sh
```

## Configuration Management

### 1. Create a Production Configuration File on the Server

SSH into your server and create a `.env` file for production configuration:

```bash
# On the server
cd ~/veritrace-web
cat > .env << 'EOF'
# Flask Configuration
SECRET_KEY=your_secure_secret_key_here
DEBUG=False

# Database Configuration
MONGODB_URI=mongodb://10.113.51.119:27017/veritrace
ELASTICSEARCH_URI=http://10.113.51.119:9200

# Application Configuration
FLASK_APP=app
FLASK_CONFIG=production
EOF
```

### 2. Update docker-compose.yml to Use the .env File

```bash
cat > docker-compose.yml << 'EOF'
services:
  # Your Flask application
  flask-app:
    build: .
    container_name: veritrace-app
    restart: always
    ports:
      - "5001:5001"
    volumes:
      - ./app:/app
    env_file:
      - .env
    networks:
      - veritrace-network

networks:
  veritrace-network:
    driver: bridge
EOF
```

## Updating the Application

### 1. Create a Simple Update Script on the Server

```bash
cat > update-app.sh << 'EOF'
#!/bin/bash
cd ~/veritrace-web
docker-compose down
git pull  # If you decide to use Git for deployment
docker-compose up -d --build
EOF

chmod +x update-app.sh
```

### 2. Additional Script for Manual Data Upload (if needed)

```bash
cat > upload-data.sh << 'EOF'
#!/bin/bash
# Script to upload data to MongoDB and Elasticsearch
# Usage: ./upload-data.sh mongodb_dump.gz elasticsearch_dump.json

MONGODB_DUMP=$1
ELASTICSEARCH_DUMP=$2
DB_SERVER="10.113.51.119"

if [ -z "$MONGODB_DUMP" ] || [ -z "$ELASTICSEARCH_DUMP" ]; then
  echo "Usage: ./upload-data.sh mongodb_dump.gz elasticsearch_dump.json"
  exit 1
fi

# Upload MongoDB data
echo "Uploading MongoDB data..."
scp "$MONGODB_DUMP" ubuntu@${DB_SERVER}:~/mongo_dump.gz
ssh ubuntu@${DB_SERVER} "mongorestore --gzip --archive=mongo_dump.gz"

# Upload Elasticsearch data
echo "Uploading Elasticsearch data..."
scp "$ELASTICSEARCH_DUMP" ubuntu@${DB_SERVER}:~/elastic_dump.json
ssh ubuntu@${DB_SERVER} "curl -X POST 'localhost:9200/_bulk' -H 'Content-Type: application/json' --data-binary @elastic_dump.json"

echo "Data upload complete!"
EOF

chmod +x upload-data.sh
```

## Monitoring and Logs

### 1. Set Up Basic Monitoring with Docker Logs

```bash
# View real-time logs
docker-compose logs -f

# View recent logs
docker-compose logs --tail=100
```

### 2. Create a Simple Status Script

```bash
cat > check-status.sh << 'EOF'
#!/bin/bash
echo "===== Docker Containers ====="
docker ps

echo -e "\n===== Disk Space ====="
df -h

echo -e "\n===== Memory Usage ====="
free -h

echo -e "\n===== Application Logs (last 10 lines) ====="
docker-compose logs --tail=10 flask-app
EOF

chmod +x check-status.sh
```

## Troubleshooting

### Common Issues and Solutions

#### 1. Docker Container Won't Start

```bash
# Check logs for errors
docker-compose logs flask-app

# Check if ports are already in use
sudo netstat -tuln | grep 5001
```

#### 2. Database Connection Issues

```bash
# Test MongoDB connection
mongo --host 10.113.51.119 --port 27017

# Test Elasticsearch connection
curl -X GET "http://10.113.51.119:9200"
```

#### 3. Nginx Issues

```bash
# Check Nginx configuration
sudo nginx -t

# Check Nginx logs
sudo tail -f /var/log/nginx/error.log
```

## Accessing Your Webapp VM

Always remember to use the SSH agent and agent forwarding when connecting to your webapp VM:

```bash
# Start the SSH agent
eval $(ssh-agent)

# Add your SSH key
ssh-add ~/.ssh/id_rsa

# Connect to the webapp VM
ssh -A -p 54922 ubuntu@193.190.80.59
```

## Additional Notes for Veritrace Deployment

### Directory Structure

Ensure your Flask app follows a similar structure as your local development environment:

```
veritrace-web/
├── app/
│   ├── frontend/
│   │   ├── static/
│   │   └── templates/
│   ├── backend/
│   │   ├── analyse/
│   │   ├── auth/
│   │   ├── database/
│   │   ├── document/
│   │   ├── explore/
│   │   ├── match/
│   │   ├── read/
│   │   ├── search/
│   │   └── user/
│   ├── __init__.py
│   └── wsgi.py
├── .env
├── Dockerfile
├── docker-compose.yml
└── requirements.txt
```

### Elasticsearch Configuration

Check if Elasticsearch on the database VM matches your local configuration:

```bash
# Connect to the database VM
ssh ubuntu@10.113.51.119

# Check Elasticsearch version and cluster status
curl -X GET "localhost:9200/"
curl -X GET "localhost:9200/_cluster/health"

# Check mapping configurations
curl -X GET "localhost:9200/_mapping"
```

### MongoDB Data Verification

Verify that MongoDB is properly configured and accessible:

```bash
# Connect to MongoDB
mongo --host 10.113.51.119

# List databases
show dbs

# Check collections
use veritrace
show collections
```

This guide provides all the essential steps to deploy your Veritrace Flask application on VSC Cloud using Docker, starting after Docker Compose installation.
