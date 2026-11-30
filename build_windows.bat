@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Creating the virtual environment...
    python -m venv .venv || goto :error
    .venv\Scripts\python.exe -m pip install --upgrade pip || goto :error
    .venv\Scripts\python.exe -m pip install -r requirements.txt || goto :error
)

.venv\Scripts\python.exe -m pip install pyinstaller || goto :error
.venv\Scripts\python.exe tools\make_icon.py || goto :error
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean clearhear.spec || goto :error

echo.
echo Build complete: dist\ClearHear\ClearHear.exe
exit /b 0

:error
echo.
echo Build failed. See the message above.
pause
exit /b 1
