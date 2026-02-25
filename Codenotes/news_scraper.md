# Module Analysis: Czech News Scraper

This document provides a detailed breakdown of the **Czech News Scraper** widget (`OWNewsScraper`).

## 1. Purpose

The Czech News Scraper is an Orange widget designed to automate the process of fetching news articles from a predefined list of Czech news websites. It coordinates multiple scrapers, saves the data to a persistent database, and outputs the results as an Orange `Corpus` for further analysis.

## 2. File Breakdown

### `ow_news_scraper.py`

This script is the main entry point and orchestrator for the widget from Orange's perspective.

-   **Class**: `OWNewsScraper(OWWidget)`
-   **Responsibilities**:
    -   **UI Management**: It initializes the main widget window and creates the tabbed layout containing the "Scraper," "Database," and "Logs" tabs.
    -   **Threading**: To prevent the Orange GUI from freezing during the time-consuming scraping process, it spawns a background `threading.Thread`. The `_scraping_worker` method is the target for this thread.
    -   **Signal Handling**: It uses `pyqtSignal` to establish a safe communication channel between the background scraping thread and the main GUI thread. This is used for:
        -   `sig_log`: Sending log messages to the UI.
        -   `sig_progress`: Updating the progress bar.
        -   `sig_finished`: Notifying the UI when the scraping process is complete.
        -   `sig_partial_data`: Sending batches of scraped data to the output as they become available.
    -   **Data Output**: It defines the widget's `Outputs` (`Data` and `Corpus`). The `process_output` method is responsible for converting the raw scraped data (list of dictionaries) into a `Corpus` object using the shared `funcs.transform_to_corpus` function before sending it.

### `orchestrator.py`

This is the technical core of the scraping operation. It's responsible for managing the `asyncio` event loop and coordinating the individual scrapers.

-   **Primary Function**: `run_scraper(...)` which is called by the `_scraping_worker` in the main widget. It starts the `asyncio` event loop and calls `_run_round_robin`.
-   **`_run_round_robin` (async function)**:
    1.  **Initialization**: Creates `BrowserManager` instances for each selected news source.
    2.  **Phase 1: Link Harvesting**: It iterates through each source, opens a browser page, and calls the source's specific `get_front_page_links` function to gather a list of potential article URLs.
    3.  **Phase 2: Database Filtering**: It takes the harvested URLs and uses `database.filter_new_urls` or `database.classify_urls` to determine which URLs are new and need to be scraped, and which are already in the database.
    4.  **Phase 3: Article Scraping**: It enters a loop, scraping one article at a time from each source in a "round-robin" fashion. This distributes the load and makes the process feel more responsive. For each new URL, it calls the source's `scrape_article` function.
    5.  **Data Handling**: After an article is successfully scraped, it's saved to the database via `database.save_article`, and the data is passed to the `on_data_ready_callback` to be sent to the widget's output in real-time.
    -   **Error Handling & Control**: It includes logic to handle exceptions during scraping and respects the `stop_check_callback` to gracefully terminate the process if the user clicks the "STOP" button.

### `scrapers/base_scraper.py`

This module provides the foundation for browser automation.

-   **`BrowserManager` Class**: This class abstracts away the complexity of managing Playwright.
    -   `start()`/`stop()`: Methods to launch and cleanly shut down the global Chromium browser instance.
    -   `create_context_for_source()`: Its most important method. It creates a new, isolated `BrowserContext`. This is like opening a new private browsing window with its own cookies and session data. It allows the manager to apply source-specific configurations, such as custom user agents and, crucially, enabling or disabling `playwright-stealth`.
    -   `_intercept_route()`: A network interceptor that blocks requests for non-essential resources like images, fonts, and media files, significantly speeding up the scraping process.

### `scrapers/[source_name].py` (e.g., `idnes.py`)

These are the individual implementations for each news website. Each file must provide:

1.  **`SCRAPER_CONFIG` (dict)**: A configuration dictionary specifying the scraper's name, base URL, and whether to use features like stealth mode or resource blocking.
2.  **`get_front_page_links(page)` (async function)**: Contains the logic to find all article links on the main page of the news site. This often involves using CSS selectors to target specific `<a>` tags.
3.  **`scrape_article(page, url)` (async function)**: Contains the logic to extract structured data from a single article page. It uses `BeautifulSoup` to parse the page's HTML and find the elements containing the title, author, publication date, and full text content. It must return a dictionary with a standardized set of keys.

### UI Tabs (`scraper_tab.py`, `db_tab.py`, `log_tab.py`)

These modules define the `QWidget` for each of the three tabs in the main interface.

-   **`scraper_tab.py`**: The "Scraper" tab. It displays the list of available sources, allowing the user to select which ones to run. It contains the "START/STOP SCRAPING" button, which triggers the `toggle_scraping` method in the main widget.
-   **`db_tab.py`**: The "Database" tab. It provides a UI to query the SQLite database. Users can filter articles by date and source, and then export the results to the widget's output, allowing them to work with previously scraped data without having to run the scraper again.
-   **`log_tab.py`**: The "Logs" tab. A simple, read-only text area that is connected to the `sig_log` signal. It displays timestamped messages from the scraping process, providing transparency and a means for debugging.

## 3. Workflow Summary

1.  **User Interaction**: The user selects news sources and clicks "START SCRAPING" in the `ScraperTab`.
2.  **Thread Start**: `OWNewsScraper` starts the `_scraping_worker` in a new thread.
3.  **Orchestration**: The worker thread calls `orchestrator.run_scraper`.
4.  **Browser Launch**: The orchestrator initializes `BrowserManager`s, which launch Playwright.
5.  **Link Harvesting**: The orchestrator directs the scrapers to visit front pages and collect links.
6.  **Scraping**: The orchestrator directs the scrapers to visit the filtered, new article links and extract content using `BeautifulSoup`.
7.  **Data Persistence**: As each article is scraped, the orchestrator saves it to `db1.1.sqlite` via the `database` module.
8.  **Live Output**: The data is simultaneously sent back to `OWNewsScraper` via a signal.
9.  **Corpus Creation**: `OWNewsScraper` receives the data, transforms it into a `Corpus` object, and sends it to the output channel.
10. **Completion**: When the process finishes, the `sig_finished` signal is emitted, the progress bar completes, and the "STOP" button reverts to "START".
