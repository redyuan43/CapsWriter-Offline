@echo off
title CapsWriter-Offline GUI Launcher

echo ===============================================
echo       CapsWriter-Offline GUI Launcher
echo ===============================================
echo.

REM Check Python version
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Python not found. Please install Python 3.8+
    echo Download: https://www.python.org/downloads/
    pause
    exit /b 1
)

echo [OK] Python environment detected

REM Check dependencies
echo Checking dependencies...
python -c "import tkinter, numpy, keyboard, websockets, rich, sounddevice, watchdog, pypinyin" >nul 2>&1
if %errorlevel% neq 0 (
    echo Missing required packages, installing...
    pip install numpy keyboard websockets rich pillow sounddevice watchdog pydub pypinyin
    echo Re-checking dependencies...
    python -c "import tkinter, numpy, keyboard, websockets, rich, sounddevice, watchdog, pypinyin" >nul 2>&1
    if %errorlevel% neq 0 (
        echo [ERROR] Package installation failed
        echo Please run manually: pip install numpy keyboard websockets rich pillow sounddevice watchdog pydub pypinyin
        pause
        exit /b 1
    )
)

echo [OK] Dependencies check passed

REM Check server connection
echo Checking server connection...
python -c "import socket; s=socket.socket(); s.settimeout(1); s.connect(('127.0.0.1', 6016)); s.close()" >nul 2>&1
if %errorlevel% neq 0 (
    echo [WARNING] Server not started
    echo Please start server first: python core_server.py
    echo.
    echo Continue without server? GUI will have limited functionality
    choice /c YN /n /m "Continue? (Y/N): "
    if %errorlevel% equ 2 (
        echo Program exit
        pause
        exit /b 0
    )
)

echo.
echo Starting CapsWriter GUI...
echo.
echo Usage Instructions:
echo    Hold Ctrl key for voice input
echo    Hold Ctrl+Shift for hotword training
echo    Drag the orb to move position
echo    Right-click for menu
echo    Double-click for hotword training
echo.

REM Start GUI
python gui_client_windows.py

if %errorlevel% neq 0 (
    echo.
    echo [ERROR] GUI startup failed. Possible reasons:
    echo    1. Server not started
    echo    2. Missing Python packages
    echo    3. Audio device issues
    echo.
    pause
)

echo.
echo Program exited
pause