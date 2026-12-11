# Background Scraping & Automation Setup

This folder contains standalone scripts to run the **Czech News Scraper** independently of the Orange3 GUI and populate the local SQLite archive.

## 1. Quick Start

- **Windows:** Double-click `run_automation.bat` (or run `..\env\Scripts\python.exe run_automation.py`)
- **Linux/Mac:** Run `./run_automation.sh` (or `../env/bin/python run_automation.py`)

By default, `run_automation.py` scrapes **20 new articles** per source across all registered Czech news portals using **4 concurrent tabs**.

## 2. CLI Arguments

Pass options to `run_automation.py` (or edit `run_automation.bat` / `run_automation.sh`):

- `--sources [names ...]`: Scrape specific portals (e.g. `--sources iDnes.cz seznamzpravy.cz`). Scrapes all portals if omitted.
- `--limit [number]`: Maximum articles per source (default: `20`).
- `--workers [number]`: Maximum concurrent browser tabs (default: `4`).
- `--db-match`: Include already-scraped URLs from the local database instead of scraping only new articles.

## 3. Scheduling with Windows Task Scheduler

To run the scraper automatically every night:
1. Open **Task Scheduler**.
2. Click **Create Basic Task...**
3. Set **Trigger** to `Daily` (e.g., at `03:00`).
4. For **Action**, choose **Start a program** and select `run_automation.bat`.
5. Set **Start in** to the `Scheduled_scripts` directory.

## 4. Troubleshooting

If the script fails to start, verify that:
1. Your Python 3.12 virtual environment is located in the repository root as `env`.
2. You installed the package and dependencies with `pip install -e .[all]`.
3. You installed Playwright's Chromium browser (`playwright install chromium`).
