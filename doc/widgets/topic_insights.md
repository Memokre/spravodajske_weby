Topic Insights
==============

Interactive visualization of Topic Anatomy based on trained models.

Signals
-------

**Inputs**:

- **Corpus**: An Orange Corpus containing `TOPICS` metadata from a Topic Map Labeler.
- **Model Config**: Topic model configuration signal (`TopicModelConfig`) from Topic Map Labeler.

**Outputs**:

- **Topic Keywords**: *(Default)* Long-form table of active topics, top words, ranks, and weights.
- **Term-Topic Matrix**: Words-by-Topics matrix table with keyword weights.
- **Topic Summary**: Summary table of active topics with word counts, total weights, and top keywords.

Description
-----------

The **Topic Insights** widget inspects topic-word anatomy at both the **Corpus Level** and the **Article Level**.

### Modes & Multi-Article Stacking

- **CORPUS Level**: Aggregates topic-word weights across the entire connected corpus.
- **ARTICLE Level**: Select a single article to inspect its text and topic breakdown in the side drawer, or `Ctrl`/`Shift`-select multiple articles to stack their topic weights and emit the combined tables on all three outputs.
- **Options**: Adjust `Words from model`, toggle `Use weighted counts (probabilities)`, or filter to `Show only unique words`.
