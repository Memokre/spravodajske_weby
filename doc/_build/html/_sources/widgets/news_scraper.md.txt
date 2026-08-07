Czech News Scraper
==================

Scrapes articles from various Czech news portals and saves them to a local database. It combines both hardcoded scraping logic for known sites and a smart scraper engine.

Signals
-------

**Inputs**:
- (None)

**Outputs**:
- **Data**
  A standard Orange Table containing article metadata (title, date, url) and content.
- **Corpus**
  An Orange Corpus object suitable for text analysis tasks.

Description
-----------

The **Czech News Scraper** is a data retrieval widget that connects to supported Czech news websites (e.g., iDNES, Novinky, Deník) to download article text.

The widget operates in three main areas:

**1. Scraper Tab**
This is the main control area for acquiring new data.
- **Select Sources**: Choose which websites to scrape. Hardcoded sources are marked with a 🔒 (Lock Icon).
- **Match Article URLs from DB**: If activated, already scraped articles found again will be returned from the database instead of being downloaded again.
- **Article Limit (per source)**: Limit the number of articles to download per source in this run.
- **START SCRAPING / STOP SCRAPING**: Controls the scraping process.

*Status Signaling Guide:*
- ● **Blue:** Running...
- ● **Green:** Success!
- ● **Red:** Critical Failure!
- ● **Yellow:** Partial Success.
- ● **Gray:** Idle / Pending.

**2. Database Tab**
Manages the locally stored data.
- **Records Count**: Shows how many articles are currently saved in your local SQL database.
- **Maintenance**: Options to clear the database or export specific views.

**3. Logs Sidebar**
Displays real-time logs, progress updates, and error messages during the scraping process. It can be toggled using the "Show Logs >" button.

**Notes**
- The widget saves data incrementally. You can stop scraping and resume later; data already fetched is saved to the internal database.
- The output signals (**Data** and **Corpus**) are updated automatically when scraping finishes or when you interact with database controls.