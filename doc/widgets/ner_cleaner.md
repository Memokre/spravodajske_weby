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

- **Entity Discovery Browser**: Filter entities by category (`PER`, `ORG`, `LOC`, `MISC`), search text, and minimum frequency. Click any entity to add it as a **Main Entity** (or as a subentity when **Pick from list** is toggled ON).
- **Main Entities & Sorting**: Sort rules by **Most ↓** (variant count, default), **A-Z**, or **Z-A**. Large rule sets (>250 rules) render lazily for smooth scrolling.
- **Included Subentities**: Manage variants for the selected rule, override its target category, type custom subentities, remove variants (`×`), or click **`↑`** next to a subentity to promote it to become the canonical base of the rule.
- **Batch Auto Rules**: Toggle **Auto Rules** in the header to open the inline batch cleanup panel (no popup dialog):
  - Uses the **Thresh** similarity threshold.
  - **Scope**: `Top 100 / cat`, `Top 50 / cat`, `Top 25 / cat`, or `All entities`, filtered by selected categories (`PER`, `ORG`, `LOC`, `MISC`).
  - **Existing**: `Merge (add new)` (default — processes saved/existing rules first, keeps all existing variants intact, and appends newly matched unclaimed variants), `Skip existing`, or `Replace existing`.
  - Runs in a single background thread with progress and **Stop**. Existing rules are processed first, followed by multi-word entities before single-word entities (and single-word `PER` names never auto-absorb multi-word `PER` names).
  - **Auto-run checkbox** (next to **Run**): when checked, saved workflows automatically run **Auto Rules** and apply them whenever the input corpus finishes extracting. Pressing **Run** enables it automatically.
- **Rule Persistence**: **Export JSON**, **Import JSON**, **Save DB**, and **Load DB** controls sit at the bottom of the right column. **APPLY** sits at the bottom of the left column.
- **Table Export**: Outputs the full mapping dictionary as a tabular dataset.
