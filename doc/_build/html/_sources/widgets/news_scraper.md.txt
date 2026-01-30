Czech News Scraper
==================

Scrapes articles from various Czech news portals and saves them to a local database.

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

The widget operates in three main modes (tabs):

**1. Scraper Tab**
This is the main control area for acquiring new data.
- **Select Sources**: Choose which websites to scrape.
- **Max Articles**: Limit the number of articles to download per source in this run.
- **Only New**: If checked, the scraper will skip URLs that already exist in the database (faster).
- **Start/Stop**: Controls the scraping process.

**2. Database Tab**
Manages the locally stored data.
- **Records Count**: Shows how many articles are currently saved in your local SQL database.
- **Maintenance**: Options to clear the database or export specific views.

**3. Logs Tab**
Displays real-time logs, progress updates, and error messages during the scraping process.

**Notes**
- The widget saves data incrementally. You can stop scraping and resume later; data already fetched is saved to the internal database.
- The output signals (**Data** and **Corpus**) are updated automatically when scraping finishes or when you interact with database controls.