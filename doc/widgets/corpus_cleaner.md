Corpus Cleaner
==============

Filters and normalizes lemmatized/POS-tagged Czech text by word length, POS tags, and known bigrams.

Signals
-------

**Inputs**:

- **Corpus**: An Orange Corpus object preprocessed by **Lemmatizer** (containing `tagged_content` with lemmas and POS tags).

**Outputs**:

- **Corpus**: The filtered Corpus with `filtered_content` (and optional retention of original body / `tagged_content`).

Description
-----------

The **Corpus Cleaner** filters tokens produced by the **Lemmatizer** widget. **Lemmatizer** is a prerequisite: connect **Lemmatizer** (with `POS TAGGING` enabled) before **Corpus Cleaner** so POS tags are available in `tagged_content`.

### Word Length

- **Min Word Length**: If enabled, removes words shorter than the specified character count.
- **Max Word Length**: If enabled, removes words longer than the specified character count.

### Filter Words (POS)

- **Apply Known Bigrams**: Joins recognized Czech multi-word expressions/bigrams during filtering.
- **Allowed POS Tags**: Multi-select dropdown of Part-of-Speech tags discovered from `tagged_content` (`NOUN`, `VERB`, `ADJ`, `ADV`, `PROPN`, etc.). Unchecked categories are removed from `filtered_content`.

### Corpus Retention & Control

- **Keep Original Body**: Retains the original uncleaned body text column in the output Corpus.
- **Keep Tagged Content**: Retains the `tagged_content` JSON column in the output Corpus.
- **APPLY FILTER**: Runs the cleaner worker in the background and emits the filtered Corpus.
