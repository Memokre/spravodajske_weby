Database Insights
=================

Export scraped articles and cached NLP annotations from the local SQLite database into Orange data workflows, and manage local database caches.

Signals
-------

**Inputs**:

- (None)

**Outputs**:

- **Data**: A standard Orange Table containing article metadata and text.
- **Corpus**: An Orange Corpus object containing text and metadata attributes.

Description
-----------

The **Database Insights** widget acts as a primary data source and repository manager for researchers working with local archives. It queries the local SQLite database populated by the **News Scraper** and exports subsets of articles or precomputed NLP tokens without needing to re-fetch or re-process articles from the internet.

### 1. Export Tab

Configure SQL query filters to slice the local archive:
- **Timeframe Filter**: Filter by Year/Month, relative days (e.g. past 7, 30, or 90 days), or absolute calendar dates (`From` / `To`).
- **Domains & Authors Selection**: Two-column searchable checklists for **Domains** and **Authors** (combined with `AND`), splitting co-authors into individual entries with an **Allow co-authors** toggle (enabled by default).
- **Row Limits & Sorting**: Limit maximum exported articles (`Per Whole Corpus`, `Per Source (Domain)`, or `Per Author`) and sort by newest or oldest publication date.
- **Export Data Type**: Export raw article tables or precomputed token models (Stanza POS tags, NER tags, Topic assignments).

### 2. Cache & Maintenance Tab

- **Database Size & Status**: Monitor local SQLite file size on disk.
- **Clear Cache**: Independently prune **Stanza Word Cache**, **Model Cache**, and **Tagged Content** older than a chosen number of days.
- **VACUUM Defragmentation**: Run database defragmentation and reclaim unused disk space after bulk operations.

### 3. Article Maintenance Tab

- Inspect, search, and delete individual stored articles or domain subsets directly from the local SQLite database.

### 4. On Start Tab

- **Auto-Export on Startup**: Configure an automatic export query that executes immediately when the Orange workflow is opened.

### 5. Activity Log Tab

- Monitor database queries, export counts, and maintenance logs.
