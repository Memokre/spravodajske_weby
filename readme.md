# Orange3 Czech Journals

A local-first **Orange Data Mining** add-on (**Orange3-Czech-Journals** v0.2.5) providing **24 widgets** for end-to-end acquisition, cleaning, NLP labelling, filtering, exploration, and longitudinal visualisation of Czech news corpora. Designed to integrate with **Orange3-Text**.

## 📦 What Ships With the Repository

Everything needed to run the add-on and browse its documentation is included directly in the repository:
- All **24 Orange3 widgets**, icons, and interactive HTML visualisation templates (`template.html`).
- Pre-built offline **HTML & PDF help documentation** (`Addons/Czech_journals/doc/html/` — wired directly into Orange's `?` Help button; no manual Sphinx/doc build needed).
- Built-in Czech linguistic metadata, topic maps, and configuration data (`Addons/Czech_journals/DATA/`).
- Standalone CLI automation scripts (`Scheduled_scripts/`).

> **Note on External NLP Models:** Large neural model weights are **not** committed to Git. Instead, they are downloaded **on demand** from Hugging Face, Stanza, or ÚFAL via the built-in *Download Model* buttons inside the widgets (see [External Models & Local Storage](#-external-models--local-storage) below). Once downloaded, all processing runs **100% locally** with no external APIs.

## 🧩 The 24 Widgets by Pipeline Stage

1. **Acquisition & Preparation**
   - **News Scraper:** Stealth Playwright scraping for Czech news portals plus local SQLite archive storage.
   - **Database Insights:** Exports articles from the local SQLite archive by date range, domain, author, and cache state, and manages cache cleanup.
   - **Data Transformer:** Converts any arbitrary Orange `Table` into an Orange `Corpus` with interactive column role and type assignment.
   - **Article Similarity:** Detects and deduplicates near-duplicate articles using SimHash, Shingle Verified (Jaccard + Containment), TF-IDF Cosine, or MiniLM Embedding Cosine.
2. **Cleaning**
   - **Lemmatizer:** Runs Stanza Czech lemmatization and POS tagging with SQLite word/article caching.
   - **NER Cleaner:** Normalizes, merges, and filters named-entity variants (including batch auto-rules).
   - **Corpus Cleaner:** Filters lemmatized tokens by POS tags, word length, and known Czech bigrams.
3. **Labelling**
   - **NER Labeler:** Extracts `PERSON`, `ORGANIZATION`, `LOCATION`, and `MISC` entities locally.
   - **Sentiment Labeler:** Predicts document or sentence-level polarity and emotional tone locally using Czech BERT/RoBERTa models.
   - **Entity Sentiment Labeler:** Scores BERT sentiment targeted at specific entities in context using Stanza clause/role isolation.
   - **Topic Map Labeler:** Assigns topic labels and probability distributions from trained statistical, vector, or transformer models.
4. **Filtering**
   - **Entity Filter:** Subsets the corpus by selected named entities and entity types.
   - **Topic Filter:** Subsets the corpus by topic ratios (`OR` / `AND` modes) and emits active rule tables.
   - **Sentiment Filter:** Subsets the corpus by polarity, emotion, or probability thresholds.
   - **Dynamic Theme Filter:** Filters classified articles by theme status, novelty, and selected themes.
5. **Exploration**
   - **Article Insights:** Inspects individual articles with inline dropdowns (`TOPICS`, `NER`, `SENTIMENT`, `THEMES`), sorting, custom column mapping, and similar-article browsing.
   - **Topic Insights:** Examines global topic keywords, absolute word counts, and per-article topic distributions.
   - **Relationship Insights:** Queries co-occurrence and shortest-path connections across entities, topics, themes, authors, sentiment, sources, and articles.
   - **Dynamic Themes:** Clusters recent target articles against a historical baseline to track `emerging`, `ongoing`, `decaying`, `resurfacing`, and `passed` themes with continuous daily decay timelines.
6. **Visualisation**
   - **Relationship Visualizer:** Interactive graph visualisation of entity/topic relationships with SVG/PNG export.
   - **Universal Distribution Diagram:** Stacked bar distributions across topics, sentiment, emotions, NERs, or any custom column.
   - **Universal Co-occurrence Matrix:** Interactive 2D co-occurrence heatmap with independent row/column projection, sorting, and custom column support.
   - **Universal Over Time Visual:** Longitudinal line, stacked, and column trend charts with dynamic timeframes (`1h`–`Monthly`), date range filtering, and custom column support.
7. **Export**
   - **Corpus Attribute Extractor:** Flattens corpus annotations (topics, sentiment, NERs) into clean Orange tables (`Expanded`, `Catalog`, `Wide`).

## 🧠 External Models & Local Storage

First-time use of NLP/transformer widgets requires an internet connection to download model weights into local cache (reused offline afterwards):
- **Hugging Face models:** Czech polarity BERT & emotion RoBERTa (`Sentiment Labeler`, `Entity Sentiment Labeler`), RobeCzech NER (`NER Labeler`), and `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (`Dynamic Themes` BERTopic mode & `Article Similarity` Embedding Cosine mode).
- **Stanza Czech (`cs`):** Downloaded via `Lemmatizer` (also used by `Entity Sentiment Labeler` for clause/role parsing).
- **ÚFAL NameTag:** Optional fast Czech NER engine downloaded via `NER Labeler`.
- **SQLite Archive & Caches:** Scraped articles, Stanza word/article caches, and NER cleaning rules are stored locally in SQLite and managed from `Database Insights`.
- **Hardware:** Runs on CPU out of the box; PyTorch automatically uses a CUDA GPU when available. Heavy transformer inference runs in isolated subprocesses to keep the Orange GUI responsive.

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

* **Python 3.11–3.13** (**Python 3.12** recommended)
* **Chromium** (installed automatically via Playwright in Step 4)
* **Internet access** during initial setup, Playwright browser install, and first-time model downloads from Hugging Face / Stanza

## 🛠️ Installation

> **⚠️ PYTHON REQUIREMENT: Python 3.11–3.13 (3.12 recommended)**
> This add-on supports Python 3.11 through 3.13 (`>=3.11,<3.14`), with **Python 3.12** recommended as the primary tested environment.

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
Using a virtual environment is strongly recommended. `pip install -e .` installs Orange3, Orange3-Text, Playwright, PyTorch, Transformers, Stanza, and all other dependencies declared in `setup.py`.

**Windows (PowerShell):**
```powershell
py -3.12 -m venv env
.\env\Scripts\activate
pip install -e .
```

**macOS / Linux (Bash):**
```bash
python3.12 -m venv env
source env/bin/activate
pip install -e .
```

### 4. Install Playwright Browser Binaries (Required for Scraping)
```bash
playwright install chromium
```

### 5. Launch Orange Data Mining
With the virtual environment activated:
```bash
python -m Orange.canvas
```
The **Czech Journals** category (24 widgets) will appear in the left widget toolbox. Open any NLP widget (e.g., `Lemmatizer`, `NER Labeler`, `Sentiment Labeler`, or `Dynamic Themes`) and click its **Download Model** button on first use to fetch the required local model weights.
