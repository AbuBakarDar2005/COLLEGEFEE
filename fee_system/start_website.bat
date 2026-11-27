@echo off
setlocal
title Govt. Islamia Graduate College - Fee Portal Website Launcher

echo =======================================================================
echo GOVT. ISLAMIA GRADUATE COLLEGE, CIVIL LINES, LAHORE
echo BS DEPARTMENT - ONLINE FEE MANAGEMENT SYSTEM WEBSITE
echo =======================================================================
echo.

cd /d "%~dp0"
if exist "fee_system\manage.py" cd fee_system

echo [1/4] Checking Python environment...
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python is not installed or not added to PATH!
    echo Please install Python 3.12+ from python.org and ensure "Add to PATH" is checked.
    pause
    exit /b 1
)

echo [2/4] Verifying database migrations...
python manage.py migrate --noinput
if errorlevel 1 (
    echo [ERROR] Migration failed.
    pause
    exit /b 1
)

echo [3/4] Preparing static assets and seeding demo data...
python manage.py collectstatic --noinput >nul 2>&1
python manage.py seed_data

echo.
echo =======================================================================
echo WEBSITE READY! Launching local production server...
echo URL: http://127.0.0.1:8000
echo.
echo DEMO LOGIN CREDENTIALS:
echo   Principal:   principal   / Principal@Islamia2026
echo   Accountant:  accountant  / Accountant@Islamia2026
echo   Clerk:       clerk       / Clerk@Islamia2026
echo   Student:     BSCS-26-001 / Islamia@2026
echo =======================================================================
echo.

start "" "http://127.0.0.1:8000/"

python manage.py runserver 0.0.0.0:8000
pause
