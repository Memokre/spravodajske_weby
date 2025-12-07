# Orange3 Czech News Scraper

A powerful, stealth-oriented web scraping add-on for **Orange Data Mining**. 

This add-on allows you to fetch financial news and articles from various sources (currently **Yahoo Finance**), store them in a local database, and export them directly into Orange workflows for text analysis. It is designed to work seamlessly with the **Orange3-Text** add-on.

## 🚀 Features

* **Stealth Scraping:** Uses `Playwright` + `playwright-stealth` to bypass anti-bot detection and handle dynamic JavaScript content.
* **Asynchronous Architecture:** Fast, concurrent scraping of multiple articles.
* **Local Database:** Automatically saves scraped articles to a local SQLite database (`czech_journals.sqlite`) to prevent duplicate requests and build a historical dataset.
* **Advanced Filtering:** Filter exported data by:
    * **Time:** Today, Yesterday, This Week, Last X Days, or Custom Date Ranges.
    * **Source:** Select specific news sources from your database.
* **Text Mining Ready:** Outputs data as:
    * **Data Table:** Standard Orange table with metadata.
    * **Corpus:** Specialized object for `Orange3-Text` (connects directly to *Bag of Words*, *Word Cloud*, etc.).

## 📋 Prerequisites

* **Python 3.8+**
* **Orange3 Data Mining**
* **Google Chrome / Chromium** (managed automatically by Playwright)

## 🛠️ Installation

> **⚠️ CRITICAL REQUIREMENT: Python 3.10**
> This add-on requires a stable **Python 3.10** environment to function correctly with Orange3 and Playwright. Newer versions (like 3.13) are known to cause compatibility issues with Orange widgets.
>
> **Install Python 3.10 on Windows via Winget:**
> ```powershell
> winget install -e --id Python.Python.3.10
> ```
> *After installing, restart your terminal before proceeding.*

### 1. Prepare the Files
1.  Unzip the provided project archive to a folder on your computer.
2.  Open your terminal (Command Prompt or PowerShell) as Administrator and navigate into that folder:
    ```bash
    cd path/to/unzipped/folder
    ```

### 2. Set Up Environment & Install
It is highly recommended to use a virtual environment to enforce Python 3.10 usage.

```bash
# 1. Create and activate a Python 3.10 virtual environment
py -3.10 -m venv venv
.\venv\Scripts\activate

# 2. Install the add-on and dependencies
pip install -e .

# 3. Install the browser binaries for Playwright (Critical Step)
playwright install chromium

# 4. Install the Text Mining add-on (Required for Corpus features)
pip install Orange3-Text
 ```