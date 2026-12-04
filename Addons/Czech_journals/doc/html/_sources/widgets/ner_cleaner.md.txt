NER Cleaner
===========

Manually group and merge entity variations, resolve synonyms/aliases, and save normalization rules.

Signals
-------

**Inputs**:

- **Corpus**: An enriched Orange Corpus containing named entity annotations.

**Outputs**:

- **Corpus**: The normalized Corpus with canonical entity names applied across all text annotations.
- **Mapping**: A standard Orange Table containing the active entity mapping rules (Source Alias -> Canonical Target).

Description
-----------

The **NER Cleaner** provides a workflow for resolving named entity ambiguities, typos, abbreviations, and name variants (e.g., "Andrej Babiš", "Babiš", "A. Babiš" -> "Andrej Babiš").

### Features

- **Entity Discovery Browser**: Search and inspect entities by frequency, class, and occurrence counts.
- **Merge & Aliasing**: Assign multiple surface forms to a single canonical target entity.
- **Rule Persistence**: Automatically saves mapping rules to disk for reuse across workflows.
- **Table Export**: Outputs the full mapping dictionary as a tabular dataset.
