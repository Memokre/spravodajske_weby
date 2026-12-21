Data Transformer
================

Transform any Orange `Table`, `Data`, or `Corpus` into a valid **Corpus** and **Table** while keeping original column names intact.

Signals
-------

**Inputs**:

- **Data**: Any Orange `Table`, `Data`, or `Corpus` dataset.

**Outputs**:

- **Corpus**: Default output as an Orange `Corpus` with assigned `Text` columns registered in `text_features`.
- **Table**: Clean Orange `Table` using the same transformed schema.

Description
-----------

The **Data Transformer** lets you adjust column types, roles, and basic cleanup rules before feeding external datasets into downstream Czech Journals or Orange Text widgets—without renaming columns to the Czech Journals schema and without needing Orange's **Select Columns** widget.

### Target & Options

- **Target**: Dropdown to assign one column directly as the dataset target (`class_vars`). Automatically stays synchronized with the `Role` column in the schema table below. If a `Text` or `String` column is assigned as `Target`, it is coerced to `Categorical` so Orange accepts the domain.
- **Deduplicate by**: Optional column used to remove duplicate rows (keeps the first non-empty occurrence).
- **Clean placeholders**: Trims whitespace and converts placeholder strings (`nan`, `None`, `null`, `?`, `N/A`, `NaT`) to missing/empty values.
- **Drop rows with empty Text columns**: Removes rows where all active `Text` columns are empty.
- **Reset Schema to Auto**: Re-detects types and roles from the connected input data.

### Column Schema

Displays every column from the input dataset (duplicate column names are disambiguated as `name (2)`, `name (3)`, etc.):

- **Type**: `Text`, `String`, `Categorical`, `Numeric`, or `Date/Time`.
- **Role**: `Meta`, `Feature`, `Target`, or `Skip`. `Text` columns are stored in `Meta` and added to `corpus.text_features`. `Text`/`String` columns marked `Feature` are automatically moved to `Meta`.

### Control

- **APPLY TRANSFORM**: Rebuilds the output `Corpus` and `Table`, logs any warnings or coercions to **Activity Log**, and updates **Outputs Preview**.
