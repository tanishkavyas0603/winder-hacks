#!/usr/bin/env bash
set -euo pipefail

# Snow Sage (Andaaz Se) — Single-Instance Ubuntu EC2 Deployment Script
# Usage: sudo bash deploy/ec2_deploy.sh /opt/snowsage [DOMAIN_OR_IP]

APP_DIR="${1:-/opt/snowsage}"
SERVER_NAME="${2:-_}"
DATA_DIR="/var/lib/snowsage"

echo "[1/6] Installing system packages..."
apt-get update -y
apt-get install -y python3 python3-venv python3-pip nginx ffmpeg libgl1 libglib2.0-0 apache2-utils curl

# Ensure swap is available on small RAM instances (e.g. t3.medium 4GB) for Whisper + MiniLM
if [ ! -f /swapfile ] && [ "$(free -m | awk '/^Mem:/{print $2}')" -lt 6000 ]; then
  fallocate -l 2G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  grep -q '/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

if ! command -v node >/dev/null 2>&1; then
  curl -fsSL https://deb.nodesource.com/setup_20.x | bash -
  apt-get install -y nodejs
fi

echo "[2/6] Preparing persistent storage directories..."
mkdir -p "${DATA_DIR}/db" "${DATA_DIR}/qdrant" "${DATA_DIR}/tmp" "${DATA_DIR}/hf_cache" /var/www/snowsage
chown -R www-data:www-data "${DATA_DIR}"

echo "[3/6] Installing backend dependencies..."
cd "${APP_DIR}/backend"
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt

echo "[4/6] Building React frontend..."
cd "${APP_DIR}/frontend"
npm ci
npm run build
rm -rf /var/www/snowsage/*
cp -r dist/* /var/www/snowsage/

echo "[5/6] Configuring systemd service (single-worker Uvicorn for SQLite + embedded Qdrant)..."
cp "${APP_DIR}/deploy/snowsage.service" /etc/systemd/system/snowsage.service
sed -i "s|/opt/snowsage|${APP_DIR}|g" /etc/systemd/system/snowsage.service
systemctl daemon-reload
systemctl enable snowsage
systemctl restart snowsage

echo "[6/6] Configuring Nginx reverse proxy..."
cp "${APP_DIR}/deploy/nginx_snowsage.conf" /etc/nginx/sites-available/snowsage
sed -i "s|server_name _;|server_name ${SERVER_NAME};|g" /etc/nginx/sites-available/snowsage
ln -sf /etc/nginx/sites-available/snowsage /etc/nginx/sites-enabled/snowsage
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl enable nginx
systemctl restart nginx

echo "Deployment complete. Health check:"
curl -fsS http://127.0.0.1/api/health || true
