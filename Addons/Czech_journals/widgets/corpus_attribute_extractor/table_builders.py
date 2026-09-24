import numpy as np
from Orange.data import Table, Domain, ContinuousVariable, StringVariable
from .parser import safe_float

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

def build_expanded_table(corpus, articles, selected_targets, is_stopped_cb=None):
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
        if is_stopped_cb and is_stopped_cb():
            return None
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

def build_catalog_table(unique_entities, unique_topics, unique_sentiments, selected_targets, is_stopped_cb=None):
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

def build_wide_table(corpus, articles, unique_topics, unique_sentiments, selected_targets, index_key="Auto / URL", is_stopped_cb=None):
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
