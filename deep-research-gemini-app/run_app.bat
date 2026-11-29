@echo off
:: Ensure we are in the directory where the script is located
cd /d "%~dp0"

title Deep Research Gemini - Startup
echo ==========================================
echo    Deep Research Gemini is starting...
echo ==========================================

:: 0. Kill existing processes
echo Cleaning up ports 8081 and 5050...
for /f "tokens=5" %%a in ('netstat -aon ^| findstr :8081') do taskkill /f /pid %%a >nul 2>&1
for /f "tokens=5" %%a in ('netstat -aon ^| findstr :5050') do taskkill /f /pid %%a >nul 2>&1

:: 1. Handle Virtual Environment
set "VENV_PATH=..\.venv"
if exist "%VENV_PATH%\Scripts\activate.bat" (
    echo [INFO] Activating virtual environment...
    call "%VENV_PATH%\Scripts\activate.bat"
) else (
    echo [WARNING] .venv not found at %VENV_PATH%. Using system Python.
)

:: 2. Check if .env exists
if not exist "backend\.env" (
    echo [WARNING] backend\.env file not found! 
    echo Please create .env from .env.example inside backend folder.
    pause
    exit
)

:: 3. Start Backend Server
echo Starting Backend Server on http://127.0.0.1:8081...
start "Deep Research Backend" cmd /k "cd backend && ..\%VENV_PATH%\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8081"

:: 4. Start Frontend Server
echo Starting Frontend Server on http://127.0.0.1:5050...
start "Deep Research Frontend" cmd /k "%VENV_PATH%\Scripts\python.exe -m http.server 5050"

:: 5. Wait for servers
timeout /t 5 /nobreak > nul

:: 6. Open Frontend
echo Opening Frontend...
start http://127.0.0.1:5050/

echo ==========================================
echo    Ready! Ensure "Deep Research Backend" 
echo    window doesn't show any red errors.
echo ==========================================
pause

