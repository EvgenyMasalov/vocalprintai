@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul
title VocalPrint AI Launcher

:: Usage: start_vocalprint.bat [/nopause]
::   /nopause - no key wait and no browser launch (for automation)

echo ============================================
echo    VocalPrint AI - Application Launcher
echo.
echo ============================================
echo [0/5] Checking Docker PostgreSQL container (postgres_db)...
docker ps --filter "name=postgres_db" --filter "status=running" | findstr "postgres_db" >nul
if errorlevel 1 (
    echo [!] postgres_db is not running. Attempting to start...
    docker start postgres_db >nul 2>&1
    if errorlevel 1 (
        echo [!] WARNING: Could not start postgres_db. Vector search may not work.
    ) else (
        echo [OK] postgres_db started.
    )
) else (
    echo [OK] postgres_db is running.
)

:: --- [1/5] Cleanup zombie processes ------------------------------------------
echo [1/5] Cleaning up existing processes on ports 8100 and 3000...

:: Kill processes holding ports 8100 and 3000 using PowerShell (more reliable than netstat)
powershell -NoProfile -Command "Get-NetTCPConnection -LocalPort 8100,3000 -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess | ForEach-Object { Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue }"

:: kill by name (aggressive fallback)
taskkill /F /IM node.exe /FI "WINDOWTITLE eq VocalPrint Frontend*" >nul 2>&1
taskkill /F /IM python.exe /FI "WINDOWTITLE eq VocalPrint Backend*" >nul 2>&1

:: --- [2/5] Checking dependencies -------------------------------------------
echo [2/5] Checking dependencies...

:: Frontend check
if not exist "node_modules" (
    echo [!] node_modules not found. Running npm install...
    npm install
)

:: Backend check
cd /d "%~dp0backend"
if not exist "venv\Scripts\activate.bat" (
    echo [!] Creating virtual environment...
    python -m venv venv
)
call venv\Scripts\activate.bat
python check_ready.py
if errorlevel 1 (
    echo [!] Reinstalling backend requirements...
    pip install -r requirements.txt
    python check_ready.py
)

:: check_ready.py does not verify these; the LLM proxy and Alembic need them
python -c "import httpx, alembic" >nul 2>&1
if errorlevel 1 (
    echo [!] Installing missing runtime deps: httpx, alembic...
    pip install httpx alembic
)

echo.
echo [3/5] Starting Backend (FastAPI)...
start "VocalPrint Backend" /min cmd /c "chcp 65001 >nul && call venv\Scripts\activate.bat && python main.py"

:: --- [4/5] Wait for backend ------------------------------------------------
echo [4/5] Waiting for backend (Librosa warmup)...
set /a attempts=0
:WAIT_BACKEND
set /a attempts+=1
if %attempts% GTR 60 (
    echo [!] Backend timeout.
    if /i not "%~1"=="/nopause" pause
    goto START_FRONTEND
)
powershell -NoProfile -Command "try { (Invoke-WebRequest -Uri 'http://127.0.0.1:8100/' -UseBasicParsing).StatusCode -eq 200 } catch { exit 1 }" >nul 2>&1
if errorlevel 1 (
    timeout /t 1 /nobreak >nul
    goto WAIT_BACKEND
)
echo [OK] Backend ready!

:: --- [5/5] Starting Frontend -----------------------------------------------
:START_FRONTEND
echo.
echo [5/5] Building and serving Frontend (Vite preview)...
cd /d "%~dp0"

:: Build first: the dev server crashes on Windows/OneDrive-style file locks
:: (EBUSY while watching sources), so a static preview is used instead.
call npm run build
if errorlevel 1 (
    echo [!] Frontend build failed.
    if /i not "%~1"=="/nopause" pause
    goto FRONTEND_DONE
)

start "VocalPrint Frontend" /min cmd /c "chcp 65001 >nul && npm run preview"

echo Waiting for Frontend...
set /a fattempts=0
:WAIT_FRONTEND
set /a fattempts+=1
if !fattempts! GTR 60 (
    echo [!] Frontend timeout.
    goto FRONTEND_DONE
)
powershell -NoProfile -Command "try { (Invoke-WebRequest -Uri 'http://127.0.0.1:3000/' -UseBasicParsing -TimeoutSec 3).StatusCode -eq 200 } catch { exit 1 }" >nul 2>&1
if errorlevel 1 (
    timeout /t 1 /nobreak >nul
    goto WAIT_FRONTEND
)
echo [OK] Frontend ready!

:FRONTEND_DONE
if /i not "%~1"=="/nopause" (
    echo Opening browser...
    start "" "http://127.0.0.1:3000"
)

echo.
echo ============================================
echo    VocalPrint AI is running!
echo    URL: http://127.0.0.1:3000
echo ============================================
if /i "%~1"=="/nopause" exit /b 0
pause
exit /b 0
