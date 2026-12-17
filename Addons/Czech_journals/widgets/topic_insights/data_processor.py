import os
import json
import math
import re
import hashlib
import numpy as np
from Orange.data import Table, Domain, StringVariable, ContinuousVariable

try:
    from Addons.Czech_journals.utils.database import (
        get_insights_cache,
        save_insights_cache
    )
except Exception:
    get_insights_cache = None
    save_insights_cache = None

def get_cache_path(addon_root, model_name, level="sub"):
    from Addons.Czech_journals.utils.models.loader import get_user_data_dir
    safe_name = model_name.replace(" ", "_").replace("/", "_").replace("\\", "_")
    fname = f"{safe_name}_{level}_map.json" if (level and level != "sub") else f"{safe_name}_map.json"
    return os.path.join(get_user_data_dir(), "topicinsight", fname)


def _get_legacy_cache_path(addon_root, model_name, level="sub"):
    safe_name = model_name.replace(" ", "_").replace("/", "_").replace("\\", "_")
    fname = f"{safe_name}_{level}_map.json" if (level and level != "sub") else f"{safe_name}_map.json"
    return os.path.join(addon_root, "DATA", "topicinsight", fname)


def load_model_cache(addon_root, model_name, level="sub"):
    if get_insights_cache is not None:
        try:
            res = get_insights_cache(model_name, level)
            if res is not None:
                return res
        except Exception:
            pass

    for cache_path in (get_cache_path(addon_root, model_name, level), _get_legacy_cache_path(addon_root, model_name, level)):
        if not os.path.exists(cache_path):
            continue
        try:
            with open(cache_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            print(f"Warning: corrupt topic_insights cache at {cache_path}: {e}")
    return None


def save_model_cache(addon_root, model_name, model_file, raw_topics, stored_n, level="sub"):
    if save_insights_cache is not None:
        try:
            save_insights_cache(model_name, level, stored_n, raw_topics)
            return
        except Exception:
            pass

    import tempfile
    cache_path = get_cache_path(addon_root, model_name, level)
    cache_dir = os.path.dirname(cache_path)
    os.makedirs(cache_dir, exist_ok=True)
    entry = {
        "model_name": model_name,
        "model_file": os.path.basename(model_file),
        "level": level,
        "stored_n": stored_n,
        "raw_topics": raw_topics
    }
    tmp_path = ""
    try:
        fd, tmp_path = tempfile.mkstemp(prefix=".ti_", suffix=".tmp", dir=cache_dir)
        os.close(fd)
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(entry, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, cache_path)
    except Exception:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except Exception:
                pass

def apply_topic_map(raw_topics, model_config, limit=30):
    from Addons.Czech_journals.widgets.common.style import get_color_for_topic

    map_file = model_config.get("map_file", "") if model_config else ""
    map_mode = model_config.get("map_mode", 0) if model_config else 0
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
            target_key = "narrow" if map_mode == 0 else "general"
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
        if label.strip().lower() in ("datový šum", "datovy sum", "šum", "noise"):
            continue

        if label not in grouped:
            digest = hashlib.md5(label.encode("utf-8")).hexdigest()[:12]
            grouped[label] = {
                "id": f"grouped_{digest}",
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

def compute_corpus_matching(corpus, global_topics, use_weighted=True, is_stopped_cb=None):
    if not corpus or not global_topics:
        return global_topics

    topic_word_counts = {}
    topic_kw_map = {}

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
    primary_topic_var = find_v(["Primary_Topic", "primary_topic", "maintopic"])
    primary_score_var = find_v(["Primary_Topic_Score", "primary_topic_score"])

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
        if is_stopped_cb and is_stopped_cb():
            return None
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
            token_counts[bg_space] = token_counts.get(bg_space, 0) + 1

        doc_len = float(max(1, len(tokens)))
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
                                        fv = float(t_val)
                                        if math.isfinite(fv):
                                            k_name = str(t_name)
                                            doc_topics[k_name] = doc_topics.get(k_name, 0.0) + fv
                                elif isinstance(t, (list, tuple)) and len(t) >= 2:
                                    fv = float(t[1])
                                    if math.isfinite(fv):
                                        k_name = str(t[0])
                                        doc_topics[k_name] = doc_topics.get(k_name, 0.0) + fv
                        else:
                            if parsed_topics:
                                best = None
                                best_v = -1.0
                                for t in parsed_topics:
                                    if isinstance(t, dict):
                                        t_name = t.get("name") or t.get("topic") or t.get("label")
                                        t_val = t.get("value") if "value" in t else t.get("score", t.get("weight", 0.0))
                                    elif isinstance(t, (list, tuple)) and len(t) >= 2:
                                        t_name, t_val = t[0], t[1]
                                    else:
                                        continue
                                    fv = float(t_val)
                                    if t_name and math.isfinite(fv) and fv > best_v:
                                        best_v = fv
                                        best = str(t_name)
                                if best:
                                    doc_topics[best] = 1.0
                    elif isinstance(parsed_topics, dict):
                        for k, v in parsed_topics.items():
                            fv = float(v)
                            if math.isfinite(fv):
                                doc_topics[str(k)] = doc_topics.get(str(k), 0.0) + fv
                except Exception:
                    pass
        if not doc_topics and primary_topic_var:
            p_name = get_text_from_inst(inst, primary_topic_var)
            if p_name:
                p_val = 1.0
                if use_weighted and primary_score_var:
                    try:
                        fv = float(inst[primary_score_var])
                        if math.isfinite(fv):
                            p_val = fv
                    except Exception:
                        pass
                doc_topics[p_name] = p_val

        matched_keys = {}
        for tname, tweight in doc_topics.items():
            if not math.isfinite(tweight) or tweight <= 0:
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
            continue

        for tname, tweight in matched_keys.items():
            if tname.strip().lower() in ("datový šum", "datovy sum", "šum", "noise"):
                continue
            kw_map = topic_kw_map.get(tname, {})
            for token, count in token_counts.items():
                lookup = token if token in kw_map else (token.replace(" ", "_") if " " in token else "")
                if lookup and lookup in kw_map:
                    orig_w = kw_map[lookup]
                    topic_word_counts[tname][orig_w] += (count / doc_len) * tweight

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

def filter_unique_topics(topics, base_topics=None):
    if not topics:
        return []
    reference_topics = base_topics if base_topics else topics
    has_positive = any(
        kw.get("weight", 0.0) > 0
        for t in reference_topics
        for kw in t.get("keywords", [])
    )
    word_topic_count = {}
    for t in reference_topics:
        seen = set()
        for kw in t.get("keywords", []):
            if not has_positive or kw.get("weight", 0.0) > 0:
                w = str(kw.get("word", "")).strip().lower()
                if w and w not in seen:
                    seen.add(w)
                    word_topic_count[w] = word_topic_count.get(w, 0) + 1

    shared_words = {w for w, count in word_topic_count.items() if count > 1}

    filtered = []
    for t in topics:
        t_copy = t.copy()
        new_kws = [
            kw for kw in t.get("keywords", [])
            if str(kw.get("word", "")).strip().lower() not in shared_words
        ]
        t_copy["keywords"] = new_kws
        filtered.append(t_copy)
    return filtered

def _get_active_topics(matched_topics):
    if not matched_topics:
        return []
    return [
        t for t in matched_topics
        if any(kw.get("weight", 0) > 0 for kw in t.get("keywords", []))
    ]


def create_topic_keywords_table(matched_topics):
    topics = _get_active_topics(matched_topics)
    if not topics:
        return None

    data_rows = []
    meta_rows = []
    for t in topics:
        tname = str(t.get("name", "Unknown"))
        tid = str(t.get("id", ""))
        rank = 0
        for kw in t.get("keywords", []):
            word = str(kw.get("word", "")).strip()
            w = float(kw.get("weight", 0.0))
            if word and w > 0:
                rank += 1
                data_rows.append([round(w, 4), float(rank)])
                meta_rows.append([tname, tid, word])

    if not data_rows:
        return None

    domain = Domain(
        attributes=[ContinuousVariable("Weight"), ContinuousVariable("Rank")],
        metas=[StringVariable("Topic"), StringVariable("Topic_ID"), StringVariable("Word")],
    )
    X = np.array(data_rows, dtype=float)
    M = np.array(meta_rows, dtype=object)
    return Table.from_numpy(domain, X=X, metas=M)


def create_term_topic_matrix(matched_topics):
    topics = _get_active_topics(matched_topics)
    if not topics:
        return None

    word_totals = {}
    topic_columns = []
    seen_names = {}

    for t in topics:
        raw_name = str(t.get("name", "Unknown"))
        if raw_name in seen_names:
            seen_names[raw_name] += 1
            col_name = f"{raw_name} ({seen_names[raw_name]})"
        else:
            seen_names[raw_name] = 1
            col_name = raw_name

        weights = {}
        for kw in t.get("keywords", []):
            word = str(kw.get("word", "")).strip()
            w = float(kw.get("weight", 0.0))
            if word and w > 0:
                if word in weights:
                    weights[word] = max(weights[word], w)
                else:
                    weights[word] = w
        for word, w in weights.items():
            word_totals[word] = word_totals.get(word, 0.0) + w
        topic_columns.append((col_name, weights))

    if not word_totals:
        return None

    unique_words = sorted(word_totals.keys(), key=lambda w: (-word_totals[w], w))

    domain_attrs = [ContinuousVariable(col_name) for col_name, _ in topic_columns]
    domain_metas = [StringVariable("Word")]
    domain = Domain(attributes=domain_attrs, metas=domain_metas)

    n_rows = len(unique_words)
    n_cols = len(topic_columns)

    word_to_row = {word: idx for idx, word in enumerate(unique_words)}
    X = np.zeros((n_rows, n_cols), dtype=float)
    M = np.empty((n_rows, 1), dtype=object)

    for row_idx, word in enumerate(unique_words):
        M[row_idx, 0] = word

    for col_idx, (_, weights) in enumerate(topic_columns):
        for word, w in weights.items():
            row_idx = word_to_row.get(word)
            if row_idx is not None:
                X[row_idx, col_idx] = round(w, 4)

    return Table.from_numpy(domain, X=X, metas=M)


def create_topic_summary_table(matched_topics):
    topics = _get_active_topics(matched_topics)
    if not topics:
        return None

    data_rows = []
    meta_rows = []
    for t in topics:
        tname = str(t.get("name", "Unknown"))
        tid = str(t.get("id", ""))
        active_kws = [
            (str(kw.get("word", "")).strip(), float(kw.get("weight", 0.0)))
            for kw in t.get("keywords", [])
            if str(kw.get("word", "")).strip() and float(kw.get("weight", 0.0)) > 0
        ]
        if not active_kws:
            continue
        total_w = sum(w for _, w in active_kws)
        top_w = active_kws[0][1]
        top_words_str = ", ".join(w for w, _ in active_kws[:10])
        data_rows.append([float(len(active_kws)), round(total_w, 4), round(top_w, 4)])
        meta_rows.append([tname, tid, top_words_str])

    if not data_rows:
        return None

    domain = Domain(
        attributes=[
            ContinuousVariable("Active_Words"),
            ContinuousVariable("Total_Weight"),
            ContinuousVariable("Top_Word_Weight"),
        ],
        metas=[
            StringVariable("Topic"),
            StringVariable("Topic_ID"),
            StringVariable("Top_Words"),
        ],
    )
    X = np.array(data_rows, dtype=float)
    M = np.array(meta_rows, dtype=object)
    return Table.from_numpy(domain, X=X, metas=M)
