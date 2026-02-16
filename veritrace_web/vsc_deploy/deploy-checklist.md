# Veritrace Deployment Checklist

## Local Preparation
- [ ] Update `.gitignore` file
- [ ] Update `requirements.txt` to reflect current dependencies
- [ ] Ensure all Python imports are absolute (not relative)
- [ ] Verify each Python directory has `__init__.py` file
- [ ] Test application locally with Docker Compose using production config

## Configuration Files
- [ ] Review `docker-compose.prod.yml` settings
- [ ] Review `Dockerfile.prod` settings
- [ ] Create/update example environment files:
  - [ ] `example.env` (template for .env)
  - [ ] `example.env.secrets` (template for .env.secrets)

## Server Preparation
- [ ] Set up server environment variables:
  - [ ] Create `.env` from template
  - [ ] Create `.env.secrets` from template with secure passwords
- [ ] Ensure server directories exist with proper permissions:
  - [ ] `/mnt/elastic/es_data`
  - [ ] `/mnt/elastic/backup_repository`
- [ ] Add server-side scripts:
  - [ ] `start-services.sh` (with execute permissions)
- [ ] Set up systemd service (optional):
  - [ ] Create `veritrace.service` file in `/etc/systemd/system/`
  - [ ] Enable with `sudo systemctl enable veritrace.service`

## Application Code
- [ ] Add health check endpoint (`/health`)
- [ ] Configure logging
- [ ] Set `DEBUG=False` for production

## Security
- [ ] Use secure passwords in `.env.secrets`
- [ ] Consider setting up HTTPS
- [ ] Review Flask security settings

## Deployment
- [ ] Run the deployment script:
  ```
  ./deploy-to-vsc-cloud.sh
  ```
- [ ] Verify deployment was successful
- [ ] Check application logs for errors
- [ ] Test application functionality

## Post-Deployment
- [ ] Monitor application for issues
- [ ] Set up regular backups
- [ ] Document deployment process
