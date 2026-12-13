@echo off
REM CommDoctor Startup Script - Windows Version
REM Encoding: UTF-8 with BOM, Line endings: CRLF

setlocal enabledelayedexpansion

echo ========================================
echo CommDoctor - Digital Communication Platform
echo ========================================
echo.

REM Get script directory
set "SCRIPT_DIR=%~dp0"
set "SCRIPT_DIR=%SCRIPT_DIR:~0,-1%"

REM Configure Node.js path
set "NODE_PATH=D:\CommDoctor\tools\nodejs"
set "NPM_CACHE=D:\CommDoctor\cache\npm"

REM Check Node.js installation
if not exist "%NODE_PATH%\node.exe" (
    echo [ERROR] Node.js not found at %NODE_PATH%
    echo Please check Node.js installation.
    echo.
    pause
    exit /b 1
)

REM Check Python virtual environment
if not exist "%SCRIPT_DIR%\backend\venv\Scripts\python.exe" (
    echo [ERROR] Python virtual environment not found
    echo Please run: cd backend ^&^& python -m venv venv ^&^& venv\Scripts\pip install -r requirements.txt
    echo.
    pause
    exit /b 1
)

REM Check frontend dependencies
if not exist "%SCRIPT_DIR%\frontend\node_modules\" (
    echo [ERROR] Frontend dependencies not found
    echo Please run: cd frontend ^&^& npm install
    echo.
    pause
    exit /b 1
)

REM Check if ports are already in use
echo [0/3] Checking ports availability...
netstat -ano | findstr ":8000 " | findstr "LISTENING" >nul 2>&1
if !errorlevel! equ 0 (
    echo [WARNING] Port 8000 is already in use
    echo Another process is using the backend port.
    echo Please close it or use a different port.
    echo.
    pause
    exit /b 1
)

netstat -ano | findstr ":5173 " | findstr "LISTENING" >nul 2>&1
if !errorlevel! equ 0 (
    echo [WARNING] Port 5173 is already in use
    echo Another process is using the frontend port.
    echo Please close it or use a different port.
    echo.
    pause
    exit /b 1
)

echo Ports 8000 and 5173 are available.
echo.

REM Set environment variables
set "PATH=%NODE_PATH%;%PATH%"
set "npm_config_cache=%NPM_CACHE%"

echo [1/3] Starting backend service...
cd /d "%SCRIPT_DIR%\backend"
start "CommDoctor Backend" cmd /k "venv\Scripts\python.exe main.py"

REM Wait for backend to initialize
timeout /t 3 /nobreak >nul

REM Verify backend is running AND check port is now occupied by our process
echo [2/3] Verifying backend service...
netstat -ano | findstr ":8000 " | findstr "LISTENING" >nul 2>&1
if !errorlevel! neq 0 (
    echo [ERROR] Backend failed to start - port 8000 not listening
    echo Please check the backend window for error messages.
    echo.
    pause
    exit /b 1
)

REM Additional health check
curl -s http://127.0.0.1:8000/health >nul 2>&1
if !errorlevel! neq 0 (
    echo [WARNING] Backend port is listening but health check failed
    echo This may indicate the backend is still starting or an old process is running.
    echo Please verify the backend window shows "Uvicorn running on http://127.0.0.1:8000"
    echo.
    pause
    exit /b 1
)
echo Backend service is healthy.

echo [3/3] Starting frontend dev server...
cd /d "%SCRIPT_DIR%\frontend"
start "CommDoctor Frontend" cmd /k ""%NODE_PATH%\npm.cmd" run dev"

REM Wait for frontend to initialize
timeout /t 5 /nobreak >nul

REM Verify frontend is running
netstat -ano | findstr ":5173 " | findstr "LISTENING" >nul 2>&1
if !errorlevel! neq 0 (
    echo [ERROR] Frontend failed to start - port 5173 not listening
    echo Please check the frontend window for error messages.
    echo.
    pause
    exit /b 1
)

REM Additional HTTP check for frontend
curl -s http://localhost:5173 >nul 2>&1
if !errorlevel! neq 0 (
    echo [WARNING] Frontend port is listening but HTTP check failed
    echo The frontend may still be initializing. Please check http://localhost:5173 in a few seconds.
)

echo.
echo ========================================
echo Services started successfully!
echo ========================================
echo Backend API: http://127.0.0.1:8000
echo Frontend: http://localhost:5173
echo.
echo Two CMD windows should be open:
echo   - CommDoctor Backend (port 8000)
echo   - CommDoctor Frontend (port 5173)
echo.
echo Press any key to close this window...
echo (Services will continue running in separate windows)
pause >nul
