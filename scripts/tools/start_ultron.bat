@echo off
:: Start Ultron at login
:: Runs OmniRoute + Ultron Desktop App

set OMNIROUTE_SERVER_HOST=127.0.0.1
set REQUIRE_API_KEY=false

:: Start OmniRoute in background
start "OmniRoute" /B omniroute --no-open

:: Wait for OmniRoute to start
timeout /t 5 /nobreak >nul

:: Start Ultron Desktop App (floating orb + tray)
cd /d "C:\Users\Harish Mallipeddi\OpenUltron"
start "" ".venv\Scripts\pythonw.exe" -m ultron.ultron_desktop --open