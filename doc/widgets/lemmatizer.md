Lemmatizer
==========

Runs the Stanza NLP pipeline to extract lemmas and POS tags and caches them for fast downstream operations.

Signals
-------

**Inputs**:

- **Corpus**: An Orange Corpus object containing Czech text (run **Lemmatizer** before **Corpus Cleaner**).

**Outputs**:

- **Corpus**: The enriched Corpus object containing extracted lemmas and morphological POS annotations.

Description
-----------

The **Lemmatizer** widget runs morphological analysis using the Stanford Stanza Czech pipeline. It annotates each word with its dictionary base form (lemma) and universal Part-of-Speech tag.

### Settings

- **LEMMATIZATION**: Enables or disables lemma extraction during processing.
- **POS TAGGING**: Enables or disables Part-of-Speech tag output (required downstream by **Corpus Cleaner** for POS filtering).
- **Multithreading**: Configures parallel processing across multiple CPU worker threads for high-throughput batch lemmatization.
- **Clear article cache**: Clears cached processed articles to force complete re-evaluation.
- **Wipe word cache**: Flushes the local word-level morphological dictionary cache.
- **Apply Changes**: Initiates lemmatization across all input documents and emits the updated corpus.
