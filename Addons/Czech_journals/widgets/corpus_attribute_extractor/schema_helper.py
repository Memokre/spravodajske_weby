from Orange.data import ContinuousVariable, TimeVariable

def get_available_targets(parsed_data):
    targets = []
    if parsed_data:
        detected = parsed_data.get("detected_entity_types", [])
        for cat in detected:
            targets.append((cat, f"{cat} (Entities)", "S"))
        if parsed_data.get("has_topics"):
            targets.append(("TOPICS", "TOPICS (Topic Probabilities)", "C"))
        if parsed_data.get("has_sentiment"):
            targets.append(("SENTIMENT", "SENTIMENT (Polarity & Emotion)", "C"))
        targets.append(("ARTICLES", "ARTICLES (Document Rows)", "S"))
    else:
        targets = [
            ("PER", "PER (Persons)", "S"),
            ("ORG", "ORG (Organizations)", "S"),
            ("LOC", "LOC (Locations)", "S"),
            ("MISC", "MISC (Miscellaneous)", "S"),
            ("TOPICS", "TOPICS (Topic Probabilities)", "C"),
            ("SENTIMENT", "SENTIMENT (Polarity & Emotion)", "C"),
            ("ARTICLES", "ARTICLES (Document Rows)", "S")
        ]
    return targets

def get_all_available_columns(granularity_mode, selected_targets, parsed_data, corpus, index_key="Auto / URL"):
    cols = []
    if not selected_targets:
        return cols

    entity_targets = [t for t in selected_targets if t not in ("TOPICS", "ARTICLES", "SENTIMENT")]
    only_entities = bool(selected_targets) and all(t not in ("TOPICS", "ARTICLES", "SENTIMENT") for t in selected_targets)
    item_col_name = "Entity" if only_entities else "Item_Name"

    if granularity_mode == 0:
        cols.append(("Record_Type", "S", "Core"))
        cols.append((item_col_name, "S", "Target"))
        cols.append(("Category", "S", "Target"))
        cols.append(("Item_Type", "S", "Target"))
        cols.append(("Score_Weight", "N", "Target"))
        if "TOPICS" in selected_targets:
            cols.append(("Raw_Topics_JSON", "S", "Topic Model"))
        if entity_targets:
            cols.append(("Raw_Entities_JSON", "S", "NER"))
        if "SENTIMENT" in selected_targets:
            cols.append(("Raw_Sentiment_JSON", "S", "Sentiment"))
        if corpus is not None and corpus.domain is not None:
            all_cv = list(corpus.domain.metas) + list(corpus.domain.attributes)
            existing = set(c[0] for c in cols)
            for v in all_cv:
                if v.name not in existing:
                    type_c = "N" if isinstance(v, ContinuousVariable) else ("T" if isinstance(v, TimeVariable) else "S")
                    cols.append((v.name, type_c, "Doc Meta"))
    elif granularity_mode == 1:
        cols.append(("Record_Type", "S", "Core"))
        cols.append((item_col_name, "S", "Target"))
        cols.append(("Category", "S", "Target"))
        cols.append(("Item_Type", "S", "Target"))
        cols.append(("Top_Associated", "S", "Target"))
        cols.append(("Total_Mentions", "N", "Agg"))
        cols.append(("Article_Count", "N", "Agg"))
        if "TOPICS" in selected_targets or "SENTIMENT" in selected_targets:
            cols.append(("Mean_Probability", "N", "Agg"))
            cols.append(("Max_Probability", "N", "Agg"))
    else:
        all_source_names = [v.name for v in (list(corpus.domain.metas) + list(corpus.domain.attributes))] if corpus is not None and corpus.domain is not None else []
        primary_index_col = None
        if index_key and index_key != "Auto / URL" and index_key in all_source_names:
            primary_index_col = index_key
        else:
            for cand in ("url", "URL", "link", "id", "title"):
                if cand in all_source_names:
                    primary_index_col = cand
                    break

        if primary_index_col:
            cols.append((primary_index_col, "S", "Index"))
        else:
            cols.append(("Article_Index", "N", "Core"))

        if "title" in all_source_names and primary_index_col != "title":
            cols.append(("title", "S", "Doc Meta"))

        if "TOPICS" in selected_targets:
            if parsed_data:
                for t_name in sorted(parsed_data["unique_topics"].keys()):
                    cols.append((t_name, "N", "Topic Model"))
            cols.append(("Primary_Topic_Score", "N", "Topic Model"))
            cols.append(("Primary_Topic", "S", "Topic Model"))
            cols.append(("Raw_Topics_JSON", "S", "Topic Model"))

        if entity_targets:
            for cat in entity_targets:
                cols.append((f"Entities_{cat}", "S", "NER"))
                cols.append((f"Count_{cat}", "N", "NER"))
                cols.append((f"Top_{cat}", "S", "NER"))
            cols.append(("Total_Entities", "N", "NER"))
            cols.append(("Raw_Entities_JSON", "S", "NER"))

        if "SENTIMENT" in selected_targets:
            cols.append(("Polarity", "S", "Sentiment"))
            cols.append(("Polarity_Score", "N", "Sentiment"))
            cols.append(("P_positive", "N", "Sentiment"))
            cols.append(("P_neutral", "N", "Sentiment"))
            cols.append(("P_negative", "N", "Sentiment"))
            cols.append(("Emotion", "S", "Sentiment"))
            cols.append(("Emotion_Score", "N", "Sentiment"))
            for emo_name in ["joy", "sadness", "anger", "fear", "disgust", "neutral_emotion"]:
                cols.append((f"P_{emo_name}", "N", "Sentiment"))
            cols.append(("Raw_Sentiment_JSON", "S", "Sentiment"))

        if corpus is not None and corpus.domain is not None:
            all_cv = list(corpus.domain.metas) + list(corpus.domain.attributes)
            existing = set(c[0] for c in cols)
            for v in all_cv:
                if v.name not in existing:
                    type_c = "N" if isinstance(v, ContinuousVariable) else ("T" if isinstance(v, TimeVariable) else "S")
                    cols.append((v.name, type_c, "Doc Meta"))

    return cols
