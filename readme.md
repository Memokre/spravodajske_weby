# Orange3 Czech News Toolset

A powerful ecosystem of three specialized web scraping and NLP processing add-ons for **Orange Data Mining**. 

This add-on suite allows you to fetch news from various Czech sources (including **Seznam Zprávy**, **iDNES**, **Novinky**, etc.), automatically process the text using advanced lemmatization with Stanza, and precisely filter the corpus for robust text analytics. It is designed to work seamlessly with the **Orange3-Text** add-on.

## 🚀 The Three Widgets

1. **Czech News Scraper**: 
   - **Stealth Scraping:** Uses `Playwright` + `playwright-stealth` to bypass anti-bot detection and handle dynamic JavaScript content.
   - **Local Database:** Automatically saves scraped articles to a local SQLite database (`czech_journals.sqlite`) to prevent duplicate requests and build a historical dataset.
   - **Advanced Filtering:** Filter exported data by custom date ranges or source.

2. **Czech Lemmatizer**:
   - **Morphological Analysis:** Uses Stanford's state-of-the-art NLP models (Stanza) to lemmatize Czech text and extract Part-of-Speech tags.
   - **Multithreading:** Runs background worker processes to utilize multiple CPU cores for massive performance gains.
   - **Database Cache:** Persistently caches lemmatized tokens back into the SQLite database. Reprocessing the same text is instantaneous on subsequent runs.

3. **Czech Corpus Cleaner**:
   - **Linguistic Filtering:** Slices the lemmatized data by selectively keeping specific parts of speech (e.g., Nouns, Verbs, Adjectives).
   - **Word Constraints:** Omit excessively short or long words, and normalize text case.
   - **Text Mining Ready:** Outputs a specialized `Corpus` object ready for Word Clouds and Bag of Words models.

## 🤖 Standalone Automation

You can populate your database with new articles automatically using the scripts in the `Scheduled_scripts/` folder. This is ideal for background scraping or daily updates without opening the Orange3 GUI.

### Quick Start
- **Windows:** Double-click `Scheduled_scripts/run_automation.bat`
- **Linux/Mac:** Run `Scheduled_scripts/run_automation.sh`

### Manual Run
Ensure your environment is activated and run from the project root:
```powershell
# Run the unified scraper (pulls from both hardcoded scrapers and smart learned sites)
python Scheduled_scripts/run_automation.py --new-only --limit 20
```

### Scheduled Task
To run the scraper automatically every night, see the detailed step-by-step setup guide in **`Scheduled_scripts/how_to_setup.md`**.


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
