Entity Filter
=============

Filter corpus dynamically by discovered Named Entities (PER, ORG, LOC, MISC).

Signals
-------

**Inputs**:

- **Corpus**: An Orange Corpus containing named entity metadata.

**Outputs**:

- **Matches Filter (Corpus)**: Articles containing the selected entity criteria.
- **Selected Rules (Table)**: Data table listing the selected entities, their entity types, and frequencies (can be directly fed into Entity Sentiment Labeler).
- **Unmatched Filter (Corpus)**: Articles that do not meet the selected entity criteria.

Description
-----------

The **Entity Filter** widget allows researchers to segment corpora according to the presence or absence of specific actors, institutions, or geographic locations.

### Controls

- **Entity Type Filters**: Filter by entity classes (PER, ORG, LOC, MISC).
- **Minimum Frequency**: Hide infrequent entities below a configurable threshold.
- **Entity Selection**: Select specific entity targets via multi-select list or quick search.
- **Filter Entity Lists**: Option to filter documents while restricting entity metadata to matching targets only.
- **Dual Outputs**: Emits both matching and non-matching subsets simultaneously.
