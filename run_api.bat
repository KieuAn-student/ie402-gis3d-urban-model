@echo off
cd /d "%~dp0"
"C:\Users\admin\AppData\Local\Python\pythoncore-3.14-64\python.exe" -m uvicorn backend_api.main:app --reload --port 8000
pause
