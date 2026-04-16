@echo off
:: This script runs the standard News Scraper (iDNES, Novinky, etc.) 
:: with a limit of 10 new articles per source.

echo ======================================================
echo ORANGE3 CZECH JOURNALS - BACKGROUND NEWS SCRAPER
echo ======================================================

:: Move to project root
cd ..

:: Run using the project's virtual environment
.\env\Scripts\python.exe Scheduled_scripts\run_news_automation.py --new-only --limit 10

echo.
echo Scraping session completed.
pause
