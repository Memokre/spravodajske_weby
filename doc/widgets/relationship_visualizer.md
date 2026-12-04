Relationship Visualizer
=======================

Interactive vector graph visualizer with layout controls, tree sparsifier, and SVG/PNG export.

Signals
-------

**Inputs**:

- **Visualizer Table**: A graph edge table emitted by Relationship Explorer or an equivalent data table.

**Outputs**:

- **Selected Nodes**: *(Default)* Orange Table listing the selected canvas nodes (`Node`, `Type`, `Degree`, `Total_Weight`).
- **Selected Edges**: Filtered subset of the input `Visualizer Table` containing edges connected to the selected nodes.

Description
-----------

The **Relationship Visualizer** renders interactive network graphs with visual styling tailored for media discourse analysis.

### Features

- **Layout Algorithms**:
  - Spring Layout (Force-directed)
  - Circular Layout
  - Kamada-Kawai Layout
  - Shell Layout
- **Tree Sparsifier**: Density slider using minimum spanning trees to simplify dense networks without disconnecting clusters.
- **Visual Display**: Toggle entity type color badges, directional edge arrows, and node labels.
- **Interaction**: Zoom, pan, inspect node attributes, and re-center graph layouts.
- **High-Resolution Export**: Export vector SVG, PDF, and high-DPI PNG images for publications.
