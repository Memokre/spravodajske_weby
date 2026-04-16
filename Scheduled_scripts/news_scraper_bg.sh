#!/bin/bash
# Move to project root
cd ..

echo "======================================================"
echo "ORANGE3 CZECH JOURNALS - BACKGROUND NEWS SCRAPER"
echo "======================================================"

# Run using the project's virtual environment
./env/bin/python Scheduled_scripts/run_news_automation.py --new-only --limit 10

echo "Scraping session completed."
