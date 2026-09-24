import json
import datetime
import numpy as np
from Orange.data import ContinuousVariable, TimeVariable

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

def format_date_value(raw, var=None):
    if raw is None:
        return ""
    if hasattr(raw, "is_special") and raw.is_special():
        return ""
    if hasattr(raw, "value"):
        inner = raw.value
    else:
        inner = raw
    if isinstance(inner, float) and np.isnan(inner):
        return ""

    from Addons.Czech_journals.utils.funcs import to_unix_timestamp
    ts = to_unix_timestamp(inner)
    if not np.isnan(ts):
        if ts > 1000000000000:
            ts /= 1000.0
        if 100000000 < ts < 4000000000:
            dt = datetime.datetime.fromtimestamp(ts)
            return dt.strftime("%Y-%m-%d %H:%M")

    if var is not None and hasattr(var, "str_val"):
        try:
            sv = var.str_val(raw)
            if sv and sv not in ("?", "nan", "None", "Unknown"):
                return sv
        except Exception:
            pass

    s_raw = str(raw).strip()
    if s_raw in ("?", "nan", "None", ""):
        return ""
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

def find_variable(all_vars, candidate_names):
    for name in candidate_names:
        for v in all_vars:
            if v.name.lower() == name.lower():
                return v
    return None

def find_variables_matching(all_vars, candidate_names):
    found = []
    seen = set()
    for name in candidate_names:
        for v in all_vars:
            if v.name.lower() == name.lower() and v.name not in seen:
                seen.add(v.name)
                found.append(v)
    return found

def find_variables_containing(all_vars, substring):
    matches = []
    sub = substring.lower()
    for v in all_vars:
        if sub in v.name.lower():
            matches.append(v)
    return matches

def infer_category_from_url(url):
    if not url:
        return ""
    try:
        from urllib.parse import urlparse
        parsed = urlparse(str(url))
        host = parsed.netloc.lower()
        path = parsed.path.strip("/")

        parts = host.split(".")
        if len(parts) >= 3:
            sub = parts[0]
            if sub not in ("www", "m", "mobil", "amp"):
                cat_map = {
                    "zpravy": "Zprávy",
                    "nazory": "Názory",
                    "ekonomika": "Ekonomika",
                    "byznys": "Byznys",
                    "sport": "Sport",
                    "kultura": "Kultura",
                    "magazin": "Magazín",
                    "domaci": "Domácí",
                    "zahranici": "Zahraničí",
                    "auto": "Auto",
                    "finance": "Finance",
                    "technet": "Technet",
                    "veda": "Věda"
                }
                if sub in cat_map:
                    return cat_map[sub]
                return sub.capitalize()

        if path:
            path_segments = path.split("/")
            for seg in path_segments:
                seg_clean = seg.lower().replace("-", " ")
                for key, label in [
                    ("zahranic", "Zahraničí"),
                    ("domac", "Domácí"),
                    ("ekonom", "Ekonomika"),
                    ("kultur", "Kultura"),
                    ("sport", "Sport"),
                    ("polit", "Politika"),
                    ("byznys", "Byznys"),
                    ("komentar", "Názory"),
                    ("nazor", "Názory")
                ]:
                    if key in seg_clean:
                        return label
    except Exception:
        pass
    return ""

class CorpusSchemaHelper:
    def __init__(self, domain):
        self.all_vars = list(domain.metas) + list(domain.attributes)
        if hasattr(domain, "class_vars") and domain.class_vars:
            self.all_vars.extend(list(domain.class_vars))

        self.title_var = find_variable(self.all_vars, ["title", "headline", "nazev", "titulek"])
        self.body_var = find_variable(self.all_vars, ["full_content", "body", "content", "text", "clanek", "obsah"])
        self.perex_var = find_variable(self.all_vars, ["perex", "lead", "abstract", "summary", "anotace"])
        self.filtered_var = find_variable(self.all_vars, ["filtered_content", "cleaned_text", "cleaned_content"])
        self.tagged_var = find_variable(self.all_vars, ["tagged_content", "tokens_json", "lemmatized_content"])

        self.date_vars = find_variables_matching(self.all_vars, ["date_published", "date", "datetime", "published", "published_date", "datum", "scraped_at", "created", "time"])
        self.date_var = self.date_vars[0] if self.date_vars else None
        self.author_var = find_variable(self.all_vars, ["author", "autor", "byline", "creator"])
        self.publisher_var = find_variable(self.all_vars, ["publisher", "source", "zdroj", "server", "journal", "media"])
        self.url_var = find_variable(self.all_vars, ["url", "link", "source_url", "adresa"])
        self.category_vars = find_variables_matching(self.all_vars, ["category", "section", "rubrika", "kategorie", "topic_category"])
        self.category_var = self.category_vars[0] if self.category_vars else None

        self.ner_json_var = find_variable(self.all_vars, ["NER_JSON", "ner_json", "entities_json"])
        self.ner_per_var = find_variable(self.all_vars, ["NER_PER", "ner_per", "entities_person"])
        self.ner_org_var = find_variable(self.all_vars, ["NER_ORG", "ner_org", "entities_org"])
        self.ner_loc_var = find_variable(self.all_vars, ["NER_LOC", "ner_loc", "entities_loc"])
        self.ner_misc_var = find_variable(self.all_vars, ["NER_MISC", "ner_misc", "entities_misc"])

        self.sentiment_json_var = find_variable(self.all_vars, ["SENTIMENT_JSON", "sentiment_json"])
        self.polarity_var = find_variable(self.all_vars, ["Polarity", "polarity"])
        self.polarity_score_var = find_variable(self.all_vars, ["Polarity_Score", "polarity_score"])
        self.emotion_var = find_variable(self.all_vars, ["Emotion", "emotion"])
        self.emotion_score_var = find_variable(self.all_vars, ["Emotion_Score", "emotion_score"])

        self.entity_sentiment_json_var = find_variable(self.all_vars, ["ENTITY_SENTIMENT_JSON", "entity_sentiment_json"])

        self.topics_var = find_variable(self.all_vars, ["TOPICS", "topics", "topics_json"])
        self.primary_topic_var = find_variable(self.all_vars, ["Primary_Topic", "primary_topic", "maintopic"])
        self.primary_score_var = find_variable(self.all_vars, ["Primary_Topic_Score", "primary_topic_score"])

    def check_capabilities(self):
        has_ner = bool(self.ner_json_var or self.ner_per_var or self.ner_org_var or self.ner_loc_var)
        has_sentiment = bool(self.sentiment_json_var or self.polarity_var or self.emotion_var)
        has_entity_sentiment = bool(self.entity_sentiment_json_var)
        has_topics = bool(self.topics_var or self.primary_topic_var)
        has_cleaner = bool(self.filtered_var)
        has_lemmas = bool(self.tagged_var)
        return {
            "ner": has_ner,
            "sentiment": has_sentiment,
            "entity_sentiment": has_entity_sentiment,
            "topics": has_topics,
            "cleaner": has_cleaner,
            "lemmas": has_lemmas
        }

    def get_raw_value(self, row, var):
        if not var:
            return None
        val = row[var]
        if val is None:
            return None
        if hasattr(val, "is_special") and val.is_special():
            return None
        if isinstance(val, float) and np.isnan(val):
            return None
        if isinstance(var, TimeVariable) or "date" in var.name.lower() or "time" in var.name.lower() or "scraped" in var.name.lower():
            return format_date_value(val, var)
        return val

    def extract_article(self, corpus, idx):
        row = corpus[idx]
        title_raw = self.get_raw_value(row, self.title_var)
        title = str(title_raw).strip() if title_raw else f"Article {idx + 1}"

        perex_raw = self.get_raw_value(row, self.perex_var)
        perex = str(perex_raw).strip() if perex_raw else ""

        body_raw = self.get_raw_value(row, self.body_var)
        if not body_raw:
            documents = getattr(corpus, 'documents', None)
            if documents is not None and len(documents) > idx:
                body = str(documents[idx]).strip()
            else:
                body = ""
        else:
            body = str(body_raw).strip()

        filtered_raw = self.get_raw_value(row, self.filtered_var)
        filtered_content = str(filtered_raw).strip() if filtered_raw else ""

        author = str(self.get_raw_value(row, self.author_var) or "")
        publisher = str(self.get_raw_value(row, self.publisher_var) or "")
        url = str(self.get_raw_value(row, self.url_var) or "")

        date_str = ""
        for dvar in self.date_vars:
            d_val = self.get_raw_value(row, dvar)
            if d_val:
                s = str(d_val).strip()
                if s and s not in ("?", "nan", "None", "Unknown"):
                    date_str = s
                    break

        category = ""
        for cvar in self.category_vars:
            c_val = self.get_raw_value(row, cvar)
            if c_val:
                s = str(c_val).strip()
                if s and s not in ("?", "nan", "None", "Unknown"):
                    category = s
                    break
        if not category and url:
            category = infer_category_from_url(url)

        entities = {"PER": [], "ORG": [], "LOC": [], "MISC": []}
        all_entity_items = []

        if self.ner_json_var:
            ner_raw = self.get_raw_value(row, self.ner_json_var)
            if ner_raw:
                try:
                    p = json.loads(str(ner_raw))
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
                except Exception:
                    pass

        for cat_key, col_var in [("PER", self.ner_per_var), ("ORG", self.ner_org_var), ("LOC", self.ner_loc_var), ("MISC", self.ner_misc_var)]:
            if col_var:
                val = self.get_raw_value(row, col_var)
                if val:
                    for item in str(val).split(","):
                        s_name = item.strip()
                        if s_name and s_name not in entities[cat_key]:
                            entities[cat_key].append(s_name)
                            all_entity_items.append({"name": s_name, "type": cat_key})

        sentiment = {
            "polarity": "",
            "polarity_score": 0.0,
            "polarity_probs": {},
            "emotion": "",
            "emotion_score": 0.0,
            "emotion_probs": {}
        }
        if self.sentiment_json_var:
            s_raw = self.get_raw_value(row, self.sentiment_json_var)
            if s_raw:
                try:
                    p_sent = json.loads(str(s_raw))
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
                except Exception:
                    pass

        if not sentiment["polarity"] and self.polarity_var:
            pol_v = self.get_raw_value(row, self.polarity_var)
            if pol_v:
                sentiment["polarity"] = str(pol_v)
                if self.polarity_score_var:
                    sentiment["polarity_score"] = safe_float(self.get_raw_value(row, self.polarity_score_var))

        if not sentiment["emotion"] and self.emotion_var:
            emo_v = self.get_raw_value(row, self.emotion_var)
            if emo_v:
                sentiment["emotion"] = str(emo_v)
                if self.emotion_score_var:
                    sentiment["emotion_score"] = safe_float(self.get_raw_value(row, self.emotion_score_var))

        entity_sentiment = {}
        if self.entity_sentiment_json_var:
            es_raw = self.get_raw_value(row, self.entity_sentiment_json_var)
            if es_raw:
                try:
                    parsed_es = json.loads(str(es_raw))
                    if isinstance(parsed_es, dict):
                        entity_sentiment = parsed_es
                except Exception:
                    pass

        topics = []
        primary_topic = ""
        primary_score = 0.0

        if self.primary_topic_var:
            p_top = self.get_raw_value(row, self.primary_topic_var)
            if p_top:
                primary_topic = str(p_top).strip()
        if self.primary_score_var:
            primary_score = safe_float(self.get_raw_value(row, self.primary_score_var))

        if self.topics_var:
            top_raw = self.get_raw_value(row, self.topics_var)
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

        tokens = []
        if self.tagged_var:
            tag_raw = self.get_raw_value(row, self.tagged_var)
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

        raw_metadata = {}
        for v in self.all_vars:
            val = self.get_raw_value(row, v)
            if val is not None and str(val) != "":
                raw_metadata[v.name] = str(val)

        has_any_entities = any(len(lst) > 0 for lst in entities.values())
        has_sent = bool(sentiment["polarity"] or sentiment["emotion"])
        has_es = bool(entity_sentiment)
        has_top = bool(primary_topic or topics)
        has_cln = bool(filtered_content)
        has_lem = bool(tokens)

        article_caps = {
            "ner": has_any_entities,
            "sentiment": has_sent,
            "entity_sentiment": has_es,
            "topics": has_top,
            "cleaner": has_cln,
            "lemmas": has_lem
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
            "capabilities": article_caps
        }
