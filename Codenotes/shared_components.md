# Module Analysis: Shared Components

This document describes the shared modules that provide common, reusable functionality to both the **Czech News Scraper** and the **Czech Corpus Cleaner** widgets. These modules handle database interactions and data type transformations.

## 1. `database.py`

This module serves as the exclusive data access layer for the addon's `SQLite` database. It centralizes all database operations, ensuring consistency and making the database easy to manage.

### Purpose

-   **Data Persistence**: To persistently store news articles scraped from the web. This prevents data loss between sessions and eliminates the need to re-scrape articles that have already been collected.
-   **State Tracking**: By keeping a record of all scraped URLs, it allows the scraper to intelligently fetch only new articles.

### Key Features & Functions

-   **Database Location**: The database is a single file named `db1.1.sqlite` located in the project's root directory.
-   **`init_db()`**: This function creates the `articles` table with the correct schema if it doesn't already exist. It also includes a **migration utility** that checks for an older database file (`db1.0.sqlite`) and, if found, migrates its data to the new schema before renaming the old file.
-   **`save_article(article_data)`**: Takes a dictionary representing a scraped article and executes an `INSERT OR REPLACE` query. The `UNIQUE` constraint on the `url` column ensures that if an article with the same URL is saved again, it updates the existing record instead of creating a duplicate.
-   **`filter_new_urls(urls)`**: A crucial function for the scraper's efficiency. It takes a large list of URLs harvested from a website's front page and returns only the URLs that are **not** already present in the `articles` table.
-   **`classify_urls(urls)`**: An alternative to the above function used when the "Match Article URLs from DB" option is enabled. It partitions a list of URLs into two: a list of full article data for URLs that were found in the database, and a list of string URLs for those that were not.
-   **UI Support Functions**:
    -   `get_source_counts_filtered(...)`: Queries the database to count how many articles are stored for each source within a given date range. This is used to populate the list in the "Database" tab of the scraper widget.
    -   `fetch_articles_filtered(...)`: Retrieves full article data from the database based on a set of filters (date range, sources, limit per source, sort order). This powers the "EXPORT ARTICLES" functionality in the "Database" tab.

## 2. `funcs.py`

This module contains helper functions for data transformation, acting as a bridge between the raw Python data structures used by the addon and the specific data types required by the Orange framework.

### Purpose

-   **Data Type Conversion**: To convert standard Python objects (like lists of dictionaries) into `Orange.data.Table` and `orangecontrib.text.corpus.Corpus` objects that can be passed through Orange widget outputs.
-   **Decoupling**: It decouples the core logic of the widgets from the specifics of Orange's data structures.

### Key Features & Functions

-   **`transform_to_corpus(rows)`**: This is the most important function in the module.
    -   **Input**: It takes a list of dictionaries, where each dictionary represents an article (or a document).
    -   **Domain Definition**: It defines the structure of the output `Corpus` by creating a `Domain`. This involves specifying the metadata columns (`metas`) such as `title`, `source`, `author`, `full_content`, `url`, and `date_published`. It correctly uses `StringVariable` for text fields and `TimeVariable` for the date, which is crucial for Orange to handle time-series data correctly.
    -   **Data Formatting**: It iterates through the input rows, ensuring each value is correctly formatted (e.g., converting date strings or timestamps into a numerical timestamp format that `TimeVariable` expects).
    -   **Corpus Creation**: Finally, it assembles the data into the required `numpy` array format and calls `Corpus.from_numpy` to generate the final `Corpus` object.
    -   **Graceful Failure**: It checks if the required Orange libraries (`HAS_ORANGE`) are available, preventing crashes if the code is run outside of a full Orange environment.
