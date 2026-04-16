# Background Scraping & Automation Setup

This folder contains scripts to run the **Czech News Scraper** and the **Smart Scraper** independently of the Orange3 GUI. This allows you to populate your database while you're not using the application.

## 1. Quick Start

- **For News Scraper (Production):** 
  - Windows: Double-click `news_scraper_bg.bat`
  - Linux/Mac: Run `./news_scraper_bg.sh` in terminal
- **For Smart Scraper (Self-Learning):**
  - Windows: Double-click `smart_scraper_bg.bat`
  - Linux/Mac: Run `./smart_scraper_bg.sh` in terminal

By default, these scripts scrape **10 articles** per source/domain and only save new ones that aren't already in your database.

## 2. Advanced Usage

You can modify the `.bat` or `.sh` files to change the parameters:

- `--limit [number]`: Change how many articles to scrape per source.
- `--sources [names]`: (News Scraper only) List specific sources like `iDnes` or `Novinky.cz`.
- `--domains [urls]`: (Smart Scraper only) List specific domains to scrape.
- `--no-db-match`: (Smart Scraper only) Force scrape everything even if it's already in the database.

## 3. Scheduling with Windows Task Scheduler

To run the scraper automatically every night:
1. Open **Task Scheduler**.
2. Click **Create Basic Task...**
3. Set **Trigger** to `Daily` (e.g., at 03:00).
4. For **Action**, choose `Start a program`.
5. Point it to the full path of `news_scraper_bg.bat` or `smart_scraper_bg.bat`.
6. Ensure the "Start in" field is set to the `Scheduled_scripts` directory.

## 4. Troubleshooting
If the script fails to start, ensure that:
1. Your virtual environment is located in the root folder and named `env`.
2. You have installed all requirements from `requirements.txt`.
3. You are running the scripts from the `Scheduled_scripts` folder.
