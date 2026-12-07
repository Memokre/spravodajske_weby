Dynamic Themes
==============

Detect emerging and ongoing themes in target articles via TF-IDF clustering and contrastive novelty scoring.

Signals
-------

**Inputs**:

- **Target Corpus**: *(Default)* Recent articles to cluster, classify, and score for novelty.
- **Baseline Corpus**: Optional historical reference articles used for novelty scoring and contrastive labeling.

**Outputs**:

- **Classified Target**: *(Default)* Target Corpus augmented with `theme_id`, `theme_label`, `theme_status`, `mention_type`, `mention_weight`, `centroid_similarity`, and `novelty_score`.
- **Themes Summary**: Aggregated table of valid themes with `top_ners`, `top_terms`, `current_awareness`, `peak_awareness`, `velocity`, `article_count`, `partial_count`, `unique_sources`, and `novelty_score`.
- **Theme Timeline**: Daily long-format awareness table (`date`, `theme_id`, `theme_label`, `awareness_score`, `main_mentions`, `partial_mentions`, `unique_sources`, `state_at_t`) ready for Orange `Line Plot`.
- **Selected Corpus**: Articles belonging to the selected theme(s) or rows in the widget.

Description
-----------

The **Dynamic Themes** widget isolates coherent themes in a recent target batch and scores each theme's novelty against a historical baseline without clustering the full archive.

### Pipeline

- **Leakage Guard**: Excludes target keys (using normalized `url` or another selected key column) from `Baseline Corpus` before vectorization.
- **TF-IDF Representation**: Fits 1–2 word n-gram TF-IDF on `clean_baseline + target_corpus` using the selected `Compare Fields`.
- **Target Clustering & Support Gate**: Clusters target articles (`AgglomerativeClustering` up to 5,000 rows; Online Centroids above) and filters clusters below `Min articles` or `Min unique sources` into `outlier`.
- **Novelty & Contrastive Labeling**: Scores each surviving theme against the baseline (`emerging` vs `ongoing`, or `unverified` if no baseline is connected) and extracts `theme_label` via Log-Odds Ratio with Informative Dirichlet Prior.
