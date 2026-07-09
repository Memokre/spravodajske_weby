#!/bin/bash
echo "Starting Unified Scraper Automation..."
export PYTHONIOENCODING=utf-8

# Navigate to the directory where the script is located
cd "$(dirname "$0")"

# Activate virtual environment if it exists
if [ -f "../env/bin/activate" ]; then
    source ../env/bin/activate
else
    echo "[INFO] Virtual environment not found at ../env/bin/activate. Using global python."
fi

# Run the script
python3 run_automation.py

echo ""
read -p "Press [Enter] to continue..."
