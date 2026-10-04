@echo off
setlocal enabledelayedexpansion
title A-ADCT Control Tower Launcher

cd /d "%~dp0"

echo ======================================================================
echo    Autonomous AI Decision Control Tower (A-ADCT)
echo    IEEE ICAIIA 2026 Reference Build
echo ======================================================================
echo.

:: 1. Check Virtual Environment
if not exist ".venv\Scripts\python.exe" (
    echo [*] Virtual environment not found. Initializing .venv...
    py -3.10 -m venv .venv 2>nul || python -m venv .venv
    echo [*] Installing backend dependencies...
    .venv\Scripts\python.exe -m pip install --upgrade pip
    .venv\Scripts\python.exe -m pip install -r requirements.txt
)

:: 2. Check Frontend Dependencies
if not exist "Frontend\node_modules" (
    echo [*] Frontend dependencies not found. Installing node packages...
    cd Frontend
    call npm install
    cd ..
)

echo [1/4] Starting Backend Microservices (Ports 8001-8009)...
start "A-ADCT Backend Services" cmd /k "cd /d "%~dp0" && .venv\Scripts\python.exe run_local.py"

:: Wait 4 seconds for services to spin up
timeout /t 4 /nobreak >nul

echo [2/4] Starting Live Traffic Simulator (Telemetry Streaming)...
start "A-ADCT Traffic Simulator" cmd /k "cd /d "%~dp0" && .venv\Scripts\python.exe training\simulate_live_traffic.py"

echo [3/4] Starting Autonomous Bridge Loop...
start "A-ADCT Autonomous Loop" cmd /k "cd /d "%~dp0" && .venv\Scripts\python.exe training\autonomous_loop.py"

echo [4/4] Starting Frontend Dashboard (Port 8080)...
start "A-ADCT Frontend UI" cmd /k "cd /d "%~dp0\Frontend" && npm run dev"

:: Wait 3 seconds then open browser
timeout /t 3 /nobreak >nul
echo Opening Dashboard in browser...
start http://localhost:8080

echo.
echo ======================================================================
echo    All A-ADCT systems launched successfully!
echo    - Dashboard:     http://localhost:8080
echo    - Telemetry API: http://localhost:8001/docs
echo    - Orchestrator:  http://localhost:8007/docs
echo    - Audit Ledger:  http://localhost:8009/docs
echo ======================================================================
echo.
pause
