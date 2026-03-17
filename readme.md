# Orange3 Czech News Scraper

A powerful, stealth-oriented web scraping add-on for **Orange Data Mining**. 

This add-on allows you to fetch news and articles from various Czech sources (including **Seznam Zprávy**, **iDNES**, **Novinky**, **České noviny**, and more), store them in a local database, and export them directly into Orange workflows for text analysis. It is designed to work seamlessly with the **Orange3-Text** add-on.

## 🚀 Features

* **Stealth Scraping:** Uses `Playwright` + `playwright-stealth` to bypass anti-bot detection and handle dynamic JavaScript content.
* **Asynchronous Architecture:** Fast, concurrent scraping of multiple articles.
* **Local Database:** Automatically saves scraped articles to a local SQLite database (`czech_journals.sqlite`) to prevent duplicate requests and build a historical dataset.
* **Advanced Filtering:** Filter exported data by:
    * **Time:** Today, Yesterday, This Week, Last X Days, or Custom Date Ranges.
    * **Source:** Select specific news sources from your database.
*   **Text Mining Ready:** Outputs data as:
    *   **Data Table:** Standard Orange table with metadata.
    *   **Corpus:** Specialized object for `Orange3-Text` (connects directly to *Bag of Words*, *Word Cloud*, etc.).
*   **Standalone Automation:** Run the scraper from the command line or schedule it as a Windows task without opening Orange3.

## 🤖 Standalone Automation

You can populate your database with new articles automatically using the `run_automation.py` script. This is ideal for background scraping or daily updates.

### Manual Run
Ensure your environment is activated and run:
```powershell
# Basic run (10 articles per source)
python run_automation.py

# Scrape only new articles not already in the database
python run_automation.py --new-only

# Specific sources and custom limit
python run_automation.py --sources "iDNES.cz" "Novinky.cz" --limit 50
```

### Scheduled Task
To run the scraper automatically every night (e.g., at 2:00 AM):

**Windows (Task Scheduler):**
```powershell
powershell.exe -ExecutionPolicy Bypass -Command "& { cd 'C:\Path\To\Project'; .\venv\Scripts\activate; python run_automation.py --new-only }"
```

**macOS / Linux (Cron):**
```bash
00 02 * * * /path/to/project/venv/bin/python /path/to/project/run_automation.py --new-only
```
*See `automation_guide.md` for a detailed step-by-step setup guide.*


## 📋 Prerequisites

* **Python 3.12**
* **Orange3 Data Mining**
* **Google Chrome / Chromium** (managed automatically by Playwright)

## 🛠️ Installation

> **⚠️ CRITICAL REQUIREMENT: Python 3.12**
> This add-on requires a stable **Python 3.12** environment to function correctly with Orange3 and Playwright. Newer versions (like 3.13) are known to cause compatibility issues with Orange widgets.

### 1. Install Python 3.12

**Windows (via Winget):**
```powershell
winget install -e --id Python.Python.3.12
```

**macOS (via Homebrew):**
```bash
brew install python@3.12
```

**Linux (Ubuntu/Debian):**
```bash
sudo apt update
sudo apt install python3.12 python3.12-venv python3.12-dev
```
*After installing, restart your terminal before proceeding.*

### 2. Prepare the Files
1.  Unzip the provided project archive to a folder on your computer.
2.  Open your terminal and navigate into that folder:
    ```bash
    cd path/to/unzipped/folder
    ```

### 3. Set Up Environment & Install
It is highly recommended to use a virtual environment to enforce Python 3.12 usage.

**Windows (PowerShell):**
```powershell
# 1. Create and activate environment
py -3.12 -m venv venv
.\venv\Scripts\activate

# 2. Install dependencies
pip install -e .
```

**macOS / Linux (Bash):**
```bash
# 1. Create and activate environment
python3.12 -m venv venv
source venv/bin/activate

# 2. Install dependencies
pip install -e .
```

### 4. Install Browser Binaries (Critical Step)
Install the browsers required by Playwright to perform the scraping:
```bash
playwright install chromium
```

### 5. Install Text Mining Add-on
Install the official Orange3-Text add-on to enable Corpus and text analysis features:
```bash
pip install Orange3-Text
```
