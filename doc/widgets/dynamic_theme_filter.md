Dynamic Theme Filter
====================

Filter articles by dynamic theme status (`emerging`, `ongoing`, `decaying`, `resurfacing`, `passed`, `unverified`, `outlier`), minimum novelty score, and specific theme labels.

Signals
-------

**Inputs**:

- **Data (Corpus / Table)**: An Orange Corpus or Table annotated by **Dynamic Themes** (`theme_label`, `theme_status` or `state_at_t`, `novelty_score`).

**Outputs**:

- **Matches Filter (Corpus)**: *(Default)* Filtered Corpus containing articles matching the active status, novelty, and theme selection.
- **Selected Rules (Table)**: Summary table of active theme rules (`Theme_Label`, `Theme_Status`, `Article_Count`, `Novelty_Score`).
- **Unmatched Filter (Corpus)**: Complement Corpus containing all articles excluded by the active filter.

Description
-----------

The **Dynamic Theme Filter** narrows down outputs from **Dynamic Themes** before visualization or downstream analysis.

### Controls

- **Theme Status Filter**: Toggle `Emerging`, `Ongoing`, `Decaying`, `Resurfacing`, `Passed`, `Unverified`, and `Outlier` articles.
- **Min Novelty Score**: Exclude themes below a novelty threshold.
- **Themes Checklist**: Search and multi-select specific themes (`ALL` / `NONE` act on visible themes).
