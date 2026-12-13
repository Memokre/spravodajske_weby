import json
import datetime
from collections import defaultdict
import numpy as np
from Orange.data import ContinuousVariable, TimeVariable
from Addons.Czech_journals.utils.corpus import safe_float, normalize_entity_type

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

def parse_corpus(corpus, is_stopped_cb=None):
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
    cd_var = next((v for v in all_vars if v.name == "configdata"), None)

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
        if is_stopped_cb and is_stopped_cb():
            return None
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
        if cd_var is not None:
            from Addons.Czech_journals.utils.corpus import read_configdata
            cd_data = read_configdata(inst, var=cd_var)
            cd_ner = cd_data.get("ner")
            if isinstance(cd_ner, dict):
                for c_type, items in cd_ner.items():
                    norm_t = normalize_entity_type(c_type)
                    detected_entity_types.add(norm_t)
                    if isinstance(items, list):
                        for item in items:
                            c_name = str(item).strip()
                            if c_name:
                                doc_ents[c_name] = norm_t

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
        if cd_var is not None:
            from Addons.Czech_journals.utils.corpus import read_configdata_section
            cd_sent = read_configdata_section(inst, "sentiment", var=cd_var)
            if isinstance(cd_sent, dict) and cd_sent:
                raw_sent_str = json.dumps(cd_sent, ensure_ascii=False)
                if "polarity" in cd_sent:
                    p_pol = cd_sent["polarity"]
                    if isinstance(p_pol, dict):
                        doc_sent["polarity"] = str(p_pol.get("label", ""))
                        doc_sent["polarity_score"] = safe_float(p_pol.get("score", 0.0))
                        doc_sent["polarity_probs"] = p_pol.get("probs", {})
                    else:
                        doc_sent["polarity"] = str(p_pol)
                if "emotion" in cd_sent:
                    p_emo = cd_sent["emotion"]
                    if isinstance(p_emo, dict):
                        doc_sent["emotion"] = str(p_emo.get("label", ""))
                        doc_sent["emotion_score"] = safe_float(p_emo.get("score", 0.0))
                        doc_sent["emotion_probs"] = p_emo.get("probs", {})
                    else:
                        doc_sent["emotion"] = str(p_emo)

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
