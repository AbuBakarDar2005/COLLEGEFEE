#!/bin/bash
set -e

echo "======================================================================="
echo "GOVT. ISLAMIA GRADUATE COLLEGE, CIVIL LINES, LAHORE"
echo "DOCKER PRODUCTION WEBSITE DEPLOYMENT (POSTGRES + GUNICORN + NGINX)"
echo "======================================================================="

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if ! command -v docker &> /dev/null; then
    echo "[ERROR] Docker is not installed or not in PATH."
    exit 1
fi

echo "[1/3] Building and starting production containers..."
docker compose up --build -d

echo "[2/3] Checking service health..."
sleep 5
docker compose ps

echo "======================================================================="
echo "PRODUCTION WEBSITE DEPLOYED SUCCESSFULLY!"
echo "HTTPS Website: https://localhost/ (ECC SSL Enabled)"
echo "HTTP Website:  http://localhost/ (Auto-redirects to HTTPS)"
echo "Health Check:  http://localhost:8000/health/"
echo "======================================================================="
