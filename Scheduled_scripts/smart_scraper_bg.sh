#!/bin/bash
# Move to project root
cd ..

echo "======================================================"
echo "ORANGE3 CZECH JOURNALS - BACKGROUND SMART SCRAPER"
echo "======================================================"

# Run using the project's virtual environment
./env/bin/python Scheduled_scripts/run_smart_automation.py --limit 10

echo "Scraping session completed."
