NER Labeler
===========

Extracts named entities (Persons, Organizations, Locations, Miscellaneous) using NameTag 2 or Transformer NER models.

Signals
-------

**Inputs**:

- **Corpus**: An Orange Corpus object containing Czech news articles.

**Outputs**:

- **Corpus**: The enriched Corpus object with `NER_PER`, `NER_ORG`, `NER_LOC`, and `NER_MISC` attributes.
- **Named Entities Data**: A tabular list containing `url` and non-empty `NER_PER`, `NER_ORG`, `NER_LOC`, and `NER_MISC` meta columns.

Description
-----------

The **NER Labeler** identifies and classifies named entities in Czech text.

### Model Options

- **NameTag 2**: Fast Czech morphological entity recognizer optimized for local CPU execution.
- **Transformer**: Deep contextual Czech model (`RobeCzech`) providing high precision on complex sentence structures.

### Extraction Settings

- **Entity Types**: Select which entity classes to detect:
  - Persons (PER)
  - Organizations (ORG)
  - Locations (LOC)
  - Miscellaneous (MISC)
- **Lemmatize Entities**: Converts inflected entity forms into nominative singular base form (e.g., "v Praze" -> "Praha").
- **Multithreading**: Accelerates batch processing across multiple worker threads.
- **Cache Management**: Persists extracted entities across runs to avoid redundant re-computation.
