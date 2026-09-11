import json
import datetime
from collections import defaultdict
import numpy as np

from Orange.data import Table, Domain, ContinuousVariable, StringVariable, TimeVariable

def safe_float(val, default=0.0):
    if val is None:
        return default
    if isinstance(val, (int, float)):
        return float(val) if not np.isnan(val) else default
    s = str(val).strip()
    if not s or s in ("?", "nan", "None"):
        return default
    try:
        return float(s)
    except ValueError:
        return default

def format_date_val(raw):
    if raw is None:
        return ""
    s_raw = str(raw).strip()
    if s_raw in ("?", "nan", "None", ""):
        return ""

    val_num = None
    if isinstance(raw, (int, float)):
        val_num = float(raw)
    else:
        try:
            val_num = float(s_raw)
        except ValueError:
            pass

    if val_num is not None:
        if val_num > 1000000000000:
            val_num /= 1000.0
        if 100000000 < val_num < 4000000000:
            dt = datetime.datetime.fromtimestamp(val_num)
            return dt.strftime("%Y-%m-%d %H:%M")

    return s_raw

def normalize_entity_type(raw_type):
    t = str(raw_type).strip().upper()
    if "PER" in t:
        return "PER"
    if "ORG" in t:
        return "ORG"
    if "LOC" in t:
        return "LOC"
    if "MISC" in t:
        return "MISC"
    return t

def parse_corpus(corpus):
    domain = corpus.domain
    all_vars = list(domain.metas) + list(domain.attributes)
    if hasattr(domain, "class_vars") and domain.class_vars:
        all_vars.extend(list(domain.class_vars))

    string_vars = [v for v in all_vars if v.is_string]

    topic_vars = []
    entity_json_vars = []
    entity_col_vars = []
    sentiment_json_vars = []

    pol_var = next((v for v in all_vars if v.name == "Polarity"), None)
    pol_score_var = next((v for v in all_vars if v.name == "Polarity_Score"), None)
    emo_var = next((v for v in all_vars if v.name == "Emotion"), None)
    emo_score_var = next((v for v in all_vars if v.name == "Emotion_Score"), None)

    for v in string_vars:
        v_lower = v.name.lower()
        if v.name in ("NER_CONFIG", "ner_config", "NER_JSON_RAW", "ner_json_raw"):
            continue
        if "topic" in v_lower:
            topic_vars.append(v)
        elif "sentiment" in v_lower:
            sentiment_json_vars.append(v)
        elif "entit" in v_lower or v_lower.startswith("ner_"):
            if "json" in v_lower or v.name.endswith("_json"):
                entity_json_vars.append(v)
            else:
                entity_col_vars.append(v)

    if not topic_vars or not entity_json_vars or not sentiment_json_vars:
        sample_size = min(15, len(corpus))
        for v in string_vars:
            if v.name in ("NER_CONFIG", "ner_config", "NER_JSON_RAW", "ner_json_raw"):
                continue
            if v in topic_vars or v in entity_json_vars or v in entity_col_vars or v in sentiment_json_vars:
                continue
            for i in range(sample_size):
                raw = corpus[i][v]
                s = str(raw).strip() if raw is not None else ""
                if not s or s in ("nan", "?", "None"):
                    continue
                if (s.startswith("{") and s.endswith("}")) or (s.startswith("[") and s.endswith("]")):
                    try:
                        p = json.loads(s)
                        if isinstance(p, list) and p:
                            first = p[0]
                            if isinstance(first, dict):
                                has_name = any(k in first for k in ("name", "topic", "label"))
                                has_val = any(k in first for k in ("value", "score", "prob", "weight"))
                                if has_name and has_val:
                                    if v not in topic_vars:
                                        topic_vars.append(v)
                                    break
                                has_text = any(k in first for k in ("text", "name"))
                                has_type = any(k in first for k in ("type", "category", "label"))
                                if has_text and has_type:
                                    if v not in entity_json_vars:
                                        entity_json_vars.append(v)
                                    break
                            elif isinstance(first, (list, tuple)) and len(first) >= 2:
                                if v not in topic_vars:
                                    topic_vars.append(v)
                                break
                        elif isinstance(p, dict) and p:
                            if "polarity" in p or "emotion" in p:
                                if v not in sentiment_json_vars:
                                    sentiment_json_vars.append(v)
                                break
                            first_val = next(iter(p.values()))
                            if isinstance(first_val, list):
                                if v not in entity_json_vars:
                                    entity_json_vars.append(v)
                                break
                            elif isinstance(first_val, (int, float)):
                                if v not in topic_vars:
                                    topic_vars.append(v)
                                break
                    except Exception:
                        pass

    articles = []
    unique_entities = defaultdict(lambda: {"type": "MISC", "count": 0, "articles": set(), "topics": defaultdict(float)})
    unique_topics = defaultdict(lambda: {"count": 0, "probs": [], "articles": set(), "entities": defaultdict(int)})
    unique_sentiments = defaultdict(lambda: {"type": "POLARITY", "count": 0, "probs": [], "articles": set()})
    detected_entity_types = set()

    for i, inst in enumerate(corpus):
        doc_meta_dict = {}
        for v in all_vars:
            raw_val = inst[v]
            if isinstance(v, TimeVariable) or "date" in v.name.lower() or "time" in v.name.lower():
                doc_meta_dict[v.name] = format_date_val(raw_val)
            elif isinstance(v, ContinuousVariable):
                doc_meta_dict[v.name] = safe_float(raw_val, 0.0)
            else:
                doc_meta_dict[v.name] = str(raw_val) if raw_val is not None and str(raw_val) not in ("nan", "?", "None") else ""

        doc_ents = {}
        raw_ent_str = ""
        for v in entity_json_vars:
            raw = inst[v]
            s = str(raw).strip() if raw is not None else ""
            if s and s not in ("nan", "?", "None"):
                if not raw_ent_str:
                    raw_ent_str = s
                try:
                    p = json.loads(s)
                    if isinstance(p, dict):
                        for cat, items in p.items():
                            c_type = normalize_entity_type(cat)
                            detected_entity_types.add(c_type)
                            if isinstance(items, list):
                                for item in items:
                                    c_name = str(item).strip()
                                    if c_name:
                                        doc_ents[c_name] = c_type
                            elif isinstance(items, dict):
                                for item_k in items:
                                    c_name = str(item_k).strip()
                                    if c_name:
                                        doc_ents[c_name] = c_type
                    elif isinstance(p, list):
                        for item in p:
                            if isinstance(item, dict):
                                c_name = str(item.get("text", item.get("name", ""))).strip()
                                c_type = normalize_entity_type(item.get("type", item.get("category", item.get("label", "MISC"))))
                                detected_entity_types.add(c_type)
                                if c_name:
                                    doc_ents[c_name] = c_type
                except Exception:
                    pass

        for v in entity_col_vars:
            if v.name in ("NER_CONFIG", "ner_config", "NER_JSON_RAW", "ner_json_raw"):
                continue
            raw = inst[v]
            s = str(raw).strip() if raw is not None else ""
            if s and s not in ("nan", "?", "None"):
                col_name = v.name
                if col_name.lower().startswith("ner_"):
                    c_type = normalize_entity_type(col_name[4:])
                elif col_name.lower().startswith("entities_"):
                    c_type = normalize_entity_type(col_name[9:])
                else:
                    c_type = normalize_entity_type(col_name)
                detected_entity_types.add(c_type)
                for item in s.split(","):
                    c_name = item.strip()
                    if c_name and len(c_name) > 1:
                        if c_name not in doc_ents:
                            doc_ents[c_name] = c_type

        doc_topics = {}
        raw_top_str = ""
        for v in topic_vars:
            raw = inst[v]
            s = str(raw).strip() if raw is not None else ""
            if s and s not in ("nan", "?", "None"):
                if not raw_top_str:
                    raw_top_str = s
                try:
                    p = json.loads(s)
                    if isinstance(p, list):
                        for item in p:
                            if isinstance(item, dict):
                                t_name = str(item.get("name", item.get("topic", item.get("label", "")))).strip()
                                t_prob = safe_float(item.get("value", item.get("score", item.get("prob", item.get("weight", 0.0)))))
                                if t_name and t_prob > 0:
                                    doc_topics[t_name] = t_prob
                            elif isinstance(item, (list, tuple)) and len(item) >= 2:
                                t_name = str(item[0]).strip()
                                t_prob = safe_float(item[1])
                                if t_name and t_prob > 0:
                                    doc_topics[t_name] = t_prob
                    elif isinstance(p, dict):
                        for t_name, t_prob in p.items():
                            val_f = safe_float(t_prob)
                            if val_f > 0:
                                doc_topics[str(t_name).strip()] = val_f
                except Exception:
                    pass

        doc_sent = {
            "polarity": "",
            "polarity_score": 0.0,
            "polarity_probs": {},
            "emotion": "",
            "emotion_score": 0.0,
            "emotion_probs": {}
        }
        raw_sent_str = ""
        for v in sentiment_json_vars:
            raw = inst[v]
            s = str(raw).strip() if raw is not None else ""
            if s and s not in ("nan", "?", "None"):
                if not raw_sent_str:
                    raw_sent_str = s
                try:
                    p_sent = json.loads(s)
                    if isinstance(p_sent, dict):
                        if "polarity" in p_sent:
                            p_pol = p_sent["polarity"]
                            if isinstance(p_pol, dict):
                                doc_sent["polarity"] = str(p_pol.get("label", ""))
                                doc_sent["polarity_score"] = safe_float(p_pol.get("score", 0.0))
                                doc_sent["polarity_probs"] = p_pol.get("probs", {})
                            else:
                                doc_sent["polarity"] = str(p_pol)
                        if "emotion" in p_sent:
                            p_emo = p_sent["emotion"]
                            if isinstance(p_emo, dict):
                                doc_sent["emotion"] = str(p_emo.get("label", ""))
                                doc_sent["emotion_score"] = safe_float(p_emo.get("score", 0.0))
                                doc_sent["emotion_probs"] = p_emo.get("probs", {})
                            else:
                                doc_sent["emotion"] = str(p_emo)
                except Exception:
                    pass

        if pol_var and not doc_sent["polarity"]:
            val_p = inst[pol_var]
            doc_sent["polarity"] = str(val_p) if val_p is not None and str(val_p) not in ("nan", "?", "None") else ""
            if pol_score_var:
                doc_sent["polarity_score"] = safe_float(inst[pol_score_var], 0.0)

        if emo_var and not doc_sent["emotion"]:
            val_e = inst[emo_var]
            doc_sent["emotion"] = str(val_e) if val_e is not None and str(val_e) not in ("nan", "?", "None") else ""
            if emo_score_var:
                doc_sent["emotion_score"] = safe_float(inst[emo_score_var], 0.0)

        if not raw_sent_str and (doc_sent["polarity"] or doc_sent["emotion"]):
            raw_sent_str = json.dumps({
                "polarity": {"label": doc_sent["polarity"], "score": doc_sent["polarity_score"]},
                "emotion": {"label": doc_sent["emotion"], "score": doc_sent["emotion_score"]}
            }, ensure_ascii=False)

        if doc_sent["polarity"]:
            p_lbl = doc_sent["polarity"]
            unique_sentiments[p_lbl]["type"] = "POLARITY"
            unique_sentiments[p_lbl]["count"] += 1
            unique_sentiments[p_lbl]["probs"].append(doc_sent["polarity_score"])
            unique_sentiments[p_lbl]["articles"].add(i)

        if doc_sent["emotion"]:
            e_lbl = doc_sent["emotion"]
            unique_sentiments[e_lbl]["type"] = "EMOTION"
            unique_sentiments[e_lbl]["count"] += 1
            unique_sentiments[e_lbl]["probs"].append(doc_sent["emotion_score"])
            unique_sentiments[e_lbl]["articles"].add(i)

        if not raw_top_str and doc_topics:
            raw_top_str = json.dumps([{"name": k, "value": v} for k, v in doc_topics.items()], ensure_ascii=False)

        if not raw_ent_str and doc_ents:
            grouped_ents = defaultdict(list)
            for en, et in doc_ents.items():
                grouped_ents[et].append(en)
            raw_ent_str = json.dumps(grouped_ents, ensure_ascii=False)

        for e_name, e_type in doc_ents.items():
            unique_entities[e_name]["type"] = e_type
            unique_entities[e_name]["count"] += 1
            unique_entities[e_name]["articles"].add(i)
            for t_name, t_prob in doc_topics.items():
                unique_entities[e_name]["topics"][t_name] += t_prob

        for t_name, t_prob in doc_topics.items():
            unique_topics[t_name]["count"] += 1
            unique_topics[t_name]["probs"].append(t_prob)
            unique_topics[t_name]["articles"].add(i)
            for e_name in doc_ents:
                unique_topics[t_name]["entities"][e_name] += 1

        articles.append({
            "index": i,
            "meta": doc_meta_dict,
            "entities": doc_ents,
            "topics": doc_topics,
            "sentiment": doc_sent,
            "raw_topics_json": raw_top_str,
            "raw_entities_json": raw_ent_str,
            "raw_sentiment_json": raw_sent_str
        })

    return {
        "articles": articles,
        "unique_entities": unique_entities,
        "unique_topics": unique_topics,
        "unique_sentiments": unique_sentiments,
        "detected_entity_types": sorted(list(detected_entity_types)),
        "has_ner": len(unique_entities) > 0,
        "has_topics": len(unique_topics) > 0,
        "has_sentiment": len(unique_sentiments) > 0
    }

def filter_table_columns(table, selected_columns):
    if table is None or len(table) == 0 or not selected_columns:
        return None

    wanted = set(selected_columns)
    new_attrs = [v for v in table.domain.attributes if v.name in wanted]
    new_metas = [v for v in table.domain.metas if v.name in wanted]

    if not new_attrs and not new_metas:
        return None

    domain = Domain(new_attrs, metas=new_metas)
    attr_idx = [table.domain.attributes.index(v) for v in new_attrs]
    meta_idx = [table.domain.metas.index(v) for v in new_metas]

    new_X = table.X[:, attr_idx] if new_attrs and table.X.shape[1] > 0 else np.empty((len(table), 0))
    new_metas_arr = table.metas[:, meta_idx] if new_metas and table.metas.shape[1] > 0 else np.empty((len(table), 0), dtype=object)

    return Table.from_numpy(domain, X=new_X, metas=new_metas_arr)

def build_expanded_table(corpus, articles, selected_targets):
    rows_x = []
    rows_metas = []

    only_entities = bool(selected_targets) and all(t not in ("TOPICS", "ARTICLES", "SENTIMENT") for t in selected_targets)
    item_col_name = "Entity" if only_entities else "Item_Name"

    var_type = StringVariable("Record_Type")
    var_name = StringVariable(item_col_name)
    var_cat = StringVariable("Category")
    var_itype = StringVariable("Item_Type")
    var_score = ContinuousVariable("Score_Weight")
    var_raw_topics = StringVariable("Raw_Topics_JSON")
    var_raw_ents = StringVariable("Raw_Entities_JSON")
    var_raw_sent = StringVariable("Raw_Sentiment_JSON")

    corpus_meta_vars = []
    if corpus is not None and corpus.domain is not None:
        all_cv = list(corpus.domain.metas) + list(corpus.domain.attributes)
        for v in all_cv:
            if v.name not in ("Record_Type", item_col_name, "Category", "Item_Type", "Score_Weight", "Raw_Topics_JSON", "Raw_Entities_JSON", "Raw_Sentiment_JSON"):
                corpus_meta_vars.append(ContinuousVariable(v.name) if isinstance(v, ContinuousVariable) else StringVariable(v.name))

    core_metas = [var_type, var_name, var_cat, var_itype, var_raw_topics, var_raw_ents, var_raw_sent]
    doc_metas = [v for v in corpus_meta_vars if not isinstance(v, ContinuousVariable)]
    metas_list = core_metas + doc_metas

    core_attrs = [var_score]
    doc_attrs = [v for v in corpus_meta_vars if isinstance(v, ContinuousVariable)]
    attrs_list = core_attrs + doc_attrs

    domain = Domain(attrs_list, metas=metas_list)

    for art in articles:
        m_dict = art["meta"]
        doc_meta_vals = [m_dict.get(v.name, "") for v in doc_metas]
        doc_attr_vals = [safe_float(m_dict.get(v.name, 0.0)) for v in doc_attrs]
        raw_top = art.get("raw_topics_json", "")
        raw_ent = art.get("raw_entities_json", "")
        raw_sent = art.get("raw_sentiment_json", "")

        for e_name, e_type in art["entities"].items():
            if e_type in selected_targets:
                rows_x.append([1.0] + doc_attr_vals)
                rows_metas.append([f"Entity_{e_type}", e_name, "Entity", e_type, raw_top, raw_ent, raw_sent] + doc_meta_vals)

        if "TOPICS" in selected_targets:
            for t_name, t_prob in art["topics"].items():
                rows_x.append([float(t_prob)] + doc_attr_vals)
                rows_metas.append(["Topic", t_name, "Topic", "TOPIC", raw_top, raw_ent, raw_sent] + doc_meta_vals)

        if "SENTIMENT" in selected_targets:
            s_info = art.get("sentiment", {})
            if s_info.get("polarity"):
                rows_x.append([float(s_info.get("polarity_score", 0.0))] + doc_attr_vals)
                rows_metas.append(["Polarity", s_info["polarity"], "Sentiment", "POLARITY", raw_top, raw_ent, raw_sent] + doc_meta_vals)
            if s_info.get("emotion"):
                rows_x.append([float(s_info.get("emotion_score", 0.0))] + doc_attr_vals)
                rows_metas.append(["Emotion", s_info["emotion"], "Sentiment", "EMOTION", raw_top, raw_ent, raw_sent] + doc_meta_vals)

        if "ARTICLES" in selected_targets:
            art_title = str(m_dict.get("title", f"Article #{art['index'] + 1}"))
            rows_x.append([1.0] + doc_attr_vals)
            rows_metas.append(["Article", art_title, "Article", "ARTICLE", raw_top, raw_ent, raw_sent] + doc_meta_vals)

    if not rows_x:
        return None

    arr_x = np.array(rows_x, dtype=float)
    arr_metas = np.array(rows_metas, dtype=object)
    return Table.from_numpy(domain, X=arr_x, metas=arr_metas)

def build_catalog_table(unique_entities, unique_topics, unique_sentiments, selected_targets):
    rows_x = []
    rows_metas = []

    only_entities = bool(selected_targets) and all(t not in ("TOPICS", "ARTICLES", "SENTIMENT") for t in selected_targets)
    item_col_name = "Entity" if only_entities else "Item_Name"

    var_type = StringVariable("Record_Type")
    var_name = StringVariable(item_col_name)
    var_cat = StringVariable("Category")
    var_itype = StringVariable("Item_Type")
    var_top_assoc = StringVariable("Top_Associated")

    var_count = ContinuousVariable("Total_Mentions")
    var_art_count = ContinuousVariable("Article_Count")
    var_mean_prob = ContinuousVariable("Mean_Probability")
    var_max_prob = ContinuousVariable("Max_Probability")

    domain = Domain(
        [var_count, var_art_count, var_mean_prob, var_max_prob],
        metas=[var_type, var_name, var_cat, var_itype, var_top_assoc]
    )

    filtered_ents = [
        (name, data) for name, data in unique_entities.items()
        if data["type"] in selected_targets
    ]
    filtered_ents.sort(key=lambda x: x[1]["count"], reverse=True)

    for name, data in filtered_ents:
        top_topic = max(data["topics"].keys(), key=lambda k: data["topics"][k]) if data["topics"] else ""
        rows_x.append([float(data["count"]), float(len(data["articles"])), np.nan, np.nan])
        rows_metas.append([f"Entity_{data['type']}", name, "Entity", data["type"], top_topic])

    if "TOPICS" in selected_targets:
        sorted_topics = sorted(unique_topics.items(), key=lambda x: x[1]["count"], reverse=True)
        for name, data in sorted_topics:
            top_e = max(data["entities"].keys(), key=lambda k: data["entities"][k]) if data["entities"] else ""
            mean_p = float(np.mean(data["probs"])) if data["probs"] else 0.0
            max_p = float(np.max(data["probs"])) if data["probs"] else 0.0
            rows_x.append([float(data["count"]), float(len(data["articles"])), mean_p, max_p])
            rows_metas.append(["Topic", name, "Topic", "TOPIC", top_e])

    if "SENTIMENT" in selected_targets and unique_sentiments:
        sorted_sents = sorted(unique_sentiments.items(), key=lambda x: x[1]["count"], reverse=True)
        for name, data in sorted_sents:
            mean_p = float(np.mean(data["probs"])) if data["probs"] else 0.0
            max_p = float(np.max(data["probs"])) if data["probs"] else 0.0
            rows_x.append([float(data["count"]), float(len(data["articles"])), mean_p, max_p])
            rows_metas.append([f"Sentiment_{data['type']}", name, "Sentiment", data["type"], ""])

    if not rows_x:
        return None

    arr_x = np.array(rows_x, dtype=float)
    arr_metas = np.array(rows_metas, dtype=object)
    return Table.from_numpy(domain, X=arr_x, metas=arr_metas)

def build_wide_table(corpus, articles, unique_topics, unique_sentiments, selected_targets, index_key="Auto / URL"):
    topic_names = sorted(unique_topics.keys())
    entity_targets = [t for t in selected_targets if t not in ("TOPICS", "ARTICLES", "SENTIMENT")]

    all_source_vars = []
    if corpus is not None and corpus.domain is not None:
        all_source_vars = list(corpus.domain.metas) + list(corpus.domain.attributes)

    primary_index_var = None
    if index_key and index_key != "Auto / URL":
        primary_index_var = next((v for v in all_source_vars if v.name == index_key), None)

    if not primary_index_var:
        for cand in ("url", "URL", "link", "id", "title"):
            v_cand = next((v for v in all_source_vars if v.name == cand), None)
            if v_cand:
                primary_index_var = v_cand
                break

    if not primary_index_var:
        primary_index_var = ContinuousVariable("Article_Index")

    attrs = []
    metas = []
    seen_names = set()

    def add_attr(var):
        if var.name not in seen_names:
            seen_names.add(var.name)
            attrs.append(var)

    def add_meta(var):
        if var.name not in seen_names:
            seen_names.add(var.name)
            metas.append(var)

    if isinstance(primary_index_var, ContinuousVariable):
        add_attr(primary_index_var)
    else:
        add_meta(StringVariable(primary_index_var.name))

    title_var = next((v for v in all_source_vars if v.name in ("title", "Title") and v.name != primary_index_var.name), None)
    if title_var:
        add_meta(StringVariable(title_var.name))

    if "TOPICS" in selected_targets:
        for t_name in topic_names:
            add_attr(ContinuousVariable(t_name))
        add_attr(ContinuousVariable("Primary_Topic_Score"))
        add_meta(StringVariable("Primary_Topic"))
        add_meta(StringVariable("Raw_Topics_JSON"))

    if entity_targets:
        for cat in entity_targets:
            add_meta(StringVariable(f"Entities_{cat}"))
            add_attr(ContinuousVariable(f"Count_{cat}"))
            add_meta(StringVariable(f"Top_{cat}"))
        add_attr(ContinuousVariable("Total_Entities"))
        add_meta(StringVariable("Raw_Entities_JSON"))

    if "SENTIMENT" in selected_targets:
        add_meta(StringVariable("Polarity"))
        add_attr(ContinuousVariable("Polarity_Score"))
        add_attr(ContinuousVariable("P_positive"))
        add_attr(ContinuousVariable("P_neutral"))
        add_attr(ContinuousVariable("P_negative"))
        add_meta(StringVariable("Emotion"))
        add_attr(ContinuousVariable("Emotion_Score"))
        for emo_name in ["joy", "sadness", "anger", "fear", "disgust", "neutral_emotion"]:
            add_attr(ContinuousVariable(f"P_{emo_name}"))
        add_meta(StringVariable("Raw_Sentiment_JSON"))

    extra_doc_attrs = []
    extra_doc_metas = []
    if corpus is not None and corpus.domain is not None:
        for v in all_source_vars:
            if v.name not in seen_names:
                if isinstance(v, ContinuousVariable):
                    add_attr(ContinuousVariable(v.name))
                    extra_doc_attrs.append(v.name)
                else:
                    add_meta(StringVariable(v.name))
                    extra_doc_metas.append(v.name)

    domain = Domain(attrs, metas=metas)

    rows_x = []
    rows_metas = []

    for art in articles:
        m_dict = art["meta"]
        row_x = []
        row_m = []

        if isinstance(primary_index_var, ContinuousVariable):
            if primary_index_var.name == "Article_Index":
                row_x.append(float(art["index"]))
            else:
                row_x.append(safe_float(m_dict.get(primary_index_var.name, 0.0)))
        else:
            row_m.append(str(m_dict.get(primary_index_var.name, f"Article #{art['index'] + 1}")))

        if title_var:
            row_m.append(str(m_dict.get(title_var.name, "")))

        if "TOPICS" in selected_targets:
            for t_name in topic_names:
                row_x.append(float(art["topics"].get(t_name, 0.0)))
            if art["topics"]:
                prim_top = max(art["topics"].keys(), key=lambda k: art["topics"][k])
                prim_score = float(art["topics"][prim_top])
            else:
                prim_top = ""
                prim_score = 0.0
            row_x.append(prim_score)
            row_m.append(prim_top)
            row_m.append(art.get("raw_topics_json", ""))

        if entity_targets:
            for cat in entity_targets:
                cat_ents = [name for name, t in art["entities"].items() if t == cat]
                row_m.append(", ".join(cat_ents))
                row_x.append(float(len(cat_ents)))
                row_m.append(cat_ents[0] if cat_ents else "")
            row_x.append(float(len(art["entities"])))
            row_m.append(art.get("raw_entities_json", ""))

        if "SENTIMENT" in selected_targets:
            s_info = art.get("sentiment", {})
            pol_probs = s_info.get("polarity_probs", {})
            emo_probs = s_info.get("emotion_probs", {})
            row_m.append(str(s_info.get("polarity", "")))
            row_x.append(float(s_info.get("polarity_score", 0.0)))
            row_x.append(float(pol_probs.get("positive", 0.0)))
            row_x.append(float(pol_probs.get("neutral", 0.0)))
            row_x.append(float(pol_probs.get("negative", 0.0)))
            row_m.append(str(s_info.get("emotion", "")))
            row_x.append(float(s_info.get("emotion_score", 0.0)))
            for emo_name in ["joy", "sadness", "anger", "fear", "disgust", "neutral_emotion"]:
                key = "neutral" if emo_name == "neutral_emotion" else emo_name
                row_x.append(float(emo_probs.get(key, emo_probs.get(emo_name, 0.0))))
            row_m.append(art.get("raw_sentiment_json", ""))

        for v_name in extra_doc_attrs:
            row_x.append(safe_float(m_dict.get(v_name, 0.0)))

        for v_name in extra_doc_metas:
            row_m.append(str(m_dict.get(v_name, "")))

        rows_x.append(row_x)
        rows_metas.append(row_m)

    if not rows_x:
        return None

    arr_x = np.array(rows_x, dtype=float)
    arr_metas = np.array(rows_metas, dtype=object)
    return Table.from_numpy(domain, X=arr_x, metas=arr_metas)
