import json
from collections import defaultdict
import numpy as np
from Orange.data import Table, StringVariable, Domain

try:
    from orangecontrib.text.corpus import Corpus
    TRY_CORPUS = True
except ImportError:
    TRY_CORPUS = False

def extract_entities_from_corpus(corpus):
    if corpus is None:
        return []

    ner_cols = [m for m in corpus.domain.metas if isinstance(m, StringVariable) and m.name.startswith("NER_") and m.name not in ("NER_CONFIG", "NER_JSON")]
    ent_map = defaultdict(lambda: {"freq": 0, "type": "MISC"})

    for m in ner_cols:
        cat = m.name.replace("NER_", "")
        if cat not in ["PER", "ORG", "LOC"]:
            cat = "MISC"

        idx = corpus.domain.metas.index(m)
        col_data = corpus.metas[:, idx]

        for val in col_data:
            if val and not (isinstance(val, float) and np.isnan(val)):
                s_val = str(val).strip()
                if s_val and s_val.lower() not in ("nan", "?", "none"):
                    parts = [p.strip() for p in s_val.split(",") if p.strip() and p.strip().lower() not in ("?", "nan", "none") and len(p.strip()) > 1]
                    for p in parts:
                        ent_map[p]["freq"] += 1
                        ent_map[p]["type"] = cat

    extracted = []
    for name, info in ent_map.items():
        extracted.append({"name": name, "type": info["type"], "freq": info["freq"]})

    extracted.sort(key=lambda x: (-x["freq"], x["name"]))
    return extracted

def apply_cleaning_rules(corpus, mapping_rules, extracted_entities, min_freq=2, progress_cb=None, is_stopped_cb=None):
    if not corpus:
        return None, None

    flat_mapping = {}
    for main_ent, data in mapping_rules.items():
        if isinstance(data, list):
            continue
        clean_main_ent = main_ent.rsplit(" [", 1)[0]

        rule_info = {
            "main_name": clean_main_ent,
            "ignore": data.get("ignore", False),
            "override": data.get("override", "Original")
        }

        flat_mapping[main_ent] = rule_info
        for v in data.get("variants", []):
            flat_mapping[v] = rule_info

    ner_cols = [m for m in corpus.domain.metas if isinstance(m, StringVariable) and m.name.startswith("NER_") and m.name not in ("NER_CONFIG", "NER_JSON")]
    col_indices = [corpus.domain.metas.index(m) for m in ner_cols]

    json_col_idx = None
    for m in corpus.domain.metas:
        if isinstance(m, StringVariable) and m.name == "NER_JSON":
            json_col_idx = corpus.domain.metas.index(m)
            break

    idx_to_cat = {}
    cat_to_idx = {}
    for m in ner_cols:
        cat = m.name.replace("NER_", "")
        if cat not in ["PER", "ORG", "LOC"]:
            cat = "MISC"
        c_idx = corpus.domain.metas.index(m)
        idx_to_cat[c_idx] = cat
        cat_to_idx[cat] = c_idx

    global_freqs = {f"{e['name']} [{e['type']}]": e["freq"] for e in extracted_entities}

    new_metas = np.copy(corpus.metas)
    total_rows = len(new_metas)

    for row_idx in range(total_rows):
        if is_stopped_cb and is_stopped_cb():
            return None, None
        new_col_parts = {c_idx: [] for c_idx in col_indices}

        for col_idx in col_indices:
            val = new_metas[row_idx, col_idx]
            if val and not (isinstance(val, float) and np.isnan(val)):
                parts = [p.strip() for p in str(val).split(",") if p.strip()]
                cat = idx_to_cat[col_idx]

                for p in parts:
                    unique_id = f"{p} [{cat}]"
                    if unique_id in flat_mapping:
                        rule = flat_mapping[unique_id]
                        if rule["ignore"]:
                            continue

                        target_cat = rule["override"]
                        target_col_idx = cat_to_idx.get(target_cat)

                        if target_cat != "Original" and target_col_idx is not None:
                            new_col_parts[target_col_idx].append(rule["main_name"])
                        else:
                            new_col_parts[col_idx].append(rule["main_name"])
                    else:
                        if global_freqs.get(unique_id, 0) >= min_freq:
                            new_col_parts[col_idx].append(p)

        cat_results = {}
        for col_idx in col_indices:
            seen = set()
            deduped = []
            for x in new_col_parts[col_idx]:
                if x not in seen:
                    seen.add(x)
                    deduped.append(x)
            new_metas[row_idx, col_idx] = ", ".join(deduped)
            cat_results[idx_to_cat[col_idx]] = deduped

        if json_col_idx is not None:
            json_dict = {
                "PERSON": cat_results.get("PER", []),
                "ORGANIZATION": cat_results.get("ORG", []),
                "LOCATION": cat_results.get("LOC", []),
                "MISC": cat_results.get("MISC", [])
            }
            new_metas[row_idx, json_col_idx] = json.dumps(json_dict, ensure_ascii=False)

        if progress_cb and row_idx % max(1, total_rows // 100) == 0:
            progress_cb((row_idx / total_rows) * 100)

    new_corpus = Table.from_numpy(
        corpus.domain,
        corpus.X,
        corpus.Y,
        new_metas,
        corpus.W
    )

    if TRY_CORPUS:
        try:
            new_corpus = Corpus.from_table(corpus.domain, new_corpus)
            if hasattr(corpus, "tokens"):
                new_corpus.tokens = corpus.tokens
        except Exception:
            pass

    export_mapping = {}
    for k, rule in flat_mapping.items():
        if not rule["ignore"]:
            export_mapping[k] = rule["main_name"]

    var_variant = StringVariable("Variant")
    var_canonical = StringVariable("Canonical")
    map_domain = Domain([], metas=[var_variant, var_canonical])

    map_metas = np.empty((len(export_mapping), 2), dtype=object)
    for i, (v, c) in enumerate(export_mapping.items()):
        map_metas[i, 0] = v
        map_metas[i, 1] = c

    map_table = Table.from_numpy(map_domain, np.empty((len(export_mapping), 0)), metas=map_metas)
    return new_corpus, map_table
