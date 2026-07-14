@echo off
echo ===================================================
echo 🚀 STARTING LOGO SEARCH SYSTEM (AUTO-SETUP)
echo ===================================================
echo.

:: 1. Check if Python is installed
python --version >nul 2>&1
if %ERRORLEVEL% neq 0 (
    echo [!] Python is not installed or not in your PATH. Please install Python 3.9+.
    pause
    exit /b
)

:: 2. Setup Virtual Environment for Backend
echo [*] Setting up Backend Virtual Environment...
cd backend
if not exist "..\.venv" (
    echo [*] Creating new virtual environment...
    python -m venv ..\.venv
)

echo [*] Activating virtual environment and installing dependencies...
call ..\.venv\Scripts\activate.bat
python -m pip install --upgrade pip >nul 2>&1
python -m pip install -r requirements.txt

:: 3. Start the Flask Backend
echo [*] Starting Backend Server...
start "Logo Search Backend" cmd /k "call ..\.venv\Scripts\activate.bat && python app.py"

:: 4. Start the Frontend
echo [*] Starting Frontend Server...
cd ..\frontend
start "Logo Search Frontend" cmd /k "bun run dev"

echo.
echo ===================================================
echo ✅ SUCCESS! Servers are starting up...
echo 🌐 The Frontend will be available at: http://localhost:5173
echo ===================================================
pause
