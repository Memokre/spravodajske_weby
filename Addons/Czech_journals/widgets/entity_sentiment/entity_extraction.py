import json
from collections import defaultdict
from Addons.Czech_journals.utils.corpus import CONFIGDATA_META, read_configdata_section

def extract_entity_list(corpus, entities_table=None, selected_names=None, min_freq=1, target_col=None):
    entity_dict = {}
    if entities_table is not None and len(entities_table) > 0:
        dom = entities_table.domain
        all_vars = list(dom.variables) + list(dom.metas)
        target_var = None
        type_var = None

        if target_col and target_col != "Auto-detect":
            for v in all_vars:
                if v.name == target_col:
                    target_var = v
                    break

        if target_var is None:
            for v in all_vars:
                name_low = v.name.lower()
                if name_low in ("entity", "entity_name", "item_name", "name", "ner", "entities", "item"):
                    target_var = v
                    break

        if target_var is None:
            for v in dom.metas:
                if v.is_string and v.name.lower() not in ("record_type", "type", "category", "item_type", "raw_topics_json", "raw_entities_json", "raw_sentiment_json"):
                    target_var = v
                    break

        wide_vars = [m for m in dom.metas if m.name.lower().startswith("entities_") or m.name == "Raw_Entities_JSON"]
        if target_var is None and wide_vars:
            for row in entities_table:
                for evar in wide_vars:
                    raw = str(row[evar]).strip()
                    if not raw or raw.lower() in ("nan", "?", "none"):
                        continue
                    if evar.name == "Raw_Entities_JSON":
                        try:
                            data = json.loads(raw)
                            if isinstance(data, dict):
                                for cat_k, items_k in data.items():
                                    cat_u = cat_k.upper()
                                    etype = "PER" if "PER" in cat_u else ("ORG" if "ORG" in cat_u else ("LOC" if "LOC" in cat_u else "MISC"))
                                    for ename in items_k:
                                        sname = str(ename).strip()
                                        if sname:
                                            entity_dict[sname] = etype
                        except Exception:
                            pass
                    else:
                        cat_k = evar.name.replace("Entities_", "").replace("entities_", "").upper()
                        etype = "PER" if "PER" in cat_k else ("ORG" if "ORG" in cat_k else ("LOC" if "LOC" in cat_k else "MISC"))
                        for item in raw.split(","):
                            sname = item.strip()
                            if sname and len(sname) > 1:
                                entity_dict[sname] = etype
            if entity_dict:
                return entity_dict

        if target_var is None and len(all_vars) > 0:
            target_var = all_vars[0]

        for v in all_vars:
            name_low = v.name.lower()
            if name_low in ("item_type", "ner_type", "entity_type", "type", "category", "label"):
                type_var = v
                break

        meta_names = [m.name for m in dom.metas]
        has_cat = "Category" in meta_names
        has_rec = "Record_Type" in meta_names
        is_custom_col = bool(target_col and target_col != "Auto-detect")

        for row in entities_table:
            if not is_custom_col:
                if has_cat:
                    cat_val = str(row["Category"]).strip()
                    if cat_val and cat_val.lower() != "entity":
                        continue
                if has_rec:
                    rec_val = str(row["Record_Type"]).strip()
                    if rec_val and not rec_val.lower().startswith("entity"):
                        continue
            val = str(row[target_var]).strip()
            if not val or val.lower() in ("nan", "?", "none"):
                continue
            if type_var is not None and type_var != target_var:
                raw_type = str(row[type_var]).strip().upper()
                if "PER" in raw_type:
                    etype = "PER"
                elif "ORG" in raw_type:
                    etype = "ORG"
                elif "LOC" in raw_type:
                    etype = "LOC"
                else:
                    etype = raw_type
            else:
                etype = ""
            entity_dict[val] = etype
        return entity_dict

    if corpus is None or len(corpus) == 0:
        return {}

    dom = corpus.domain
    meta_names = [m.name for m in dom.metas]
    meta_dict = {m.name: m for m in dom.metas}

    cd_var = meta_dict.get(CONFIGDATA_META)
    json_var = None
    for name in ("NER_JSON", "ner_json"):
        if name in meta_dict:
            json_var = meta_dict[name]
            break

    counts = defaultdict(int)
    types = {}

    if cd_var is not None:
        for row in corpus:
            data = read_configdata_section(row, "ner", var=cd_var)
            if isinstance(data, dict):
                for etype, elist in data.items():
                    cat_u = etype.replace("NER_", "").upper()
                    norm_type = "PER" if "PER" in cat_u else ("ORG" if "ORG" in cat_u else ("LOC" if "LOC" in cat_u else "MISC"))
                    if isinstance(elist, list):
                        for ename in elist:
                            ename_str = str(ename).strip()
                            if ename_str:
                                counts[ename_str] += 1
                                types[ename_str] = norm_type

    if not counts and json_var is not None:
        for row in corpus:
            raw = str(row[json_var]).strip()
            if not raw or raw.lower() == "nan":
                continue
            try:
                data = json.loads(raw)
                if isinstance(data, dict):
                    for etype, elist in data.items():
                        cat_u = etype.replace("NER_", "").upper()
                        norm_type = "PER" if "PER" in cat_u else ("ORG" if "ORG" in cat_u else ("LOC" if "LOC" in cat_u else "MISC"))
                        if isinstance(elist, list):
                            for ename in elist:
                                ename_str = str(ename).strip()
                                if ename_str:
                                    counts[ename_str] += 1
                                    types[ename_str] = norm_type
            except Exception:
                pass

    if not counts:
        for cat in ("PER", "ORG", "LOC", "MISC"):
            col = f"NER_{cat}"
            if col in meta_dict:
                cvar = meta_dict[col]
                for row in corpus:
                    raw = str(row[cvar]).strip()
                    if not raw or raw.lower() in ("nan", "?", "none"):
                        continue
                    parts = [p.strip() for p in raw.split(",") if p.strip() and p.strip().lower() not in ("?", "nan", "none") and len(p.strip()) > 1]
                    for p in parts:
                        counts[p] += 1
                        types[p] = cat

    selected_set = set(selected_names) if selected_names else None
    for name, freq in counts.items():
        if freq < min_freq:
            continue
        if selected_set is not None and name not in selected_set:
            continue
        entity_dict[name] = types.get(name, "MISC")

    return entity_dict
