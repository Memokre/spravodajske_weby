import json
from collections import defaultdict
import numpy as np
from Orange.data import Table
from Addons.Czech_journals.utils.corpus import CONFIGDATA_META, merge_configdata, read_configdata_section

try:
    from orangecontrib.text.corpus import Corpus
except ImportError:
    Corpus = None

def extract_corpus_entities(corpus, is_stopped_cb=None):
    if corpus is None or corpus.domain is None:
        return [], [], {}, False

    domain = corpus.domain
    meta_names = [m.name for m in domain.metas]

    per_idx = meta_names.index("NER_PER") if "NER_PER" in meta_names else (meta_names.index("entities_person") if "entities_person" in meta_names else -1)
    org_idx = meta_names.index("NER_ORG") if "NER_ORG" in meta_names else (meta_names.index("entities_org") if "entities_org" in meta_names else -1)
    loc_idx = meta_names.index("NER_LOC") if "NER_LOC" in meta_names else (meta_names.index("entities_loc") if "entities_loc" in meta_names else -1)
    misc_idx = meta_names.index("NER_MISC") if "NER_MISC" in meta_names else (meta_names.index("entities_misc") if "entities_misc" in meta_names else -1)
    ent_json_idx = meta_names.index("NER_JSON") if "NER_JSON" in meta_names else (meta_names.index("entities_json") if "entities_json" in meta_names else -1)
    cd_idx = meta_names.index(CONFIGDATA_META) if CONFIGDATA_META in meta_names else -1

    has_ner = not (per_idx == -1 and org_idx == -1 and loc_idx == -1 and misc_idx == -1 and ent_json_idx == -1 and cd_idx == -1)
    if not has_ner:
        return [], [], {}, False

    num_articles = len(corpus)
    article_entity_sets = [set() for _ in range(num_articles)]
    entity_counts = defaultdict(int)
    entity_types = {}

    if cd_idx >= 0:
        cd_col = corpus.metas[:, cd_idx]
        for row_idx, val in enumerate(cd_col):
            if is_stopped_cb and is_stopped_cb():
                return [], [], {}, False
            parsed = read_configdata_section(val, "ner")
            if isinstance(parsed, dict):
                for cat, items in parsed.items():
                    cat_upper = cat.upper()
                    ctype = "PER" if "PER" in cat_upper else ("ORG" if "ORG" in cat_upper else ("LOC" if "LOC" in cat_upper else "MISC"))
                    if isinstance(items, list):
                        for item in items:
                            c_name = str(item).strip()
                            if c_name:
                                article_entity_sets[row_idx].add(c_name)
                                entity_types[c_name] = ctype

    if ent_json_idx >= 0:
        json_col = corpus.metas[:, ent_json_idx]
        for row_idx, val in enumerate(json_col):
            if is_stopped_cb and is_stopped_cb():
                return [], [], {}, False
            if not val:
                continue
            s_val = str(val)
            if s_val == "nan" or not s_val:
                continue
            try:
                parsed = json.loads(s_val)
                if isinstance(parsed, dict):
                    for cat, items in parsed.items():
                        cat_upper = cat.upper()
                        ctype = "PER" if "PER" in cat_upper else ("ORG" if "ORG" in cat_upper else ("LOC" if "LOC" in cat_upper else "MISC"))
                        for item in items:
                            c_name = item.strip()
                            if c_name:
                                article_entity_sets[row_idx].add(c_name)
                                entity_types[c_name] = ctype
            except Exception:
                pass

    col_mappings = [
        (per_idx, "PER"),
        (org_idx, "ORG"),
        (loc_idx, "LOC"),
        (misc_idx, "MISC")
    ]

    for c_idx, c_type in col_mappings:
        if c_idx < 0:
            continue
        col_data = corpus.metas[:, c_idx]
        for row_idx, val in enumerate(col_data):
            if not val:
                continue
            if isinstance(val, float) and np.isnan(val):
                continue
            s_val = str(val).strip()
            if not s_val or s_val == "nan":
                continue
            for item in s_val.split(","):
                c_name = item.strip()
                if c_name and len(c_name) > 1:
                    article_entity_sets[row_idx].add(c_name)
                    if c_name not in entity_types:
                        entity_types[c_name] = c_type

    for doc_ents in article_entity_sets:
        for e_name in doc_ents:
            entity_counts[e_name] += 1

    entities_list = []
    for e_name, count in entity_counts.items():
        etype = entity_types.get(e_name, "MISC")
        entities_list.append({
            "name": e_name,
            "type": etype,
            "freq": count,
            "unique_id": f"{e_name} [{etype}]"
        })

    entities_list.sort(key=lambda x: (-x["freq"], x["name"].lower()))
    entity_type_map = {e["name"]: e["type"] for e in entities_list}
    return entities_list, article_entity_sets, entity_type_map, True

def prune_corpus_entity_lists(corpus, selected_entity_names):
    if not corpus or len(corpus) == 0 or not selected_entity_names:
        return corpus

    selected_set = set(selected_entity_names)
    domain = corpus.domain

    str_col_indices = []
    for idx, m in enumerate(domain.metas):
        name_lower = m.name.lower()
        if m.name.startswith("NER_") and m.name not in ("NER_CONFIG", "NER_JSON", "NER_JSON_RAW"):
            str_col_indices.append(idx)
        elif name_lower in ("entities_person", "entities_org", "entities_loc", "entities_misc", "ner_per", "ner_org", "ner_loc", "ner_misc"):
            str_col_indices.append(idx)

    json_col_indices = []
    cd_col_idx = -1
    for idx, m in enumerate(domain.metas):
        name_lower = m.name.lower()
        if name_lower in ("ner_json", "entities_json"):
            json_col_indices.append(idx)
        elif m.name == CONFIGDATA_META:
            cd_col_idx = idx

    if not str_col_indices and not json_col_indices and cd_col_idx < 0:
        return corpus

    new_metas = np.copy(corpus.metas)
    total_rows = len(new_metas)

    for row_idx in range(total_rows):
        for col_idx in str_col_indices:
            val = new_metas[row_idx, col_idx]
            if val and not (isinstance(val, float) and np.isnan(val)):
                s_val = str(val).strip()
                if s_val and s_val != "nan":
                    kept = [p.strip() for p in s_val.split(",") if p.strip() in selected_set]
                    new_metas[row_idx, col_idx] = ", ".join(kept)

        if cd_col_idx >= 0:
            cd_val = new_metas[row_idx, cd_col_idx]
            ner_sec = read_configdata_section(cd_val, "ner")
            if isinstance(ner_sec, dict):
                cleaned_ner = {}
                for cat, items in ner_sec.items():
                    if isinstance(items, list):
                        cleaned_ner[cat] = [it for it in items if str(it).strip() in selected_set]
                    else:
                        cleaned_ner[cat] = items
                new_metas[row_idx, cd_col_idx] = merge_configdata(cd_val, ner=cleaned_ner)

        for col_idx in json_col_indices:
            val = new_metas[row_idx, col_idx]
            if val and not (isinstance(val, float) and np.isnan(val)):
                s_val = str(val).strip()
                if s_val and s_val != "nan":
                    try:
                        parsed = json.loads(s_val)
                        if isinstance(parsed, dict):
                            cleaned_dict = {}
                            for cat, items in parsed.items():
                                if isinstance(items, list):
                                    kept_items = []
                                    for item in items:
                                        if isinstance(item, str):
                                            if item.strip() in selected_set:
                                                kept_items.append(item.strip())
                                        elif isinstance(item, dict):
                                            ent_name = item.get("name") or item.get("text") or ""
                                            if str(ent_name).strip() in selected_set:
                                                kept_items.append(item)
                                    cleaned_dict[cat] = kept_items
                                else:
                                    cleaned_dict[cat] = items
                            new_metas[row_idx, col_idx] = json.dumps(cleaned_dict, ensure_ascii=False)
                        elif isinstance(parsed, list):
                            kept_items = []
                            for item in parsed:
                                if isinstance(item, str):
                                    if item.strip() in selected_set:
                                        kept_items.append(item.strip())
                                elif isinstance(item, dict):
                                    ent_name = item.get("name") or item.get("text") or ""
                                    if str(ent_name).strip() in selected_set:
                                        kept_items.append(item)
                            new_metas[row_idx, col_idx] = json.dumps(kept_items, ensure_ascii=False)
                    except Exception:
                        pass

    try:
        new_corpus = Table.from_numpy(
            corpus.domain,
            corpus.X,
            corpus.Y,
            new_metas,
            corpus.W
        )
        if Corpus is not None:
            try:
                new_corpus = Corpus.from_table(corpus.domain, new_corpus)
                if hasattr(corpus, "tokens"):
                    new_corpus.tokens = corpus.tokens
            except Exception:
                pass
        return new_corpus
    except Exception:
        corpus.metas[:] = new_metas
        return corpus

def filter_corpus_by_entities(corpus, article_entity_sets, selected_entity_names, filter_entity_lists=False, is_stopped_cb=None):
    if not corpus or len(corpus) == 0:
        return None, None

    selected_set = set(selected_entity_names)
    if not selected_set:
        return corpus, None

    matching_indices = []
    opposite_indices = []

    for i, doc_ents in enumerate(article_entity_sets):
        if is_stopped_cb and is_stopped_cb():
            return None, None
        if bool(selected_set.intersection(doc_ents)):
            matching_indices.append(i)
        else:
            opposite_indices.append(i)

    matching_corpus = corpus[matching_indices] if matching_indices else corpus[[]]
    opposite_corpus = corpus[opposite_indices] if opposite_indices else corpus[[]]

    if matching_corpus is not None and filter_entity_lists:
        matching_corpus = prune_corpus_entity_lists(matching_corpus, selected_entity_names)

    return matching_corpus, opposite_corpus
