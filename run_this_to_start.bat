@echo off
echo Starting Logo Search System...

:: Start Backend in a new window
start cmd /k "cd backend && ..\.venv\Scripts\python app.py"

:: Start Frontend in a new window
start cmd /k "cd frontend && bun run dev"

echo Servers are starting. Please wait a few seconds and then go to http://127.0.0.1:5173
pause
