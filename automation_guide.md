# Automation & Standalone Scraping Guide

This guide explains how to run the news scraper independently of the Orange3 GUI. This is useful for scheduled tasks (e.g., scraping every night) to keep your database populated with fresh articles.

## 1. Manual Execution

To run the scraper from your terminal (CMD or PowerShell), navigate to the project root and ensure your virtual environment is activated.

### Basic command (All sources, 10 articles each):
```powershell
python run_automation.py
```

### Advanced usage:
- **Specific sources**: `python run_automation.py --sources "iDNES.cz" "Novinky.cz"`
- **Higher limit**: `python run_automation.py --limit 50`
- **Only new articles**: `python run_automation.py --new-only` (Useful for daily runs)

## 2. Automated Scheduling

### Windows (Task Scheduler)
You can schedule the scraper to run automatically at a specific time using Windows Task Scheduler and a simple PowerShell command.

#### The PowerShell Trigger Command
This command activates the environment, enters the directory, and runs the script:
```powershell
powershell.exe -ExecutionPolicy Bypass -Command "& { cd 'C:\Path\To\Orange_datamining'; .\venv\Scripts\activate; python run_automation.py --new-only }"
```
*(Replace `C:\Path\To\Orange_datamining` with your actual project path)*

#### Step-by-Step Task Scheduler Setup:
1.  Open **Task Scheduler**.
2.  Click **Create Basic Task...** on the right sidebar.
3.  **Name**: `Orange News Scraper`.
4.  **Trigger**: Select `Daily` and set your preferred time (e.g., 2:00 AM).
5.  **Action**: Select `Start a program`.
6.  **Program/script**: `powershell.exe`
7.  **Add arguments (optional)**:
    ```powershell
    -ExecutionPolicy Bypass -Command "& { cd 'C:\Users\tomas\Desktop\Orange_datamining'; .\venv\Scripts\activate; python run_automation.py --new-only }"
    ```
8.  Click **Finish**.

### macOS / Linux (Cron)
On Unix-like systems, use `cron` to schedule your background tasks.

1.  Open your crontab editor:
    ```bash
    crontab -e
    ```
2.  Add a line to run the scraper every night at 2:00 AM:
    ```bash
    00 02 * * * /path/to/project/venv/bin/python /path/to/project/run_automation.py --new-only >> /path/to/project/scraper.log 2>&1
    ```
    *(Note: Use absolute paths to both the python executable inside your venv and the script itself.)*

## 3. Benefits of Standalone Scraping
- **Efficiency**: Scrapes in the background without needing the Orange3 UI open.
- **Freshness**: When you open Orange3 to analyze data, the database is already pre-filled with the latest news.
- **Reliability**: Round-robin scraping and stealth mode ensure the process remains undetected by servers even when run as a background task.
