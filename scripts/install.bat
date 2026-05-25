@echo off
echo.
echo ==================================================
echo   Premiere Claude XML Round-Trip -- Installer
echo ==================================================
echo.

where python >nul 2>nul
if %ERRORLEVEL% neq 0 (
  echo [ERROR] Python not found. Install from https://python.org
  echo         Make sure to check "Add Python to PATH" during install.
  pause
  exit /b 1
)

echo [OK] Python found
echo.
echo [*] Installing dependencies...
python -m pip install -r requirements.txt
echo [OK] Dependencies installed
echo.
echo ==================================================
echo   Installation complete!
echo ==================================================
echo.
echo NEXT STEPS:
echo   1. Set your API key (run in Command Prompt):
echo      set ANTHROPIC_API_KEY=sk-ant-...
echo.
echo   2. In Premiere: File ^> Export ^> Final Cut Pro XML
echo.
echo   3. Run:
echo      python main.py --input my_sequence.xml --skill documentary
echo.
echo   4. Import the output XML back into Premiere
echo.
pause
