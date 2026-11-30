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
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean clearhear_onefile.spec || goto :error

echo.
echo Portable build complete: dist\ClearHear.exe
echo Send that single file - no _internal folder is needed.
exit /b 0

:error
echo.
echo Build failed. See the message above.
pause
exit /b 1
