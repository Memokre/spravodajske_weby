Lemmatizer
==========

Runs the Stanza NLP pipeline to extract lemmas and POS tags and caches them for fast downstream operations.

Signals
-------

**Inputs**:

- **Corpus**: An Orange Corpus object containing Czech text (run **Lemmatizer** before **Corpus Cleaner**).

**Outputs**:

- **Corpus**: The enriched Corpus object containing extracted lemmas and morphological POS annotations in the `tagged_content` meta column.

Description
-----------

The **Lemmatizer** widget runs morphological analysis using the Stanford Stanza Czech pipeline. It annotates each word with its dictionary base form (lemma) and universal Part-of-Speech tag.

### Settings

- **Processing Mode**: Switch between **Fast Mode (Word Cache)** and **Detailed Mode (Sentence Context)** for full sentence-level Stanza analysis.
- **LEMMATIZATION**: Enables or disables lemma extraction during processing.
- **POS TAGGING**: Enables or disables Part-of-Speech tag output (required downstream by **Corpus Cleaner** for POS filtering).
- **Multiprocess**: Configures parallel processing across multiple CPU worker threads for high-throughput batch lemmatization.
- **START PROCESSING**: Initiates lemmatization across all input documents and emits the updated corpus.
