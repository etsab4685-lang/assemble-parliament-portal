@echo off
title Face Auth Service Monitor
cd /d "c:\xampp\htdocs\assm"
:loop
echo Starting Face Authentication Service...
python face_auth_service.py
echo.
echo Service crashed or stopped. Restarting in 5 seconds...
timeout /t 5
goto loop