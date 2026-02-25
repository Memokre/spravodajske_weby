# Overview: Orange Czech Journals Addon

This document provides a high-level overview of the "Orange Czech Journals" addon, covering its purpose, technology stack, code structure, and integration with the Orange Data Mining framework.

## 1. Project Goal

The primary goal of this addon is to provide tools within the Orange Data Mining environment for acquiring and processing Czech language text data. It achieves this through two main components: a web scraper to download news articles and a text cleaner to preprocess them for analysis.

## 2. Core Technologies & Libraries

The addon is built using a combination of data mining, web scraping, and natural language processing libraries:

-   **`Orange3`**: The core framework for creating the widgets, handling data flow (Inputs/Outputs), and managing settings.
-   **`PyQt5` / `AnyQt`**: Used by Orange for building the graphical user interfaces of the widgets.
-   **`playwright`**: A modern web automation library used by the scraper to control a headless browser. This allows it to interact with dynamic websites, handle cookies, and execute JavaScript, making it robust against many anti-scraping measures.
-   **`playwright-stealth`**: An extension for Playwright that helps the scraper avoid being detected as a bot.
-   **`asyncio`**: Python's native library for writing concurrent code using an async/await syntax. It is used in the scraper's `orchestrator` to manage multiple scraping tasks efficiently.
-   **`BeautifulSoup4`**: A library for parsing HTML and XML documents. It is used within individual scrapers to extract specific data (like title, author, and content) from the raw HTML of an article page.
-   **`stanza`**: A powerful NLP library from Stanford. It is used in the `Corpus Cleaner` widget for Czech language lemmatization (reducing words to their base form) and Part-of-Speech (POS) tagging.
-   **`sqlite3`**: The built-in Python library for interacting with SQLite databases. It provides a lightweight, file-based database to persistently store scraped articles, preventing data loss and avoiding re-scraping the same articles.

## 3. High-Level Code Structure

The project is structured as an Orange3 Addon. The key directories are:

-   **`Addons/Czech_journals/`**: The root directory for the addon's Python code.
    -   **`widgets/`**: Contains the code for the two main Orange widgets.
        -   `ow_news_scraper.py` & `ow_corpus_cleaner.py`: The main widget definition files.
        -   **`news_scraper/`**: A sub-package containing the modules that power the scraper widget (UI tabs, orchestration, and individual scraper logic).
        -   **`corpus_cleaner/`**: A sub-package for the cleaner widget's modules.
        -   **`icons/`**: Contains the `.svg` files used for the widget icons in the Orange canvas.
    -   `database.py`: A shared module that manages all SQLite database operations.
    -   `funcs.py`: A shared module with helper functions, primarily for converting data into Orange's `Corpus` format.
-   **`setup.py`**: The entry point for installing the addon into Orange, defining its name, packages, and dependencies.

## 4. Orange Framework Integration

The components are integrated into the Orange ecosystem as custom widgets:

-   **Widget Definition**: `OWNewsScraper` and `OWCorpusCleaner` are subclasses of `Orange.widgets.widget.OWWidget`. This is the standard way to create new components.
-   **Inputs & Outputs**: The widgets use the `Inputs` and `Outputs` inner classes to define data channels. For example, `OWCorpusCleaner` receives data on its `Inputs.data` channel and sends the processed data out through its `Outputs.sample` channel.
-   **GUI**: The user interface is built using helper functions from the `Orange.widgets.gui` module, which provides a simplified way to create layouts, buttons, checkboxes, and other UI elements with automatic state management.
-   **Settings Persistence**: The `Orange.widgets.settings.Setting` class is used to automatically save and load widget settings (like checkbox states or spin box values) so that they persist between Orange sessions.
-   **Asynchronous Tasks**: For long-running operations like scraping and text cleaning, the addon uses `threading.Thread` and `QThread` to run the tasks in the background. This is crucial for preventing the main Orange application from freezing and for providing progress updates to the user via the progress bar. Signals (`pyqtSignal`) are used to safely communicate from the background thread back to the main GUI thread.
