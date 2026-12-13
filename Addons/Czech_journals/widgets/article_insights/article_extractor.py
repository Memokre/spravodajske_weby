import json
from Addons.Czech_journals.utils.corpus import read_configdata_section
from .schema_detector import safe_float, normalize_entity_type, infer_category_from_url


def _extract_entities(schema, row):
    entities = {"PER": [], "ORG": [], "LOC": [], "MISC": []}
    all_entity_items = []

    p = None
    if getattr(schema, "configdata_var", None):
        cd_ner = read_configdata_section(row, "ner", var=schema.configdata_var)
        if isinstance(cd_ner, (dict, list)):
            p = cd_ner
    if p is None and schema.ner_json_var:
        ner_raw = schema.get_raw_value(row, schema.ner_json_var)
        if ner_raw:
            try:
                p = json.loads(str(ner_raw))
            except Exception:
                p = None
    if p is not None:
        if isinstance(p, dict):
            for c_type, items in p.items():
                norm_t = normalize_entity_type(c_type)
                if norm_t not in entities:
                    entities[norm_t] = []
                if isinstance(items, list):
                    for item in items:
                        s_item = str(item).strip()
                        if s_item and s_item not in entities[norm_t]:
                            entities[norm_t].append(s_item)
                            all_entity_items.append({"name": s_item, "type": norm_t})
        elif isinstance(p, list):
            for item in p:
                if isinstance(item, dict):
                    s_name = str(item.get("text", item.get("name", ""))).strip()
                    s_type = normalize_entity_type(item.get("type", item.get("category", "MISC")))
                    if s_type not in entities:
                        entities[s_type] = []
                    if s_name and s_name not in entities[s_type]:
                        entities[s_type].append(s_name)
                        all_entity_items.append({"name": s_name, "type": s_type})

    for cat_key, col_var in [
        ("PER", schema.ner_per_var),
        ("ORG", schema.ner_org_var),
        ("LOC", schema.ner_loc_var),
        ("MISC", schema.ner_misc_var),
    ]:
        if col_var:
            val = schema.get_raw_value(row, col_var)
            if val:
                for item in str(val).split(","):
                    s_name = item.strip()
                    if s_name and s_name not in entities[cat_key]:
                        entities[cat_key].append(s_name)
                        all_entity_items.append({"name": s_name, "type": cat_key})

    return entities, all_entity_items


def _extract_sentiment(schema, row):
    sentiment = {
        "polarity": "",
        "polarity_score": 0.0,
        "polarity_probs": {},
        "emotion": "",
        "emotion_score": 0.0,
        "emotion_probs": {},
    }
    p_sent = None
    if getattr(schema, "configdata_var", None):
        cd_sent = read_configdata_section(row, "sentiment", var=schema.configdata_var)
        if isinstance(cd_sent, dict):
            p_sent = cd_sent
    if p_sent is None and schema.sentiment_json_var:
        s_raw = schema.get_raw_value(row, schema.sentiment_json_var)
        if s_raw:
            try:
                p_sent = json.loads(str(s_raw))
            except Exception:
                p_sent = None
    if isinstance(p_sent, dict):
        pol = p_sent.get("polarity", {})
        if isinstance(pol, dict):
            sentiment["polarity"] = str(pol.get("label", ""))
            sentiment["polarity_score"] = safe_float(pol.get("score", 0.0))
            sentiment["polarity_probs"] = pol.get("probs", {})
        elif pol:
            sentiment["polarity"] = str(pol)

        emo = p_sent.get("emotion", {})
        if isinstance(emo, dict):
            sentiment["emotion"] = str(emo.get("label", ""))
            sentiment["emotion_score"] = safe_float(emo.get("score", 0.0))
            sentiment["emotion_probs"] = emo.get("probs", {})
        elif emo:
            sentiment["emotion"] = str(emo)

    if not sentiment["polarity"] and schema.polarity_var:
        pol_v = schema.get_raw_value(row, schema.polarity_var)
        if pol_v:
            sentiment["polarity"] = str(pol_v)
            if schema.polarity_score_var:
                sentiment["polarity_score"] = safe_float(schema.get_raw_value(row, schema.polarity_score_var))

    if not sentiment["emotion"] and schema.emotion_var:
        emo_v = schema.get_raw_value(row, schema.emotion_var)
        if emo_v:
            sentiment["emotion"] = str(emo_v)
            if schema.emotion_score_var:
                sentiment["emotion_score"] = safe_float(schema.get_raw_value(row, schema.emotion_score_var))

    return sentiment


def _extract_topics(schema, row):
    topics = []
    primary_topic = ""
    primary_score = 0.0

    if schema.primary_topic_var:
        p_top = schema.get_raw_value(row, schema.primary_topic_var)
        if p_top:
            primary_topic = str(p_top).strip()
    if schema.primary_score_var:
        primary_score = safe_float(schema.get_raw_value(row, schema.primary_score_var))

    if schema.topics_var:
        top_raw = schema.get_raw_value(row, schema.topics_var)
        if top_raw:
            try:
                p_top = json.loads(str(top_raw))
                if isinstance(p_top, list):
                    for item in p_top:
                        if isinstance(item, dict):
                            t_name = str(item.get("name", item.get("topic", item.get("label", "")))).strip()
                            t_score = safe_float(item.get("value", item.get("score", item.get("prob", item.get("weight", 0.0)))))
                            if t_name:
                                topics.append({"name": t_name, "score": t_score})
                        elif isinstance(item, (list, tuple)) and len(item) >= 2:
                            topics.append({"name": str(item[0]).strip(), "score": safe_float(item[1])})
                elif isinstance(p_top, dict):
                    for k, v in p_top.items():
                        topics.append({"name": str(k).strip(), "score": safe_float(v)})
            except Exception:
                pass

    if not primary_topic and topics:
        primary_topic = topics[0]["name"]
        primary_score = topics[0]["score"]

    return topics, primary_topic, primary_score


def _extract_tokens(schema, row):
    tokens = []
    if schema.tagged_var:
        tag_raw = schema.get_raw_value(row, schema.tagged_var)
        if tag_raw:
            try:
                p_tok = json.loads(str(tag_raw))
                if isinstance(p_tok, list):
                    for tok in p_tok:
                        if isinstance(tok, dict):
                            w = str(tok.get("w", tok.get("t", tok.get("word", ""))))
                            l = str(tok.get("l", tok.get("lemma", w)))
                            p = str(tok.get("p", tok.get("pos", "")))
                            tokens.append({"word": w, "lemma": l, "pos": p})
            except Exception:
                pass
    return tokens


def extract_article_record(schema, corpus, idx):
    row = corpus[idx]
    title_raw = schema.get_raw_value(row, schema.title_var)
    title = str(title_raw).strip() if title_raw else f"Article {idx + 1}"

    perex_raw = schema.get_raw_value(row, schema.perex_var)
    perex = str(perex_raw).strip() if perex_raw else ""

    body_raw = schema.get_raw_value(row, schema.body_var)
    if not body_raw:
        documents = getattr(corpus, "documents", None)
        if documents is not None and len(documents) > idx:
            body = str(documents[idx]).strip()
        else:
            body = ""
    else:
        body = str(body_raw).strip()

    filtered_raw = schema.get_raw_value(row, schema.filtered_var)
    filtered_content = str(filtered_raw).strip() if filtered_raw else ""

    author = str(schema.get_raw_value(row, schema.author_var) or "")
    publisher = str(schema.get_raw_value(row, schema.publisher_var) or "")
    url = str(schema.get_raw_value(row, schema.url_var) or "")

    date_str = ""
    for dvar in schema.date_vars:
        d_val = schema.get_raw_value(row, dvar)
        if d_val:
            s = str(d_val).strip()
            if s and s not in ("?", "nan", "None", "Unknown"):
                date_str = s
                break

    category = ""
    for cvar in schema.category_vars:
        c_val = schema.get_raw_value(row, cvar)
        if c_val:
            s = str(c_val).strip()
            if s and s not in ("?", "nan", "None", "Unknown"):
                category = s
                break
    if not category and url:
        category = infer_category_from_url(url)

    entities, all_entity_items = _extract_entities(schema, row)
    sentiment = _extract_sentiment(schema, row)

    entity_sentiment = {}
    if getattr(schema, "configdata_var", None):
        cd_es = read_configdata_section(row, "entity_sentiment", var=schema.configdata_var)
        if isinstance(cd_es, dict):
            entity_sentiment = cd_es
    if not entity_sentiment and schema.entity_sentiment_json_var:
        es_raw = schema.get_raw_value(row, schema.entity_sentiment_json_var)
        if es_raw:
            try:
                parsed_es = json.loads(str(es_raw))
                if isinstance(parsed_es, dict):
                    entity_sentiment = parsed_es
            except Exception:
                pass

    topics, primary_topic, primary_score = _extract_topics(schema, row)
    tokens = _extract_tokens(schema, row)

    raw_metadata = {}
    for v in schema.all_vars:
        val = schema.get_raw_value(row, v)
        if val is not None and str(val) != "":
            raw_metadata[v.name] = str(val)

    article_caps = {
        "ner": any(len(lst) > 0 for lst in entities.values()),
        "sentiment": bool(sentiment["polarity"] or sentiment["emotion"]),
        "entity_sentiment": bool(entity_sentiment),
        "topics": bool(primary_topic or topics),
        "cleaner": bool(filtered_content),
        "lemmas": bool(tokens),
    }

    return {
        "id": idx,
        "title": title,
        "perex": perex,
        "body": body,
        "filtered_content": filtered_content,
        "date": date_str,
        "author": author,
        "publisher": publisher,
        "url": url,
        "category": category,
        "entities": entities,
        "all_entities": all_entity_items,
        "sentiment": sentiment,
        "entity_sentiment": entity_sentiment,
        "topics": topics,
        "primary_topic": primary_topic,
        "primary_score": primary_score,
        "tokens": tokens,
        "raw_metadata": raw_metadata,
        "capabilities": article_caps,
    }
