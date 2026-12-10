Topic Map Labeler
=================

Assigns topic labels and probability distributions to articles using trained topic models.

Signals
-------

**Inputs**:

- **Corpus**: An Orange Corpus containing cleaned/lemmatized Czech text (`filtered_content`, `lemmatized`, or body text).

**Outputs**:

- **Corpus**: *(Default)* The input Corpus enriched with `TOPICS` JSON and dominant topic columns.
- **Topic Labels Data**: Summary table of discovered topics and label mappings.
- **Model Config**: Active `TopicModelConfig` metadata passed downstream to **Topic Insights**.

Description
-----------

The **Topic Map Labeler** widget applies local Gensim (LDA) or Tomotopy (CTM/PAM) topic models to an incoming corpus, maps raw model topic IDs to human-readable labels, and caches results for fast repeated runs.

### Settings

- **Model**: Select from installed topic models (or click **Download Model** if not yet downloaded locally).
- **Confidence Threshold (%)**: Minimum topic probability required to assign a topic to an article.
- **Topic Granularity**: Switch between `SPECIFIC` (fine-grained subtopics) and `GENERAL` (broader topic groups).
- **Include secondary topics**: Retains non-dominant topics above the confidence threshold alongside the primary topic.
- **Ignore 'Datový šum' mapping**: Excludes noise/stop-topic mappings from assigned article labels.
- **MULTITHREAD / THREADS**: Enables parallel inference across multiple worker threads (`1–16`).
- **APPLY MODEL**: Runs topic inference and emits the enriched Corpus, Topic Labels Data, and Model Config.

### Example

Connect **Corpus Cleaner** → **Topic Map Labeler**, choose a model and `Confidence Threshold (%)`, click **APPLY MODEL**, and pass the `Corpus` + `Model Config` outputs to **Topic Insights** or **Topic Filter**.
