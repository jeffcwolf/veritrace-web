#!/bin/bash
# start-services.sh - Script to start/restart the application containers

# Colors for output
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

APP_DIR="/home/ubuntu/veritrace-web"
LOG_FILE="${APP_DIR}/deployment.log"

# Log function
log() {
  echo -e "[$(date '+%Y-%m-%d %H:%M:%S')] $1" | tee -a ${LOG_FILE}
}

# Check if Docker and Docker Compose are installed
if ! [ -x "$(command -v docker)" ]; then
  log "${RED}Error: Docker is not installed.${NC}"
  exit 1
fi

# Change to application directory
cd ${APP_DIR}

# Check if the .env files exist
if [ ! -f "${APP_DIR}/.env" ]; then
  log "${RED}Error: .env file not found.${NC}"
  exit 1
fi

if [ ! -f "${APP_DIR}/.env.secrets" ]; then
  log "${RED}Error: .env.secrets file not found.${NC}"
  exit 1
fi

# Check for minimum required variables
if ! grep -q "ELASTIC_PASSWORD" "${APP_DIR}/.env.secrets"; then
  log "${RED}Error: ELASTIC_PASSWORD not found in .env.secrets${NC}"
  exit 1
fi

if ! grep -q "FLASK_SECRET_KEY" "${APP_DIR}/.env"; then
  log "${RED}Error: FLASK_SECRET_KEY not found in .env${NC}"
  exit 1
fi

# Make sure docker-compose.prod.yml exists
if [ ! -f "${APP_DIR}/docker-compose.prod.yml" ]; then
  log "${RED}Error: docker-compose.prod.yml not found!${NC}"
  exit 1
fi

# Check if Elasticsearch directories exist, create if they don't
log "${YELLOW}Checking Elasticsearch directories...${NC}"
sudo mkdir -p /mnt/elastic/es_data
sudo mkdir -p /mnt/elastic/backup_repository
# Set permissions (adjust user/group if needed)
sudo chown -R 1000:1000 /mnt/elastic/es_data
sudo chown -R 1000:1000 /mnt/elastic/backup_repository

# Stop any existing containers
log "${YELLOW}Stopping existing containers...${NC}"
docker compose -f docker-compose.prod.yml down 2>/dev/null || true

# Build and start containers in detached mode
log "${YELLOW}Starting services...${NC}"
docker compose -f docker-compose.prod.yml up -d

# Check if containers are running
if [ "$(docker ps -q -f name=veritrace-app-remote)" ]; then
  log "${GREEN}Flask application container is running.${NC}"
else
  log "${RED}Flask application container failed to start.${NC}"
  docker compose -f docker-compose.prod.yml logs
fi

if [ "$(docker ps -q -f name=elasticsearch)" ]; then
  log "${GREEN}Elasticsearch container is running.${NC}"
else
  log "${RED}Elasticsearch container failed to start.${NC}"
  docker compose -f docker-compose.prod.yml logs elasticsearch
fi

log "${GREEN}Services started successfully!${NC}"