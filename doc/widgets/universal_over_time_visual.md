Universal Over Time Visual
===========================

Visualize trends over time across topics, sentiment, entities, and sources.

Signals
-------

**Inputs**:

- **Corpus**: An Orange Corpus containing recognized publication date metadata.
- **Table**: An Orange Table containing a recognized date column (such as `Theme Timeline` from Dynamic Themes).

**Outputs**:

- **Selected Corpus**: *(Default)* Filtered Corpus containing articles from the selected date/week buckets (or the full Corpus when nothing is selected).
- **Timeline Table**: Aggregated time-series table across buckets and tracked series.

Description
-----------

The **Universal Over Time Visual** tracks longitudinal discourse patterns and temporal dynamics across news archives.

### Selection & Persistence

- **Date Multi-Select**: Click date buckets (or use `ALL` / `NONE`) to filter the output Corpus and Timeline Table.
- **Relative Offset Persistence**: Selected buckets are saved as relative offsets from the latest date in the dataset, automatically shifting forward as new data arrives.

### Chart Capabilities

- **Tracked Targets**: Select Topics, Sentiment Polarity, Emotional Tones, Top Entities, or News Sources.
- **Visualization Styles**:
  - Line Charts: Multi-series trajectory plots.
  - Stacked Area Charts: Cumulative volume distributions over time.
  - 100% Normalized Area: Proportional shifts in coverage over time.
- **Time Buckets**: Aggregate trends by Day, Week, Month, or Year.
- **Smoothing & Normalization**: Filter out sparse periods and apply temporal smoothing.
