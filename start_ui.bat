@echo off
setlocal enabledelayedexpansion

title RTL Verification System - Web Dashboard

REM Navigate to project root directory
cd /d "%~dp0"

echo ======================================================================
echo  AI-Assisted RTL Verification System - Launching Dashboard
echo ======================================================================
echo.

REM 1. Check and Configure Icarus Verilog PATH
where iverilog >nul 2>&1
if %ERRORLEVEL% neq 0 (
    if exist "C:\msys64\ucrt64\bin\iverilog.exe" (
        set "PATH=C:\msys64\ucrt64\bin;!PATH!"
        echo [*] Added Icarus Verilog [MSYS2 UCRT64] to PATH.
    ) else if exist "C:\iverilog\bin\iverilog.exe" (
        set "PATH=C:\iverilog\bin;!PATH!"
        echo [*] Added Icarus Verilog [C:\iverilog\bin] to PATH.
    ) else if exist "C:\Program Files\iverilog\bin\iverilog.exe" (
        set "PATH=C:\Program Files\iverilog\bin;!PATH!"
        echo [*] Added Icarus Verilog to PATH.
    ) else (
        echo [!] Warning: iverilog not detected on PATH or standard locations.
        echo     Install Icarus Verilog if simulation feedback is required.
    )
) else (
    echo [*] Icarus Verilog simulator detected.
)

REM 2. Check Python and Virtual Environment
if not exist ".venv\Scripts\python.exe" (
    echo [!] Virtual environment [.venv] not found.
    echo [*] Checking system Python...
    where py >nul 2>&1
    if !ERRORLEVEL! equ 0 (
        echo [*] Creating .venv with Python...
        py -3.11 -m venv .venv 2>nul || py -3 -m venv .venv
    ) else (
        where python >nul 2>&1
        if !ERRORLEVEL! equ 0 (
            echo [*] Creating .venv with system python...
            python -m venv .venv
        ) else (
            echo [X] Error: Python was not found on your system!
            echo     Please install Python 3.11 and add it to PATH.
            pause
            exit /b 1
        )
    )

    echo [*] Installing dependencies from requirements.txt...
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)

echo [*] Virtual environment verified [.venv].

REM 3. Automatically open the Web UI in the default browser after server launch
echo [*] Launching browser at http://127.0.0.1:8000 ...
start "" cmd /c "timeout /t 2 /nobreak >nul & start http://127.0.0.1:8000"

REM 4. Start the Web Server
echo [*] Starting Web UI server on http://127.0.0.1:8000 ...
echo [*] The local model (Ollama, qwen2.5-coder:1.5b) is loaded on the GPU in the background.
echo [*] Demo steps: DEMO.md
echo [*] Press Ctrl+C in this console window to stop the server.
echo.

".venv\Scripts\python.exe" scripts\run_ui.py

if %ERRORLEVEL% neq 0 (
    echo.
    echo [X] Server stopped unexpectedly or exited with an error.
    pause
)
