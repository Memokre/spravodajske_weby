DB Data Exporter
================

Export scraped articles and cached NLP annotations from the local SQLite database into Orange data workflows.

Signals
-------

**Inputs**:

- (None)

**Outputs**:

- **Data**: A standard Orange Table containing article metadata and text.
- **Corpus**: An Orange Corpus object containing text and metadata attributes.

Description
-----------

The **DB Data Exporter** acts as a primary data source widget for researchers working with existing local archives. It queries the local SQLite database populated by the **News Scraper** and exports subsets of articles or precomputed NLP tokens without needing to re-fetch or re-process articles from the internet.

### 1. Export Tab

Configure SQL query filters to slice the local archive:
- **Timeframe Filter**: Filter by Year/Month, relative days (e.g. past 7, 30, or 90 days), or absolute calendar dates (`From` / `To`).
- **Domain Selection**: Filter articles by source news domain (e.g., idnes.cz, novinky.cz, seznamzpravy.cz).
- **Row Limits & Sorting**: Limit maximum exported articles (e.g. 500, 1000, 5000, or unlimited) and sort by newest or oldest publication date.
- **Export Data Type**: Export raw article tables or precomputed token models (Stanza POS tags, NER tags, Topic assignments).

### 2. Cache & Maintenance Tab

- **Database Size & Status**: Monitor local SQLite file size on disk.
- **VACUUM Defragmentation**: Run database defragmentation and reclaim unused disk space after bulk operations.

### 3. On Start Tab

- **Auto-Export on Startup**: Configure an automatic export query that executes immediately when the Orange workflow is opened.

### 4. Database Stats Tab

- View total stored article counts grouped by source domain and publication timeframe.
