@echo off
echo ==============================================
echo 🚀 BOOTING UP LOGO RETRIEVAL SYSTEM
echo ==============================================

echo.
echo [1/2] Starting Backend Server (Flask)...
start "Logo Search Backend" cmd /k "cd backend && python app.py"

echo.
echo [2/2] Starting Frontend Server (Vite/React)...
start "Logo Search Frontend" cmd /k "cd frontend && bun run dev"

echo.
echo ==============================================
echo 🎉 ALL SYSTEMS INITIATED!
echo Keep both terminal windows open to use the app.
echo ==============================================
pause
