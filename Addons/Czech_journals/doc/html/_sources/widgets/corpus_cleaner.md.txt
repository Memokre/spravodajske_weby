Corpus Cleaner
==============

A visual interface for cleaning text, applying POS filters, and lemmatization.

Signals
-------

**Inputs**:

- **Corpus**: An Orange Corpus object containing the text data to be processed.

**Outputs**:

- **Corpus**: The processed Corpus with lemmatized and filtered text.

Description
-----------

The **Corpus Cleaner** utilizes the Stanza NLP library to process Czech text. It performs tokenization, lemmatization, and Part-of-Speech (POS) filtering.

### Text Processing

- **Enable Lemmatization**: If checked, words are converted to their dictionary base form (e.g., "psali" -> "psát").
- **Case Transformation**:
  - *lowercase*: Converts all text to lowercase.
  - *UPPERCASE*: Converts all text to uppercase.
- **Redownload Models**: Redownloads the Stanza models if models are missing or corrupted.

### Filter Words (POS)

Select which parts of speech to keep. Unchecked categories will be removed from the text:
- **Nouns (NOUN)**: Keep nouns.
- **Verbs (VERB)**: Keep verbs.
- **Adjectives (ADJ)**: Keep adjectives.
- **Adverbs (ADV)**: Keep adverbs.
- **Proper Nouns (PROPN)**: Keep proper nouns.

### Constraints & Control

- **Min Word Length**: If enabled, removes words shorter than the specified character count.
- **Max Word Length**: If enabled, removes words longer than the specified character count.
- **Apply Changes**: Runs the cleaner worker on background threads and outputs the filtered corpus. When no changes are pending, the button indicates Applied.