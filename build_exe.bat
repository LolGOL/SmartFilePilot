@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] .venv not found. Create virtual environment and install requirements-dev.txt.
    exit /b 1
)

if not exist ".venv\Scripts\pyinstaller.exe" (
    echo [ERROR] PyInstaller not found in .venv. Run: .venv\Scripts\pip.exe install -r requirements-dev.txt
    exit /b 1
)

echo [1/3] Generating assets\app.ico...
".venv\Scripts\python.exe" "scripts\generate_icon.py"
if errorlevel 1 exit /b %errorlevel%

echo [2/3] Cleaning old build and dist...
if exist "build" rmdir /s /q "build"
if exist "dist" rmdir /s /q "dist"

echo [3/3] Building SmartFilePilot.exe...
".venv\Scripts\pyinstaller.exe" --noconfirm --clean --onefile --windowed --name SmartFilePilot --icon assets\app.ico --add-data "assets\app.ico;assets" main.py
if errorlevel 1 exit /b %errorlevel%

echo [OK] Ready: "%~dp0dist\SmartFilePilot.exe"
endlocal
