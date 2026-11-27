@echo off
setlocal
title Govt. Islamia Graduate College - Docker Production Website Launcher

echo =======================================================================
echo GOVT. ISLAMIA GRADUATE COLLEGE, CIVIL LINES, LAHORE
echo DOCKER PRODUCTION WEBSITE DEPLOYMENT (POSTGRES + GUNICORN + NGINX)
echo =======================================================================
echo.

cd /d "%~dp0"

echo [1/3] Checking Docker installation...
docker --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Docker is not running or not installed.
    echo Please install Docker Desktop from docker.com and ensure the Docker daemon is running.
    pause
    exit /b 1
)

echo [2/3] Building and starting containers (Postgres 16, Django Gunicorn, Nginx ECC SSL)...
docker-compose up --build -d

echo.
echo [3/3] Checking service status...
docker-compose ps

echo.
echo =======================================================================
echo PRODUCTION WEBSITE DEPLOYED SUCCESSFULLY VIA DOCKER!
echo HTTPS Website: https://localhost/ (with ECC SSL)
echo HTTP Website:  http://localhost/ (auto-redirects to HTTPS)
echo Direct WSGI:   http://localhost:8000/
echo Health Check:  http://localhost:8000/health/
echo =======================================================================
echo.
pause
