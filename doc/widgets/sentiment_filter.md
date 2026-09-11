Sentiment Filter
================

Filter corpus dynamically by article sentiment polarity and emotional tone values.

Signals
-------

**Inputs**:
- **Corpus**

**Outputs**:
- **Matches Filter (Corpus)**
- **Opposite Filter (Corpus)**

Description
-----------

The **Sentiment Filter** widget enables flexible filtering of text corpora using fine-grained sentiment analysis metadata produced by the **Sentiment Labeler** widget.

It supports filtering on two complementary dimensions:
1. **Polarity**: Positive, Neutral, Negative.
2. **Emotional Tone**: Joy, Sadness, Anger, Fear, Disgust, Neutral.

### Rules & Modes

For each polarity and emotion category, you can choose:
- **Dominant**: Filters articles where this category is the primary prediction, with an optional minimum confidence threshold (`Score >=`).
- **Prob >=**: Filters articles where the model probability for this category meets or exceeds a custom threshold (`0.00 - 1.00`).

### Combination Logic
- **Match BOTH (AND)**: Articles must satisfy active Polarity conditions AND active Emotion conditions.
- **Match EITHER (OR)**: Articles matching either active Polarity OR active Emotion conditions pass the filter.
- **Match ANY / ALL within group**: Choose whether matching any active rule within a section suffices (OR) or if all active rules must be satisfied (AND).
- **Exclude unclassified articles**: Optionally filter out articles that have no sentiment or emotion metadata.
