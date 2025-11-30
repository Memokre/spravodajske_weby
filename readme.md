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

### 1. Prepare the Files
1.  Unzip the provided project archive (e.g., `spravodajske_weby.zip`) to a folder on your computer.
2.  Open your terminal (Command Prompt or PowerShell) as admin and navigate into that folder:
    ```bash
    cd path/to/unzipped/folder
    ```

### 2. Install Dependencies & Add-on
It is recommended to install the add-on in "editable" mode. This allows the add-on to run directly from your folder.

```bash
# 1. Install the add-on and its python dependencies
pip install -e .

# 2. Install the browser binaries for Playwright (Critical Step)
playwright install chromium

pip install Orange3-Text
  ```

If you encounter any Qt related errors, run:
 ```bash
    pip install -r requirments.txt
    ```
