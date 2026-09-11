import os
import json
import re
import numpy as np
from Orange.data import Table, Domain, StringVariable

def get_cache_path(addon_root, model_name):
    safe_name = model_name.replace(" ", "_").replace("/", "_").replace("\\", "_")
    return os.path.join(addon_root, "DATA", "topicinsight", f"{safe_name}_map.json")

def load_model_cache(addon_root, model_name):
    cache_path = get_cache_path(addon_root, model_name)
    if not os.path.exists(cache_path):
        return None
    try:
        with open(cache_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None

def save_model_cache(addon_root, model_name, model_file, raw_topics, stored_n):
    cache_path = get_cache_path(addon_root, model_name)
    os.makedirs(os.path.dirname(cache_path), exist_ok=True)
    entry = {
        "model_name": model_name,
        "model_file": os.path.basename(model_file),
        "stored_n": stored_n,
        "raw_topics": raw_topics
    }
    try:
        with open(cache_path, "w", encoding="utf-8") as f:
            json.dump(entry, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

def apply_topic_map(raw_topics, model_config, limit=30):
    from Addons.Czech_journals.utils.theme import get_color_for_topic

    map_file = model_config.get("map_file", "") if model_config else ""
    map_mode = model_config.get("map_mode", 1) if model_config else 1
    model_type = model_config.get("model_name", "") if model_config else ""

    topic_map = {}
    if map_file and os.path.exists(map_file):
        try:
            with open(map_file, "r", encoding="utf-8") as f:
                topic_map = json.load(f)
        except Exception:
            pass

    topic_names = {}
    for tid_str, dist in topic_map.items():
        if tid_str == "_meta":
            continue
        if tid_str.startswith("Topic_"):
            tid = int(tid_str.split("_")[1])
        elif tid_str.startswith("SuperTopic_"):
            tid = int(tid_str.split("_")[1])

        else:
            try:
                tid = int(tid_str)
            except Exception:
                continue


        if map_mode == 2:
            label = f"Topic {tid}"
        elif isinstance(dist, dict) and ("general" in dist or "narrow" in dist):
            target_key = "general" if map_mode == 0 else "narrow"
            target_dist = dist.get(target_key, {})
            if target_dist:
                label = max(target_dist.items(), key=lambda x: float(x[1]))[0]
            else:
                label = f"Topic {tid}"
        elif dist:
            label = max(dist.items(), key=lambda x: float(x[1]))[0]
        else:
            label = f"Topic {tid}"

        topic_names[tid] = label

    grouped = {}
    for entry in raw_topics:
        tid = entry["tid"]
        keywords = entry["keywords"][:limit]
        label = topic_names.get(tid, f"Topic {tid}")

        if label not in grouped:
            grouped[label] = {
                "id": f"grouped_{abs(hash(label))}",
                "tid": tid,
                "tids": [tid],
                "name": label,
                "color": get_color_for_topic(label),
                "desc": f"Aggregated from {model_type}",
                "prob": 0.0,
                "keywords": []
            }
        else:
            if "tids" in grouped[label]:
                if tid not in grouped[label]["tids"]:
                    grouped[label]["tids"].append(tid)
            else:
                grouped[label]["tids"] = [grouped[label].get("tid", tid), tid]

        for kw in keywords:
            existing = next(
                (item for item in grouped[label]["keywords"] if item["word"] == kw["word"]),
                None
            )
            if existing:
                existing["weight"] = max(existing["weight"], kw["weight"])
            else:
                grouped[label]["keywords"].append({"word": kw["word"], "weight": kw["weight"]})

    output = []
    for label, group in grouped.items():
        group["keywords"].sort(key=lambda x: x["weight"], reverse=True)
        group["keywords"] = group["keywords"][:limit]
        if group["keywords"]:
            max_w = group["keywords"][0]["weight"]
            if max_w > 0:
                for k in group["keywords"]:
                    k["weight"] = k["weight"] / max_w
        output.append(group)

    return output

def compute_corpus_matching(corpus, global_topics, use_weighted=True):
    if not corpus or not global_topics or len(corpus) == 0:
        return global_topics

    topic_kw_map = {}
    topic_word_counts = {}

    for gt in global_topics:
        tname = gt.get("name")
        if not tname:
            continue
        kw_map = {}
        for kw in gt.get("keywords", []):
            orig_word = kw.get("word", "")
            if orig_word:
                w_lower = orig_word.lower()
                kw_map[w_lower] = orig_word
                kw_map[w_lower.replace("_", " ")] = orig_word
                kw_map[w_lower.replace(" ", "_")] = orig_word
        topic_kw_map[tname] = kw_map
        topic_word_counts[tname] = {kw.get("word"): 0.0 for kw in gt.get("keywords", []) if kw.get("word")}

    all_vars = list(corpus.domain.variables) + list(corpus.domain.metas)

    def find_v(names):
        for v in all_vars:
            if v.name in names:
                return v
        lowers = [n.lower() for n in names]
        for v in all_vars:
            if v.name.lower() in lowers:
                return v
        return None

    filtered_var = find_v(["filtered_content"])
    full_var = find_v(["full_content", "text", "content", "body", "obsah", "clanek"])
    topics_var = find_v(["TOPICS", "topics_json", "raw_topics_json", "topics"])

    def get_text_from_inst(inst, var):
        if not var:
            return ""
        val = inst[var]
        if val is None or (isinstance(val, float) and np.isnan(val)):
            return ""
        if hasattr(var, "str_val"):
            s = var.str_val(val)
            if s and s not in ("nan", "Unknown", "?"):
                return s
        s = str(val)
        if s and s not in ("nan", "Unknown", "?"):
            return s
        return ""

    tokens_list = getattr(corpus, 'tokens', None)
    documents = getattr(corpus, 'documents', None)
    total = len(corpus)

    for i in range(total):
        inst = corpus[i]
        text = get_text_from_inst(inst, filtered_var)
        if not text:
            text = get_text_from_inst(inst, full_var)
        if not text:
            if tokens_list is not None and len(tokens_list) > i and tokens_list[i]:
                text = " ".join([str(t) for t in tokens_list[i]])
            elif documents is not None and len(documents) > i and documents[i]:
                text = str(documents[i])

        tokens = re.findall(r'\w+', text.lower()) if text else []
        if not tokens:
            continue

        token_counts = {}
        for token in tokens:
            token_counts[token] = token_counts.get(token, 0) + 1

        for j in range(len(tokens) - 1):
            bg_space = f"{tokens[j]} {tokens[j+1]}"
            bg_under = f"{tokens[j]}_{tokens[j+1]}"
            token_counts[bg_space] = token_counts.get(bg_space, 0) + 1
            token_counts[bg_under] = token_counts.get(bg_under, 0) + 1

        doc_topics = {}
        if topics_var:
            raw_top = get_text_from_inst(inst, topics_var)
            if raw_top and raw_top not in ("[]", "nan"):
                try:
                    parsed_topics = json.loads(raw_top)
                    if isinstance(parsed_topics, list):
                        if use_weighted:
                            for t in parsed_topics:
                                if isinstance(t, dict):
                                    t_name = t.get("name") or t.get("topic") or t.get("label")
                                    t_val = t.get("value") if "value" in t else t.get("score", t.get("weight", 0.0))
                                    if t_name:
                                        doc_topics[str(t_name)] = float(t_val)
                                elif isinstance(t, (list, tuple)) and len(t) >= 2:
                                    doc_topics[str(t[0])] = float(t[1])
                        else:
                            if parsed_topics:
                                best = None
                                best_v = -1.0
                                for t in parsed_topics:
                                    if isinstance(t, dict):
                                        t_name = t.get("name") or t.get("topic") or t.get("label")
                                        t_val = t.get("value") if "value" in t else t.get("score", t.get("weight", 0.0))
                                        if t_name and float(t_val) > best_v:
                                            best_v = float(t_val)
                                            best = str(t_name)
                                    elif isinstance(t, (list, tuple)) and len(t) >= 2:
                                        if float(t[1]) > best_v:
                                            best_v = float(t[1])
                                            best = str(t[0])
                                if best:
                                    doc_topics[best] = 1.0
                    elif isinstance(parsed_topics, dict):
                        for k, v in parsed_topics.items():
                            doc_topics[str(k)] = float(v)
                except Exception:
                    pass

        matched_keys = {}
        for tname, tweight in doc_topics.items():
            if tweight <= 0:
                continue
            if tname in topic_kw_map:
                matched_keys[tname] = tweight
            else:
                norm_t = str(tname).strip().lower()
                for k in topic_kw_map:
                    if k.strip().lower() == norm_t:
                        matched_keys[k] = tweight
                        break

        if not matched_keys:
            matched_keys = {gt.get("name"): 1.0 for gt in global_topics}

        for tname, tweight in matched_keys.items():
            kw_map = topic_kw_map.get(tname, {})
            for token, count in token_counts.items():
                if token in kw_map:
                    orig_w = kw_map[token]
                    topic_word_counts[tname][orig_w] += count * tweight

    out_topics = []
    for gt in global_topics:
        tname = gt.get("name")
        if not tname:
            continue
        counts = topic_word_counts.get(tname, {})
        new_kws = []
        for kw in gt.get("keywords", []):
            orig_w = kw["word"]
            c = counts.get(orig_w, 0.0)
            new_kws.append({"word": orig_w, "weight": c})
        new_kws.sort(key=lambda x: x["weight"], reverse=True)
        new_gt = gt.copy()
        new_gt["keywords"] = new_kws
        out_topics.append(new_gt)

    return out_topics

def create_topic_words_table(matched_topics):
    if not matched_topics:
        return None

    max_words = 0
    for t in matched_topics:
        valid_words = [kw for kw in t.get("keywords", []) if kw.get("weight", 0) > 0]
        if len(valid_words) > max_words:
            max_words = len(valid_words)

    metas = [StringVariable("Topic")]
    for i in range(1, max_words + 1):
        metas.append(StringVariable(f"Word {i}"))

    domain = Domain([], metas=metas)

    data_metas = []
    for t in matched_topics:
        tname = t.get("name", "Unknown")
        valid_words = [kw for kw in t.get("keywords", []) if kw.get("weight", 0) > 0]
        if not valid_words:
            continue

        row = [tname]
        for kw in valid_words:
            row.append(f"{kw['word']}, {round(kw['weight'], 4)}")

        while len(row) < max_words + 1:
            row.append("")

        data_metas.append(row)

    if data_metas:
        M = np.array(data_metas, dtype=object)
        return Table.from_numpy(domain, np.empty((len(data_metas), 0)), metas=M)
    return Table.from_list(domain, [])
