import json
from collections import defaultdict

def extract_corpus_entities(corpus):
    if corpus is None or corpus.domain is None:
        return [], [], {}, False

    domain = corpus.domain
    meta_names = [m.name for m in domain.metas]

    per_idx = meta_names.index("NER_PER") if "NER_PER" in meta_names else (meta_names.index("entities_person") if "entities_person" in meta_names else -1)
    org_idx = meta_names.index("NER_ORG") if "NER_ORG" in meta_names else (meta_names.index("entities_org") if "entities_org" in meta_names else -1)
    loc_idx = meta_names.index("NER_LOC") if "NER_LOC" in meta_names else (meta_names.index("entities_loc") if "entities_loc" in meta_names else -1)
    misc_idx = meta_names.index("NER_MISC") if "NER_MISC" in meta_names else (meta_names.index("entities_misc") if "entities_misc" in meta_names else -1)
    ent_json_idx = meta_names.index("entities_json") if "entities_json" in meta_names else -1

    has_ner = not (per_idx == -1 and org_idx == -1 and loc_idx == -1 and misc_idx == -1 and ent_json_idx == -1)

    entity_counts = defaultdict(int)
    entity_types = {}
    article_entity_sets = []

    for inst in corpus:
        doc_entities = {}
        if ent_json_idx >= 0:
            val = inst.metas[ent_json_idx]
            if val and str(val) != "nan":
                try:
                    p = json.loads(str(val))
                    if isinstance(p, dict):
                        for cat, items in p.items():
                            ctype = "PER" if "PER" in cat.upper() else ("ORG" if "ORG" in cat.upper() else ("LOC" if "LOC" in cat.upper() else "MISC"))
                            for item in items:
                                c_name = item.strip()
                                if c_name:
                                    doc_entities[c_name] = ctype
                except Exception:
                    pass

        def parse_comma(col_idx, ent_type):
            if col_idx >= 0:
                val = inst.metas[col_idx]
                if val and str(val) != "nan" and str(val) != "":
                    for name_item in str(val).split(","):
                        c_name = name_item.strip()
                        if c_name and len(c_name) > 1:
                            doc_entities[c_name] = ent_type

        parse_comma(per_idx, "PER")
        parse_comma(org_idx, "ORG")
        parse_comma(loc_idx, "LOC")
        parse_comma(misc_idx, "MISC")

        for e_name, e_type in doc_entities.items():
            entity_counts[e_name] += 1
            entity_types[e_name] = e_type

        article_entity_sets.append(set(doc_entities.keys()))

    entities_list = []
    for e_name, count in entity_counts.items():
        entities_list.append({
            "name": e_name,
            "type": entity_types.get(e_name, "MISC"),
            "freq": count
        })

    entity_type_map = {e["name"]: e["type"] for e in entities_list}
    return entities_list, article_entity_sets, entity_type_map, has_ner

from Addons.Czech_journals.widgets.common.ner_selector.ner_extractor import (
    filter_corpus_by_entities as _common_filter_corpus_by_entities
)

def filter_corpus_by_entities(corpus, article_entity_sets, selected_entity_names, filter_entity_lists=False):
    return _common_filter_corpus_by_entities(
        corpus,
        article_entity_sets,
        selected_entity_names,
        filter_entity_lists=filter_entity_lists
    )
