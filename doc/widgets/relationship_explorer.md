Relationship Explorer
=====================

Explore entity and topic relationships, proximity hops, and shortest paths without canvas overhead.

Signals
-------

**Inputs**:

- **Corpus**: An Orange Corpus containing NER and topic model annotations.

**Outputs**:

- **Visualizer Table**: Graph edge table formatted for display in the Relationship Visualizer widget.
- **Results Table**: Reformatted summary table of the active query results.
- **Selected Corpus**: *(Default)* A filtered Corpus containing articles associated with the queried subgraph or selected rows in the results table (`ExtendedSelection`).

Description
-----------

The **Relationship Explorer** constructs dynamic co-occurrence graphs across topics, persons, organizations, locations, and articles.

### Query Modes

- **Proximity / N-Hop**: Discover all concepts connected within N hops from a starting entity.
- **Shortest Path**: Compute the most direct connection between two selected entities or topics.
- **Ego Network**: Extract the relational neighborhood surrounding a specific focal entity.

### Controls

- **Node Type Selection**: Toggle inclusion of Topics, Persons, Organizations, Locations, Misc, Sources, or Articles.
- **Thresholds**: Configure minimum co-occurrence frequency, weight thresholds, and top-K edge cutoffs.
- **Traversal Constraints**: Enforce unique node traversal to prevent cyclic repetition.
