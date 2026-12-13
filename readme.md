# Orange3 Czech Journals

A local-first **Orange Data Mining** add-on (**Orange3-Czech-Journals** v0.2.0) providing **23 widgets** for end-to-end acquisition, cleaning, NLP labelling, filtering, exploration, and longitudinal visualisation of Czech news corpora. Designed to integrate with **Orange3-Text**.

## 🧩 The 23 Widgets by Pipeline Stage

1. **Acquisition**
   - **News Scraper:** Stealth Playwright scraping for Czech news portals plus local SQLite archive storage.
   - **Database Insights:** Exports articles from the local SQLite archive by date range, domain, author, and cache state, and manages cache cleanup.
   - **Article Similarity:** Detects and deduplicates near-duplicate articles across sources.
2. **Cleaning**
   - **Lemmatizer:** Runs Stanza Czech lemmatization and POS tagging with SQLite word/article caching.
   - **NER Cleaner:** Normalizes, merges, and filters named-entity variants.
   - **Corpus Cleaner:** Filters lemmatized tokens by POS tags, word length, and known Czech bigrams.
3. **Labelling**
   - **NER Labeler:** Extracts `PERSON`, `ORGANIZATION`, `LOCATION`, and `MISC` entities locally.
   - **Sentiment Labeler:** Predicts document polarity and emotional tone locally.
   - **Entity Sentiment Labeler:** Scores sentiment targeted at specific entities in context.
   - **Topic Map Labeler:** Assigns topic labels and probability distributions from trained Gensim/Tomotopy models.
4. **Filtering**
   - **Entity Filter:** Subsets the corpus by selected named entities and entity types.
   - **Topic Filter:** Subsets the corpus by topic ratios (`OR` / `AND` modes) and emits active rule tables.
   - **Sentiment Filter:** Subsets the corpus by polarity, emotion, or probability thresholds.
   - **Dynamic Theme Filter:** Filters classified articles by theme status, novelty, and selected themes.
5. **Exploration**
   - **Article Insights:** Inspects individual articles with highlighted entities, topics, and metadata.
   - **Topic Insights:** Examines global topic keywords and per-article topic distributions.
   - **Relationship Explorer:** Queries co-occurrence and shortest-path connections across entities and topics.
   - **Dynamic Themes:** Clusters recent target articles against a historical baseline to track `emerging`, `ongoing`, `decaying`, `resurfacing`, and `passed` themes with confidence-based baseline timeline reconstruction.
6. **Visualisation**
   - **Relationship Visualizer:** Interactive graph visualisation of entity/topic relationships.
   - **Universal Distribution Diagram:** Stacked bar distributions across topics, sentiment, emotions, and NERs.
   - **Universal Co-occurrence Matrix:** Interactive 2D co-occurrence heatmap across corpus dimensions.
   - **Universal Over Time Visual:** Longitudinal line, stacked, and normalized trend charts over daily/weekly buckets.
7. **Export**
   - **Corpus Attribute Extractor:** Flattens corpus annotations (topics, sentiment, NERs) into clean Orange tables (`Expanded`, `Catalog`, `Wide`).

## 🤖 Standalone Automation

You can populate your database with new articles automatically using the scripts in the `Scheduled_scripts/` folder. This is ideal for background scraping or daily updates without opening the Orange3 GUI.

### Quick Start
- **Windows:** Double-click `Scheduled_scripts/run_automation.bat`
- **Linux/Mac:** Run `Scheduled_scripts/run_automation.sh`

### Manual Run
Ensure your environment is activated and run from the project root:
```powershell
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
1. Clone or unzip the repository.
2. Open your terminal and navigate into the project folder:
   ```bash
   cd path/to/Orange_datamining
   ```

### 3. Set Up Environment & Install
It is highly recommended to use a virtual environment to enforce Python 3.12 usage. Dependencies are defined in `setup.py` (`pip install -e .[all]` includes scraping and NLP extras).

**Windows (PowerShell):**
```powershell
py -3.12 -m venv venv
.\venv\Scripts\activate
pip install -e .[all]
```

**macOS / Linux (Bash):**
```bash
python3.12 -m venv venv
source venv/bin/activate
pip install -e .[all]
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
