Universal Co-occurrence Matrix
===============================

Cross-tabulate interactions across topics, entities, sentiment, sources, and dates.

Signals
-------

**Inputs**:

- **Corpus**: An Orange Corpus containing multi-attribute annotations.

**Outputs**:

- (None)

Description
-----------

The **Universal Co-occurrence Matrix** generates interactive 2D heatmaps and cross-tabulation tables between any two categorical dimensions in the corpus.

### Configurable Axes

- **Row & Column Dimensions**: Freely assign Topics, Sentiment Polarities, Emotional Tones, Entity Classes (PER, ORG, LOC), News Sources, or Publication Dates.
- **Metrics**: Switch between raw co-occurrence counts, row percentages, column percentages, and normalized associations.
- **Matrix Dimensions**: Configure top-N categories, minimum threshold cutoffs, and sorting orders.
- **Cell Details**: Click any matrix cell to inspect co-occurring document titles and metrics.
