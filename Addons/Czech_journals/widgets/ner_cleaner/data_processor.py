import json
from collections import defaultdict
import numpy as np
from Orange.data import Table, StringVariable, Domain
from Addons.Czech_journals.utils.corpus import CONFIGDATA_META, merge_configdata, read_configdata_section

try:
    from orangecontrib.text.corpus import Corpus
    TRY_CORPUS = True
except ImportError:
    TRY_CORPUS = False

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

    ner_col_candidates = {
        "NER_PER": "PER", "entities_person": "PER",
        "NER_ORG": "ORG", "entities_org": "ORG",
        "NER_LOC": "LOC", "entities_loc": "LOC",
        "NER_MISC": "MISC", "entities_misc": "MISC",
    }
    ner_cols = [m for m in corpus.domain.metas if isinstance(m, StringVariable) and m.name in ner_col_candidates]
    col_indices = [corpus.domain.metas.index(m) for m in ner_cols]

    json_col_idx = None
    cd_col_idx = None
    for m in corpus.domain.metas:
        if isinstance(m, StringVariable) and m.name in ("NER_JSON", "entities_json"):
            json_col_idx = corpus.domain.metas.index(m)
        elif isinstance(m, StringVariable) and m.name == CONFIGDATA_META:
            cd_col_idx = corpus.domain.metas.index(m)

    idx_to_cat = {}
    cat_to_idx = {}
    for m in ner_cols:
        cat = ner_col_candidates[m.name]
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

        if col_indices:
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

            if cd_col_idx is not None:
                cd_ner_dict = {
                    "PERSON": cat_results.get("PER", []),
                    "ORGANIZATION": cat_results.get("ORG", []),
                    "LOCATION": cat_results.get("LOC", []),
                    "MISC": cat_results.get("MISC", []),
                }
                new_metas[row_idx, cd_col_idx] = merge_configdata(new_metas[row_idx, cd_col_idx], ner=cd_ner_dict)
            if json_col_idx is not None:
                json_dict = {
                    "PERSON": cat_results.get("PER", []),
                    "ORGANIZATION": cat_results.get("ORG", []),
                    "LOCATION": cat_results.get("LOC", []),
                    "MISC": cat_results.get("MISC", [])
                }
                new_metas[row_idx, json_col_idx] = json.dumps(json_dict, ensure_ascii=False)
        elif cd_col_idx is not None:
            parsed_cd = read_configdata_section(new_metas[row_idx, cd_col_idx], "ner")
            if isinstance(parsed_cd, dict):
                cat_buckets = {"PER": [], "ORG": [], "LOC": [], "MISC": []}
                for k_cat, items in parsed_cd.items():
                    cu = str(k_cat).upper()
                    cat = "PER" if "PER" in cu else ("ORG" if "ORG" in cu else ("LOC" if "LOC" in cu else "MISC"))
                    if not isinstance(items, list):
                        continue
                    for p in items:
                        p_s = str(p).strip()
                        if not p_s:
                            continue
                        unique_id = f"{p_s} [{cat}]"
                        if unique_id in flat_mapping:
                            rule = flat_mapping[unique_id]
                            if rule["ignore"]:
                                continue
                            target_cat = rule["override"]
                            dest_cat = target_cat if target_cat in cat_buckets else cat
                            cat_buckets[dest_cat].append(rule["main_name"])
                        else:
                            if global_freqs.get(unique_id, 0) >= min_freq:
                                cat_buckets[cat].append(p_s)
                for ck in cat_buckets:
                    cat_buckets[ck] = list(dict.fromkeys(cat_buckets[ck]))
                new_metas[row_idx, cd_col_idx] = merge_configdata(
                    new_metas[row_idx, cd_col_idx],
                    ner={
                        "PERSON": cat_buckets["PER"],
                        "ORGANIZATION": cat_buckets["ORG"],
                        "LOCATION": cat_buckets["LOC"],
                        "MISC": cat_buckets["MISC"],
                    },
                )
        elif json_col_idx is not None:
            raw_j = new_metas[row_idx, json_col_idx]
            if raw_j and not (isinstance(raw_j, float) and np.isnan(raw_j)):
                try:
                    parsed_j = json.loads(str(raw_j))
                except Exception:
                    parsed_j = None
                if isinstance(parsed_j, dict):
                    cat_buckets = {"PER": [], "ORG": [], "LOC": [], "MISC": []}
                    for k_cat, items in parsed_j.items():
                        cu = str(k_cat).upper()
                        cat = "PER" if "PER" in cu else ("ORG" if "ORG" in cu else ("LOC" if "LOC" in cu else "MISC"))
                        if not isinstance(items, list):
                            continue
                        for p in items:
                            p_s = str(p).strip()
                            if not p_s:
                                continue
                            unique_id = f"{p_s} [{cat}]"
                            if unique_id in flat_mapping:
                                rule = flat_mapping[unique_id]
                                if rule["ignore"]:
                                    continue
                                target_cat = rule["override"]
                                dest_cat = target_cat if target_cat in cat_buckets else cat
                                cat_buckets[dest_cat].append(rule["main_name"])
                            else:
                                if global_freqs.get(unique_id, 0) >= min_freq:
                                    cat_buckets[cat].append(p_s)
                    for ck in cat_buckets:
                        cat_buckets[ck] = list(dict.fromkeys(cat_buckets[ck]))
                    new_metas[row_idx, json_col_idx] = json.dumps({
                        "PERSON": cat_buckets["PER"],
                        "ORGANIZATION": cat_buckets["ORG"],
                        "LOCATION": cat_buckets["LOC"],
                        "MISC": cat_buckets["MISC"],
                    }, ensure_ascii=False)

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
