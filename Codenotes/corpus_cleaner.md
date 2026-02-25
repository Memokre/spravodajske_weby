# Module Analysis: Czech Corpus Cleaner

This document provides a detailed breakdown of the **Czech Corpus Cleaner** widget (`OWCorpusCleaner`).

## 1. Purpose

The Czech Corpus Cleaner is a text preprocessing widget for the Orange Data Mining framework. It is specifically designed to work with Czech language text. It takes an Orange `Corpus` as input, applies a series of cleaning and normalization steps, and outputs a new, processed `Corpus`. The core functionality revolves around the `stanza` NLP library.

## 2. File Breakdown

### `ow_corpus_cleaner.py`

This script defines the main Orange widget and manages the processing flow.

-   **Class**: `OWCorpusCleaner(OWWidget)`
-   **Responsibilities**:
    -   **Data Input**: It defines `Inputs.data`, which is set up to receive a `Corpus` object from another Orange widget. The `set_data` method is the handler that is triggered when data arrives on this input channel.
    -   **Threading**: The text cleaning process, especially lemmatization and POS-tagging, is computationally expensive. To ensure the Orange GUI remains responsive, the entire cleaning operation is delegated to a background thread using a `CleanerWorker` (a `QThread` subclass).
    -   **Worker Management**: When `start_cleaning` is called, it creates a new `CleanerWorker` instance, passing it the input corpus and the current settings from the UI. It connects the worker's signals (`progress`, `finished`, `error`) to methods in the main widget.
    -   **Data Output**: When the `CleanerWorker` emits the `finished` signal, the `on_cleaning_finished` method is called. This method takes the processed corpus returned by the worker and sends it to the widget's `Outputs.sample` channel.
    -   **Settings**: It uses `Setting` objects to store the UI configuration (e.g., `do_lemmatize`, `keep_nouns`), ensuring they are saved between sessions.

### `main_tab.py`

This module is the heart of the cleaner widget, containing both the user interface and the core text processing logic.

-   **Class**: `MainTab(QWidget)`
-   **Responsibilities**:
    -   **UI Construction**: The `_setup_ui` method builds the entire user interface for the widget. It uses `Orange.widgets.gui` helpers to create checkboxes, radio buttons, and spin boxes for all the cleaning options:
        -   **Text Processing**: Toggles for lemmatization and case transformation.
        -   **Filter Words (POS)**: Checkboxes to select which parts of speech (nouns, verbs, adjectives, etc.) to keep in the final text.
        -   **Constraints**: Spin boxes to set minimum and maximum word length filters.
        -   **Control**: An "Apply Changes" button that triggers the cleaning process.
    -   **Core Cleaning Logic**: The `perform_cleaning_logic` method contains the actual text processing pipeline. This method is executed by the `CleanerWorker` in the background thread.
        -   **Stanza Initialization**: It checks if the `stanza` model for Czech (`cs`) is downloaded and, if not, downloads it. It then initializes the `stanza.Pipeline` with the required processors (`tokenize,lemma,pos`).
        -   **Text Iteration**: It iterates through each document in the input `Corpus`.
        -   **Processing**: For each text, it performs the following steps:
            1.  Normalizes the text string (e.g., fixing unicode escape characters).
            2.  Passes the text to the `stanza` pipeline.
            3.  Iterates through each word in the processed document.
            4.  For each word, it applies the filters selected in the UI (checking the word's POS tag, its length, and applying case transformation).
            5.  It builds a new list of cleaned words (lemmas or original text).
        -   **Output Generation**: It joins the cleaned words back into a single string and updates the `full_content` of the document. Finally, it constructs a new list of data rows and uses the shared `funcs.transform_to_corpus` to create the final output `Corpus`.

## 3. Workflow Summary

1.  **Data Input**: The `OWCorpusCleaner` widget receives a `Corpus` on its input channel. The `set_data` method is called.
2.  **Worker Creation**: The `start_cleaning` method is invoked. It instantiates a `CleanerWorker` thread, passing it the corpus and a dictionary of the current UI settings.
3.  **Background Processing**: The `CleanerWorker` starts, calling the `perform_cleaning_logic` method from the `MainTab`.
4.  **Stanza Pipeline**: `perform_cleaning_logic` initializes the `stanza` NLP pipeline.
5.  **Text Cleaning**: The method iterates through every document in the corpus. For each document, it applies the full text-cleaning pipeline (normalization, tokenization, lemmatization, POS-filtering, length filtering). Progress is reported back to the main thread via the `progress` signal.
6.  **Corpus Reconstruction**: After processing all documents, a new list of cleaned data is created and converted back into an Orange `Corpus` object.
7.  **Signal Emission**: The `CleanerWorker` emits the `finished` signal, passing the new, cleaned `Corpus` as the payload.
8.  **Data Output**: The `on_cleaning_finished` method in `OWCorpusCleaner` receives the new corpus and sends it to the widget's output channel, making it available to other widgets in the Orange workflow.
