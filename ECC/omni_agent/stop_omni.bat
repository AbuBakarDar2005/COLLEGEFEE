@echo off
title Stop OmniDesk Voice Assistant
echo Stopping OmniDesk processes...
taskkill /F /FI "WINDOWTITLE eq OmniDesk*" >nul 2>&1
echo OmniDesk has been deactivated.
timeout /t 2 >nul

