@echo off
echo Starting Unified Scraper Automation...
set PYTHONIOENCODING=utf-8

:: Navigate to the directory where the script is located
cd /d "%~dp0"

:: Activate virtual environment if it exists
if exist "..\env\Scripts\activate.bat" (
    call "..\env\Scripts\activate.bat"
) else (
    echo [INFO] Virtual environment not found at ..\env\Scripts\activate.bat. Using global python.
)

:: Run the script
python run_automation.py

echo.
pause
