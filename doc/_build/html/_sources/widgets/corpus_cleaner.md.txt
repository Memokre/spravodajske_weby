Czech Corpus Cleaner
====================

![Czech Corpus Cleaner Icon](icons/corpus_cleaner.svg)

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

**Filter Words (POS)**
Select which parts of speech to keep. Unchecked categories will be removed from the text.
- **Nouns**: Keep words tagged as NOUN.
- **Verbs**: Keep words tagged as VERB.
- **Adjectives**: Keep words tagged as ADJ.
- **Proper Nouns**: Keep words tagged as PROPN.
- **Adverbs**: Keep words tagged as ADV.

**Constraints & Control**
- **Min Word Length**: If enabled, removes words shorter than the specified character count.
- **Max Word Length**: If enabled, removes words longer than the specified character count.
- **Check for updates**: If checked, the widget will query Stanza servers for newer model versions before processing. Keep unchecked for faster offline performance.