Sentiment Labeler
=================

Analyzes article sentiment polarity and 6 emotional tones using fine-tuned transformer models.

Signals
-------

**Inputs**:

- **Corpus**: An Orange Corpus containing Czech text articles.

**Outputs**:

- **Corpus**: The enriched Corpus object with sentiment polarity, emotion tags, and probability distributions.
- **Sentiment Data**: A standard Orange Table containing raw probability vectors and dominant category labels.

Description
-----------

The **Sentiment Labeler** computes document-level sentiment and emotional valence on Czech news corpora.

### Supported Models

- **Polarity**: 3-class classification (Positive, Neutral, Negative) powered by fine-tuned RobeCzech.
- **Emotional Tone**: 6-class emotional categorization (Joy, Sadness, Anger, Fear, Disgust, Neutral).

### Features

- **Probability Scores**: Outputs exact continuous confidence scores for each class.
- **Dominant Label**: Identifies the primary polarity and emotion for each article.
- **Hardware Acceleration & Multithreading**: Utilizes GPU acceleration when available, with configurable batching and worker threads.
- **Persistent Cache**: Caches inference results on disk to minimize redundant computations.
