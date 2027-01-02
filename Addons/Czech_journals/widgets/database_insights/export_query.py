ALL_STANZA_POS = ["NOUN", "PROPN", "VERB", "ADJ", "ADV", "NUM", "OTHER"]
ALL_MODEL_TASKS = ["STANZA", "NER", "TOPIC", "EMOTION", "POLARITY", "ENTITY_SENTIMENT", "INSIGHTS", "THEMES"]


def build_stanza_export_query(selected_pos, selected_word_types, sort_mode):
    where_clauses = []
    params = []

    if len(selected_pos) < len(ALL_STANZA_POS):
        standard_tags = [p for p in selected_pos if p != "OTHER"]
        has_other = "OTHER" in selected_pos
        known_pos_str = "'NOUN', 'PROPN', 'VERB', 'ADJ', 'ADV', 'NUM'"

        pos_conditions = []
        if standard_tags:
            placeholders = ", ".join(["?"] * len(standard_tags))
            pos_conditions.append(f"pos_tag IN ({placeholders})")
            params.extend(standard_tags)
        if has_other:
            pos_conditions.append(f"pos_tag NOT IN ({known_pos_str})")

        if pos_conditions:
            where_clauses.append("(" + " OR ".join(pos_conditions) + ")")

    if len(selected_word_types) == 1:
        if "single" in selected_word_types:
            where_clauses.append("raw_text NOT LIKE '% %'")
        elif "multi" in selected_word_types:
            where_clauses.append("raw_text LIKE '% %'")

    where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""

    sort_sql_map = {
        0: "ORDER BY last_accessed DESC",
        1: "ORDER BY last_accessed ASC",
        2: "ORDER BY raw_text ASC",
        3: "ORDER BY lemma_text ASC",
    }
    order_sql = sort_sql_map.get(sort_mode, "ORDER BY last_accessed DESC")
    return where_sql, params, order_sql


def build_model_export_query(selected_tasks, sort_mode):
    where_clauses = []
    params = []
    if len(selected_tasks) < len(ALL_MODEL_TASKS):
        placeholders = ", ".join(["?"] * len(selected_tasks))
        where_clauses.append(f"task_type IN ({placeholders})")
        params.extend(selected_tasks)

    where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""
    order_sql = "ORDER BY last_accessed DESC" if sort_mode == 0 else "ORDER BY last_accessed ASC"
    return where_sql, params, order_sql
