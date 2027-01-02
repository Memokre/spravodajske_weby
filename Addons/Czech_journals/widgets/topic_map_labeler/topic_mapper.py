import json
import numpy as np
from Orange.data import StringVariable, ContinuousVariable, Domain, Table


def map_topics_to_labels(filtered_topics, topic_map, topic_map_mode, model_name, ignore_noise, include_sidetopics):
    if not filtered_topics:
        return "", 0.0, "[]"

    aggregated = {}
    for t_id, prob in filtered_topics:
        t_id_str = str(t_id)
        t_spread = {}

        if model_name == "PAM" and topic_map_mode == 1:
            super_key = f"SuperTopic_{t_id}"
            if super_key in topic_map:
                t_spread = topic_map[super_key]
            elif t_id_str in topic_map:
                t_spread = topic_map[t_id_str]
        else:
            t_key = f"Topic_{t_id}"
            if t_key in topic_map:
                if topic_map_mode == 0:
                    t_spread = topic_map[t_key].get("narrow", {})
                elif topic_map_mode == 1:
                    t_spread = topic_map[t_key].get("general", {})
            elif f"SuperTopic_{t_id}" in topic_map:
                t_spread = topic_map[f"SuperTopic_{t_id}"]
            elif t_id_str in topic_map:
                t_spread = topic_map[t_id_str]

        if not t_spread:
            aggregated[f"Topic {t_id}"] = aggregated.get(f"Topic {t_id}", 0) + prob
        else:
            for label, weight in t_spread.items():
                if ignore_noise and label.strip().lower() in ("datový šum", "datovy sum", "šum", "noise"):
                    continue
                aggregated[label] = aggregated.get(label, 0) + (prob * float(weight))

    raw_labels = [{"name": k, "value": float(v)} for k, v in aggregated.items() if v > 0]
    total_weight = sum(item["value"] for item in raw_labels)

    final_labels = []
    if total_weight > 0:
        for item in raw_labels:
            norm_val = round(item["value"] / total_weight, 4)
            if norm_val > 0:
                final_labels.append({"name": item["name"], "value": norm_val})

    final_labels.sort(key=lambda x: x["value"], reverse=True)

    primary_name = final_labels[0]["name"] if final_labels else ""
    primary_score = final_labels[0]["value"] if final_labels else 0.0

    if include_sidetopics:
        topics_json = json.dumps(final_labels, ensure_ascii=False)
    else:
        single_label = [{"name": primary_name, "value": 1.0}] if final_labels else []
        topics_json = json.dumps(single_label, ensure_ascii=False)

    return primary_name, primary_score, topics_json


def build_topic_labels_table(new_corpus):
    meta_names = [m.name for m in new_corpus.domain.metas]
    url_idx = meta_names.index("url") if "url" in meta_names else -1
    topics_idx = meta_names.index("TOPICS") if "TOPICS" in meta_names else -1

    all_parsed = []
    topic_names = []
    N = len(new_corpus)

    for i in range(N):
        raw_json = str(new_corpus.metas[i, topics_idx]) if topics_idx >= 0 else "[]"
        try:
            parsed = json.loads(raw_json)
        except Exception:
            parsed = []
        if not isinstance(parsed, list):
            parsed = []
        all_parsed.append(parsed)
        for item in parsed:
            if isinstance(item, dict):
                t_name = item.get("name")
                if t_name and t_name not in topic_names:
                    topic_names.append(t_name)

    topic_names.sort()
    topic_vars = [ContinuousVariable(t) for t in topic_names]
    var_url = StringVariable("url")
    table_domain = Domain(attributes=topic_vars, metas=[var_url])

    X = np.zeros((N, len(topic_vars)), dtype=float)
    M = np.empty((N, 1), dtype=object)

    topic_idx_map = {name: idx for idx, name in enumerate(topic_names)}

    for i in range(N):
        M[i, 0] = str(new_corpus.metas[i, url_idx]) if url_idx >= 0 else ""
        for item in all_parsed[i]:
            if isinstance(item, dict):
                t_name = item.get("name")
                t_val = item.get("value", 0.0)
                if t_name in topic_idx_map:
                    X[i, topic_idx_map[t_name]] = float(t_val)

    if X.shape[1] > 0 and N > 0:
        non_empty_indices = [col_idx for col_idx in range(X.shape[1]) if np.any(X[:, col_idx] > 0)]
        if len(non_empty_indices) < X.shape[1]:
            topic_vars = [topic_vars[idx] for idx in non_empty_indices]
            X = X[:, non_empty_indices] if non_empty_indices else np.empty((N, 0), dtype=float)
            table_domain = Domain(attributes=topic_vars, metas=[var_url])

    return Table.from_numpy(table_domain, X=X, metas=M)

