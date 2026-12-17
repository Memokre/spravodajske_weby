Topic Filter
============

Filter a corpus dynamically by discovered topic labels and per-topic ratio thresholds.

Signals
-------

**Inputs**:

- **Corpus**: An Orange Corpus annotated with `TOPICS` metadata (from **Topic Map Labeler**).

**Outputs**:

- **Matches Filter (Corpus)**: *(Default)* Articles matching the active topic filtering criteria.
- **Selected Rules (Table)**: Terminal inspection table listing active topic filter rules, thresholds, and average ratios (for **Data Table** / reporting).
- **Unmatched Filter (Corpus)**: Articles not matching the active topic filtering criteria.

Description
-----------

The **Topic Filter** widget subsets a corpus using topic probability/weight distributions produced by **Topic Map Labeler**. When new topics appear in the incoming corpus, filter rules initialize automatically and can be adjusted per topic.

### Settings

- **Filtering Mode**: Choose between `Match ANY active topic (OR)` and `Match ALL active topics (AND)`.
- **Exclude topicless articles**: Drops articles without any assigned topic from the matched output.
- **Topics (average ratio)**: Toggle individual topics on/off and set minimum ratio thresholds; sort by `Name (A to Z)`, `Name (Z to A)`, or `Average (Highest to Lowest)`.
- **Show active rules**: Restricts the list to topics currently enabled in the filter.
- **Clear Rules / Apply Filter**: Reset all rules or apply pending rule changes to update the downstream outputs.

### Example

Connect **Topic Map Labeler** → **Topic Filter**, enable one or more target topics with a minimum ratio threshold, and click **Apply Filter** to route matching articles into **Dynamic Themes** or **Universal Distribution Diagram**.
