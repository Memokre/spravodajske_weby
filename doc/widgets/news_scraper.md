News Scraper
============

Scrapes articles from Czech news portals and stores them in a local SQLite database.

Signals
-------

**Inputs**:

- (None)

**Outputs**:

- **Corpus**: Default output (`Corpus`) suitable for downstream Czech Journals NLP and analysis widgets.
- **Data**: Standard Orange `Table` containing article metadata (`title`, `date_published`, `url`, `source`, `author`) and content.

Description
-----------

The **News Scraper** acquires articles from 18 supported Czech news portals using a shared Playwright browser with parallel front-page harvesting and per-source contexts.

### 1. Scraper Tab

Controls for acquiring new articles:
- **Select Sources**: Choose which portals to scrape across two side-by-side columns using **All** / **None** buttons. Status dots show live progress (`Blue`: Running, `Green`: Limit reached, `Yellow`: Partial, `Red`: Failed, `Gray`: Idle).
- **NEW ARTICLES ONLY**: If checked, scrapes only articles not already present in the local database; when unchecked, previously scraped articles found again are returned from the database.
- **Fill missing from DB**: If fewer new articles are found than the limit, fills remaining slots with the newest matching articles from the database.
- **Article Limit**: Numeric limit plus mode selector (**Total limit** or **Per category limit**).
- **PARALLEL TABS / MAX TABS**: Enables concurrent Playwright tabs (default: enabled, `4` tabs, range `1–16`).
- **START SCRAPING / STOP SCRAPING**: Starts or aborts the run; partial results are emitted live as articles are saved.
- **Save Startup Action (`💾`)**: Saves current sources, limit, limit mode, DB options, and tab concurrency to run automatically when the workflow opens.

### 2. Database Tab

Inspects and exports locally stored articles directly from SQLite, with a **Freeze Outputs (`❄️`)** toggle to lock emitted data across workflow reloads.

### 3. On Start Tab

Displays and manages the saved startup action (`scrape` or `export`) that runs automatically when the `.ows` workflow opens.

### 4. Stats Tab

Shows total stored articles, lemmatized cache coverage, total words, model cache entries, and per-domain breakdown.

### 5. Activity Log Panel

Displays real-time scraping logs, timeouts, and error messages on the right side of the widget.
