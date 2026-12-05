@echo off
REM Double-click to launch CamGrid on Windows.
cd /d "%~dp0"
where python >nul 2>nul && (python NYC_CamGrid.py & goto :end)
where py >nul 2>nul && (py NYC_CamGrid.py & goto :end)
echo Python 3 was not found. Install it from https://www.python.org/downloads/ (check "Add python.exe to PATH").
:end
pause
