Article Insights
================

Browse, read, and inspect individual news articles along with their extracted NLP annotations.

Signals
-------

**Inputs**:

- **Corpus**: An Orange Corpus object containing articles, text, and optional NLP attributes (entities, sentiment, topics).

**Outputs**:

- **Corpus**: The input Corpus forwarded for further downstream processing or selected subset.
- **Flattened Table**: An Orange Table containing article attributes unrolled for standard table inspection.

Description
-----------

The **Article Insights** widget provides a reader interface for qualitative analysis of news collections. It allows researchers to inspect individual texts, verify automated annotations, and review full article content alongside structured metadata.

### Reading Interface

- **Article Browser**: Left-hand navigation list showing article titles (`ExtendedSelection` multi-select narrows `Corpus` and `Flattened Table` to the selected subset).
- **Full Article View**: Clean typographical reading view displaying headline, publication timestamp, author, lead paragraph, and body text.
- **Annotation Inspection**: Displays extracted entities, sentiment scores, and topic distributions associated with the currently viewed article.
- **Random Sample Navigation**: Quickly jump to random articles to spot-check annotation quality across large collections.
- **Source Link Navigation**: Direct external browser links to view original online publications.
