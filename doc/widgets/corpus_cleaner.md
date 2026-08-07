Czech Corpus Cleaner
====================

A widget that cleans Czech text using Stanza lemmatization and POS filtering.

Signals
-------

**Inputs**:
- **Corpus**
  An Orange Corpus object containing the text data to be processed.

**Outputs**:
- **Corpus**
  The processed Corpus with lemmatized and filtered text.

Description
-----------

The **Czech Corpus Cleaner** utilizes the [Stanza](https://stanfordnlp.github.io/stanza/) NLP library to process Czech text. It performs tokenization, lemmatization, and Part-of-Speech (POS) filtering.

**Text Processing**
- **Enable Lemmatization**: If checked, words are converted to their dictionary base form (e.g., "psali" -> "psát").
- **Case Transformation**:
    - *lowercase*: Converts all text to lowercase.
    - *UPPERCASE*: Converts all text to uppercase.
- **Redownload Models**: If you encounter missing models or permission errors, you can redownload the Stanza models using this button.

**Filter Words (POS)**
Select which parts of speech to keep. Unchecked categories will be removed from the text.
- **Nouns (NOUN)**: Keep nouns.
- **Verbs (VERB)**: Keep verbs.
- **Adjectives (ADJ)**: Keep adjectives.
- **Adverbs (ADV)**: Keep adverbs.
- **Proper Nouns (PROPN)**: Keep proper nouns.

**Constraints & Control**
- **Min Word Length**: If enabled, removes words shorter than the specified character count.
- **Max Word Length**: If enabled, removes words longer than the specified character count.
- **Apply Changes**: After making any configuration adjustments, click the **Apply Changes** button to run the cleaner and output the new corpus. When no new changes are pending, the button reads **Applied**.