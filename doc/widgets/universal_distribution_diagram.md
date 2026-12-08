Universal Distribution Diagram
===============================

Visualizes topic, sentiment, emotion, and entity distributions as a stylish stacked bar chart.

Signals
-------

**Inputs**:

- **Corpus**: An Orange Corpus containing topic, sentiment, or entity annotations.
- **Table**: An Orange Table containing categorical or annotation columns.

**Outputs**:

- **Selected Corpus**: *(Default)* Filtered Corpus containing articles matching the clicked/selected segments (or the full Corpus when nothing is selected).
- **Distribution Table**: Summary table of categories, counts, and percentage shares.

Description
-----------

The **Universal Distribution Diagram** displays proportional category distributions across multiple analytical dimensions.

### Selection & Persistence

- **Interactive Multi-Select**: Click bar segments to select or deselect categories, or use the subtle `ALL` / `NONE` controls. Hover tooltips display both percentage share and exact article count.
- **Saved Selection**: Active selections are saved per target dimension and automatically re-applied when matching categories appear.

### Target Dimensions

- **Topics**: Proportions of dominant topics or cumulative topic weights.
- **Sentiment**: Distribution of Positive, Neutral, and Negative sentiments.
- **Emotional Tone**: Distribution of the 6 core emotional categories.
- **Named Entities**: Distribution of top Persons, Organizations, or Locations.

### Aggregation & Views

- **Corpus View**: Global aggregated distribution across all input documents.
- **Breakdown View**: Comparative distributions segmented by News Source or Publication Date.
- **Collapsible Drawer**: Slide-out panel providing numerical counts, percentages, and category details.
