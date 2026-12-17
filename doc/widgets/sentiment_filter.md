Sentiment Filter
================

Filter corpus dynamically by article sentiment polarity and emotional tone values.

Signals
-------

**Inputs**:
- **Corpus**

**Outputs**:
- **Matches Filter (Corpus)**: Articles matching the active sentiment criteria.
- **Selected Rules (Table)**: Terminal inspection table listing active sentiment and emotion rules, thresholds, and corpus medians (for **Data Table** / reporting).
- **Unmatched Filter (Corpus)**: Articles not matching the active sentiment criteria.

Description
-----------

The **Sentiment Filter** widget enables flexible filtering of text corpora using fine-grained sentiment analysis metadata produced by the **Sentiment Labeler** widget.

It supports filtering on two complementary dimensions:
1. **Polarity**: Positive, Neutral, Negative.
2. **Emotional Tone**: Joy, Sadness, Anger, Fear, Disgust, Neutral.

### Rules & Modes

For each polarity and emotion category, you can choose:
- **In Top [N]**: Filters articles where this category ranks within the top N predictions (e.g. In Top 1 is dominant).
- **Prob >= [slider]**: Filters articles where the probability for this category meets or exceeds the threshold. Sliders are preset to the corpus median probability, with automatic reset to the median when untoggled.

### Combination Logic
- **Column Matching Mode**: Above each column (Polarity and Emotional Tone), toggle whether articles must match `ANY (OR)` or `ALL (AND)` active rules within that column.
- **Central Logic Operator (AND / OR)**: Located directly between the Polarity and Emotion columns, this toggle sets whether articles must satisfy both groups (`AND`) or either group (`OR`).
- **Exclude unclassified articles**: Optionally filter out articles that have no sentiment or emotion metadata.
