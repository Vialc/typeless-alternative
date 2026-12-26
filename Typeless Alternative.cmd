@echo off
rem Instala na primeira vez e abre o Typeless Alternative.
if not exist "%USERPROFILE%\.typeless-alternative\app\app.py" powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0instalar.ps1" || (pause & exit /b 1)
cd /d "%USERPROFILE%\.typeless-alternative\app"
start "" "%USERPROFILE%\.typeless-alternative\venv\Scripts\pythonw.exe" app.py
