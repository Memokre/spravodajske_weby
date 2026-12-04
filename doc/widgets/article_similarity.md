Article Similarity
==================

Group near-duplicate and syndicated articles using 128-bit SimHash and inspect canonical folders.

Signals
-------

**Inputs**:

- **Corpus**: An Orange Corpus (or Table) containing text columns to compare.

**Outputs**:

- **Selected Corpus**: *(Default)* Articles belonging to the selected folder(s) or rows (defaults to all clustered articles when nothing is selected).
- **Deduplicated Corpus**: One canonical (oldest) article per cluster plus all unclustered singletons, enriched with `Cluster_ID` and `Duplicate_Count`.
- **Clusters Table**: Summary table with one row per cluster (`Cluster_ID`, `Articles_Count`, `Max_Bit_Distance`, `Oldest_Date`, `Canonical_Source`, `Canonical_Title`, `Sources`).

Description
-----------

The **Article Similarity** widget provides fast, CPU-only near-duplicate detection using **128-bit SimHash** with 13-band Locality-Sensitive Hashing (LSH) for `0–12` bit distance and exact Union-Find clustering up to `38` bits (`70.3%` match).

### Controls

- **Compare Fields**: Multi-select dropdown to choose any combination of text columns (e.g., `title` + `full_content`, `lemmatized`, etc.) to hash on the fly.
- **Max Bit Distance**: Slider from `0` (`100%` match) to `38` (`70.3%` match).
- **Min articles in folder**: Minimum cluster size required to appear in the folder view.
- **Lead words**: Maximum number of words taken from the combined selected fields.
- **Cross-source duplicates only**: Keeps only the oldest article per news source within each cluster.
- **Unique authors only / Unique co-authors only**: Filters out repeated authors (and shared co-authors separated by `,`, `;`, `/`, `&`, `+`, or spaces) within each cluster.

### Folder View & Reader

- **Canonical Header**: Each folder is headed by its oldest article (`Folder / Article`, `Articles`, `Source`, `Author`, `Date`, `Bits`).
- **Smart Header Sorting**: Clicking `Bits` sorts articles inside each folder without reordering folders; clicking `Articles` sorts folders by size; clicking `Date`, `Source`, `Author`, or `Folder / Article` sorts folders first and, on a second click, reverses direction and sorts inner articles too.
- **Article Reader**: Click any folder or article to open its full text and metadata in the side drawer.
