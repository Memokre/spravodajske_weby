@echo off
:: This script runs the Smart Scraper for all learned domains 
:: with a limit of 10 articles each, checking for duplicates in DB.

echo ======================================================
echo ORANGE3 CZECH JOURNALS - BACKGROUND SMART SCRAPER
echo ======================================================

:: Move to project root
cd ..

:: Run using the project's virtual environment
.\env\Scripts\python.exe Scheduled_scripts\run_smart_automation.py --limit 10

echo.
echo Scraping session completed.
pause
