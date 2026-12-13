Entity Sentiment Labeler
========================

Extracts target-dependent sentiment polarity for named entities using syntax-guided clausal ABSA or local context windows.

Signals
-------

**Inputs**:

- **Corpus**: An Orange Corpus containing text articles and NER annotations.
- **Named Entities (Table) (Optional)**: An optional table defining specific target entities to analyze.

**Outputs**:

- **Entity Sentiment Data**: Aggregated table of entity-level sentiment scores, mention frequencies, and polarity ratios.
- **Mentions Data**: Granular table containing every individual entity mention, surrounding context text, and local sentiment score.
- **Corpus**: The input Corpus enriched with entity-level sentiment metadata.

Description
-----------

The **Entity Sentiment Labeler** performs Aspect-Based Sentiment Analysis (ABSA) specifically tailored to named entities within Czech sentences.

### Analysis Modes

- **Syntax-guided Clausal ABSA**: Uses UDPipe syntactic dependency parsing to isolate the specific grammatical clause governing the target entity, evaluating sentiment strictly within that scope.
- **Local Context Window**: Analyzes a symmetric window of words centered around each entity mention.

### Features

- **Entity Frequency Threshold**: Filter analysis to entities meeting a minimum occurrence count.
- **Entity Target Selection**: Focus analysis on auto-detected entities or external lists.
- **Dual Granularity Output**: Provides both macro aggregated metrics per entity and micro mention-level diagnostics.
