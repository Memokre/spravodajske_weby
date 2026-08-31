import json
import math
from collections import defaultdict
import numpy as np

def extract_corpus_data(corpus, probability_threshold=0.1, max_entities=250, min_entity_freq=1):
    if corpus is None or len(corpus) == 0:
        return {"topics": [], "entities": [], "articles": [], "linksRaw": [], "linksPmi": []}

    domain = corpus.domain
    meta_names = [m.name for m in domain.metas]

    topic_idx = -1
    for name in ["TOPICS", "topics_json", "topics"]:
        if name in meta_names:
            topic_idx = meta_names.index(name)
            break

    per_idx = meta_names.index("NER_PER") if "NER_PER" in meta_names else (meta_names.index("entities_person") if "entities_person" in meta_names else -1)
    org_idx = meta_names.index("NER_ORG") if "NER_ORG" in meta_names else (meta_names.index("entities_org") if "entities_org" in meta_names else -1)
    loc_idx = meta_names.index("NER_LOC") if "NER_LOC" in meta_names else (meta_names.index("entities_loc") if "entities_loc" in meta_names else -1)
    misc_idx = meta_names.index("NER_MISC") if "NER_MISC" in meta_names else (meta_names.index("entities_misc") if "entities_misc" in meta_names else -1)
    ent_json_idx = meta_names.index("entities_json") if "entities_json" in meta_names else -1

    title_idx = meta_names.index("title") if "title" in meta_names else -1
    date_idx = meta_names.index("date") if "date" in meta_names else (meta_names.index("datetime") if "datetime" in meta_names else -1)
    source_idx = meta_names.index("source") if "source" in meta_names else (meta_names.index("journal") if "journal" in meta_names else -1)
    content_idx = meta_names.index("full_content") if "full_content" in meta_names else (meta_names.index("content") if "content" in meta_names else (meta_names.index("text") if "text" in meta_names else -1))

    if topic_idx == -1:
        return {"topics": [], "entities": [], "articles": [], "linksRaw": [], "linksPmi": []}

    topic_counts = defaultdict(float)
    topic_doc_counts = defaultdict(int)
    entity_counts = defaultdict(int)
    entity_types = {}
    entity_topic_weights = defaultdict(lambda: defaultdict(float))
    entity_topic_doc_counts = defaultdict(lambda: defaultdict(int))
    doc_records = []

    total_articles = len(corpus)

    for i, inst in enumerate(corpus):
        t_val = inst.metas[topic_idx]
        if not t_val or str(t_val) == "nan" or str(t_val) == "":
            continue

        try:
            parsed_topics = json.loads(str(t_val))
        except Exception:
            continue

        doc_topics = {}
        if isinstance(parsed_topics, list):
            for t_dict in parsed_topics:
                t_name = t_dict.get("name", "")
                t_prob = float(t_dict.get("value", 0.0))
                if t_name and t_prob >= probability_threshold:
                    doc_topics[t_name] = t_prob
        elif isinstance(parsed_topics, dict):
            for t_name, t_prob in parsed_topics.items():
                prob_float = float(t_prob)
                if prob_float >= probability_threshold:
                    doc_topics[t_name] = prob_float

        if not doc_topics:
            continue

        for t_name, t_prob in doc_topics.items():
            topic_counts[t_name] += t_prob
            topic_doc_counts[t_name] += 1

        doc_entities = {}

        if ent_json_idx >= 0:
            e_val = inst.metas[ent_json_idx]
            if e_val and str(e_val) != "nan":
                try:
                    p_ents = json.loads(str(e_val))
                    if isinstance(p_ents, dict):
                        for cat, items in p_ents.items():
                            ctype = "PER" if "PER" in cat.upper() else ("ORG" if "ORG" in cat.upper() else ("LOC" if "LOC" in cat.upper() else "MISC"))
                            for item_name in items:
                                c_name = item_name.strip()
                                if c_name:
                                    doc_entities[c_name] = ctype
                except Exception:
                    pass

        def parse_comma_separated(col_idx, ent_type):
            if col_idx >= 0:
                val = inst.metas[col_idx]
                if val and str(val) != "nan" and str(val) != "":
                    for name_item in str(val).split(","):
                        c_name = name_item.strip()
                        if c_name and len(c_name) > 1:
                            doc_entities[c_name] = ent_type

        parse_comma_separated(per_idx, "PER")
        parse_comma_separated(org_idx, "ORG")
        parse_comma_separated(loc_idx, "LOC")
        parse_comma_separated(misc_idx, "MISC")

        for e_name, e_type in doc_entities.items():
            entity_counts[e_name] += 1
            entity_types[e_name] = e_type
            for t_name, t_prob in doc_topics.items():
                entity_topic_weights[e_name][t_name] += t_prob
                entity_topic_doc_counts[e_name][t_name] += 1

        title_val = str(inst.metas[title_idx]) if title_idx >= 0 and inst.metas[title_idx] and str(inst.metas[title_idx]) != "nan" else f"Article #{i + 1}"
        date_val = str(inst.metas[date_idx]) if date_idx >= 0 and inst.metas[date_idx] and str(inst.metas[date_idx]) != "nan" else ""
        source_val = str(inst.metas[source_idx]) if source_idx >= 0 and inst.metas[source_idx] and str(inst.metas[source_idx]) != "nan" else ""
        content_val = str(inst.metas[content_idx]) if content_idx >= 0 and inst.metas[content_idx] and str(inst.metas[content_idx]) != "nan" else ""

        snippet_val = content_val[:220] + "..." if len(content_val) > 220 else content_val
        primary_topic = max(doc_topics.keys(), key=lambda k: doc_topics[k]) if doc_topics else ""

        doc_records.append({
            "id": f"art-{i}",
            "corpus_index": i,
            "title": title_val,
            "date": date_val,
            "source": source_val,
            "snippet": snippet_val,
            "primaryTopic": primary_topic,
            "topics": list(doc_topics.keys()),
            "entities": list(doc_entities.keys())
        })

    topic_palette = [
        "#f97316", "#06b6d4", "#8b5cf6", "#ec4899", "#10b981",
        "#3b82f6", "#eab308", "#6366f1", "#14b8a6", "#f43f5e",
        "#84cc16", "#a855f7", "#d97706", "#0284c7", "#059669"
    ]

    sorted_topics = sorted(topic_counts.keys(), key=lambda t: topic_counts[t], reverse=True)
    topics_list = []
    for idx, t_name in enumerate(sorted_topics):
        topics_list.append({
            "id": f"T{idx + 1}",
            "label": t_name,
            "name": t_name,
            "color": topic_palette[idx % len(topic_palette)],
            "docCount": topic_doc_counts[t_name],
            "totalWeight": round(topic_counts[t_name], 2)
        })

    topic_name_to_id = {t["name"]: t["id"] for t in topics_list}

    sorted_entity_names = sorted(entity_counts.keys(), key=lambda k: entity_counts[k], reverse=True)
    top_entity_names = [name for name in sorted_entity_names if entity_counts[name] >= min_entity_freq][:max_entities]
    top_entity_set = set(top_entity_names)

    entities_list = []
    for idx, e_name in enumerate(top_entity_names):
        etype = entity_types.get(e_name, "MISC")
        count = entity_counts[e_name]
        t_scores = {}
        for t_name, w in entity_topic_weights[e_name].items():
            t_id = topic_name_to_id.get(t_name)
            if t_id:
                t_scores[t_id] = round(w / float(count), 3)

        entities_list.append({
            "id": f"ent-{idx + 1}",
            "name": e_name,
            "type": etype,
            "freq": count,
            "topics": t_scores
        })

    links_raw = []
    links_pmi = []

    for ent in entities_list:
        e_name = ent["name"]
        e_freq = ent["freq"]
        p_e = e_freq / float(total_articles)

        for top in topics_list:
            t_name = top["name"]
            t_id = top["id"]
            cooccur_count = entity_topic_doc_counts[e_name][t_name]
            w_sum = entity_topic_weights[e_name][t_name]

            if cooccur_count > 0:
                raw_norm = round(w_sum / float(e_freq), 3)
                links_raw.append({
                    "source": ent["id"],
                    "target": t_id,
                    "weight": raw_norm,
                    "cooccur": cooccur_count,
                    "entityName": e_name,
                    "topicLabel": t_name,
                    "entityType": ent["type"]
                })

                p_t = top["docCount"] / float(total_articles)
                p_et = cooccur_count / float(total_articles)
                pmi = math.log2(p_et / (p_e * p_t)) if p_et > 0 and p_e > 0 and p_t > 0 else 0.0
                norm_pmi = max(0.0, min(1.0, (pmi + 2.0) / 6.0))
                links_pmi.append({
                    "source": ent["id"],
                    "target": t_id,
                    "weight": round(norm_pmi, 3),
                    "pmi": round(pmi, 2),
                    "cooccur": cooccur_count,
                    "entityName": e_name,
                    "topicLabel": t_name,
                    "entityType": ent["type"]
                })

    filtered_articles = []
    for doc in doc_records:
        matched_ents = [e for e in doc["entities"] if e in top_entity_set]
        if matched_ents:
            doc["entities"] = matched_ents
            filtered_articles.append(doc)
        if len(filtered_articles) >= 400:
            break

    return {
        "topics": topics_list,
        "entities": entities_list,
        "articles": filtered_articles,
        "linksRaw": links_raw,
        "linksPmi": links_pmi,
        "totalArticles": total_articles
    }
