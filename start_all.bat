@echo off
cd /d "c:\Users\Asus\control tower\aadct"

echo Starting Backend Services...
start "A-ADCT Backend Services" cmd /k "python run_local.py"

echo Starting Traffic Simulator...
start "A-ADCT Traffic Simulator" cmd /k "python training\simulate_live_traffic.py"

echo Starting Autonomous Loop...
start "A-ADCT Autonomous Loop" cmd /k "python training\autonomous_loop.py"

echo Starting Frontend UI...
cd Frontend
start "A-ADCT Frontend UI" cmd /k "npm run dev"

echo All systems initialized.
