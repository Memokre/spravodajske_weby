Corpus Attribute Extractor
==========================

Universal attribute extractor, unroller, and grouper for corpus metadata, NER, and Topics.

Signals
-------

**Inputs**:

- **Corpus**: An Orange Corpus object containing text, metadata, NER, and topic annotations.

**Outputs**:

- **Data**: A structured Orange Table formatted according to the selected granularity mode.

Description
-----------

The **Corpus Attribute Extractor** transforms multi-dimensional corpus annotations into structured tables suitable for downstream Orange widgets (Data Table, Scatter Plot, Distributions, Box Plot).

### Granularity Modes

- **Document Level**: Retains one row per article with attributes consolidated as structured columns.
- **Exploded / Item Level**: Unrolls entity mentions or topic assignments so each row represents an individual occurrence linked to its source article.
- **Catalog / Unique Aggregation**: Aggregates unique entities or topics across the entire corpus, providing total frequency counts and document coverage statistics.

### Attribute Selection

- **Named Entities**: Extract discovered Persons, Organizations, Locations, or Miscellaneous entities.
- **Topic Models**: Extract dominant topics, topic names, and per-document topic probability vectors.
- **Standard Metadata**: Extract article URLs, publication dates, titles, authors, sentiment polarities, and emotion labels.

### Controls

- **Search & Column Selector**: Filter available columns with live search and select specific attributes.
- **Live Preview Table**: Inspect extracted data immediately with feature badges indicating variable types.
- **Extract Attributes**: Click **Extract Attributes** to build and emit the configured output table.
