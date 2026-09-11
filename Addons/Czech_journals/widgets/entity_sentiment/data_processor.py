import re
import json
import math
import numpy as np
from collections import defaultdict

from Orange.data import Table, Domain, ContinuousVariable, StringVariable

try:
    from orangecontrib.text.corpus import Corpus
except ImportError:
    Corpus = None

SENTENCE_SPLIT_REGEX = re.compile(r'(?<=[.!?])\s+(?=[A-ZÁČĎÉĚÍŇÓŘŠŤÚŮÝŽ0-9])')

LABEL_MAP = {0: "negative", 1: "neutral", 2: "positive"}

def extract_entity_list(corpus, entities_table=None, selected_names=None, min_freq=1, target_col=None):
    entity_dict = {}
    if entities_table is not None and len(entities_table) > 0:
        dom = entities_table.domain
        all_vars = list(dom.variables) + list(dom.metas)
        target_var = None
        type_var = None

        if target_col and target_col != "Auto-detect":
            for v in all_vars:
                if v.name == target_col:
                    target_var = v
                    break

        if target_var is None:
            for v in all_vars:
                name_low = v.name.lower()
                if name_low in ("entity", "entity_name", "item_name", "name", "ner", "entities", "item"):
                    target_var = v
                    break

        if target_var is None:
            for v in dom.metas:
                if v.is_string and v.name.lower() not in ("record_type", "type", "category", "item_type", "raw_topics_json", "raw_entities_json", "raw_sentiment_json"):
                    target_var = v
                    break

        wide_vars = [m for m in dom.metas if m.name.lower().startswith("entities_") or m.name == "Raw_Entities_JSON"]
        if target_var is None and wide_vars:
            for row in entities_table:
                for evar in wide_vars:
                    raw = str(row[evar]).strip()
                    if not raw or raw.lower() in ("nan", "?", "none"):
                        continue
                    if evar.name == "Raw_Entities_JSON":
                        try:
                            data = json.loads(raw)
                            if isinstance(data, dict):
                                for cat_k, items_k in data.items():
                                    cat_u = cat_k.upper()
                                    etype = "PER" if "PER" in cat_u else ("ORG" if "ORG" in cat_u else ("LOC" if "LOC" in cat_u else "MISC"))
                                    for ename in items_k:
                                        sname = str(ename).strip()
                                        if sname:
                                            entity_dict[sname] = etype
                        except Exception:
                            pass
                    else:
                        cat_k = evar.name.replace("Entities_", "").replace("entities_", "").upper()
                        etype = "PER" if "PER" in cat_k else ("ORG" if "ORG" in cat_k else ("LOC" if "LOC" in cat_k else "MISC"))
                        for item in raw.split(","):
                            sname = item.strip()
                            if sname and len(sname) > 1:
                                entity_dict[sname] = etype
            if entity_dict:
                return entity_dict

        if target_var is None and len(all_vars) > 0:
            target_var = all_vars[0]

        for v in all_vars:
            name_low = v.name.lower()
            if name_low in ("item_type", "ner_type", "entity_type", "type", "category", "label"):
                type_var = v
                break

        meta_names = [m.name for m in dom.metas]
        has_cat = "Category" in meta_names
        has_rec = "Record_Type" in meta_names
        is_custom_col = bool(target_col and target_col != "Auto-detect")

        for row in entities_table:
            if not is_custom_col:
                if has_cat:
                    cat_val = str(row["Category"]).strip()
                    if cat_val and cat_val.lower() != "entity":
                        continue
                if has_rec:
                    rec_val = str(row["Record_Type"]).strip()
                    if rec_val and not rec_val.lower().startswith("entity"):
                        continue
            val = str(row[target_var]).strip()
            if not val or val.lower() in ("nan", "?", "none"):
                continue
            if type_var is not None and type_var != target_var:
                raw_type = str(row[type_var]).strip().upper()
                if "PER" in raw_type:
                    etype = "PER"
                elif "ORG" in raw_type:
                    etype = "ORG"
                elif "LOC" in raw_type:
                    etype = "LOC"
                else:
                    etype = raw_type
            else:
                etype = ""
            entity_dict[val] = etype
        return entity_dict

    if corpus is None or len(corpus) == 0:
        return {}

    dom = corpus.domain
    meta_names = [m.name for m in dom.metas]
    meta_dict = {m.name: m for m in dom.metas}

    json_var = None
    for name in ("NER_JSON", "ner_json"):
        if name in meta_dict:
            json_var = meta_dict[name]
            break

    counts = defaultdict(int)
    types = {}

    if json_var is not None:
        for row in corpus:
            raw = str(row[json_var]).strip()
            if not raw or raw.lower() == "nan":
                continue
            try:
                data = json.loads(raw)
                if isinstance(data, dict):
                    for etype, elist in data.items():
                        cat_u = etype.replace("NER_", "").upper()
                        norm_type = "PER" if "PER" in cat_u else ("ORG" if "ORG" in cat_u else ("LOC" if "LOC" in cat_u else "MISC"))
                        if isinstance(elist, list):
                            for ename in elist:
                                ename_str = str(ename).strip()
                                if ename_str:
                                    counts[ename_str] += 1
                                    types[ename_str] = norm_type
            except Exception:
                pass

    if not counts:
        for cat in ("PER", "ORG", "LOC", "MISC"):
            col = f"NER_{cat}"
            if col in meta_dict:
                cvar = meta_dict[col]
                for row in corpus:
                    raw = str(row[cvar]).strip()
                    if not raw or raw.lower() in ("nan", "?", "none"):
                        continue
                    parts = [p.strip() for p in raw.split(",") if p.strip() and p.strip().lower() not in ("?", "nan", "none") and len(p.strip()) > 1]
                    for p in parts:
                        counts[p] += 1
                        types[p] = cat

    selected_set = set(selected_names) if selected_names else None
    for name, freq in counts.items():
        if freq < min_freq:
            continue
        if selected_set is not None and name not in selected_set:
            continue
        entity_dict[name] = types.get(name, "MISC")

    return entity_dict

def split_into_sentences(text):
    if not text:
        return []
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n")
    paragraphs = [p.strip() for p in cleaned.split("\n") if p.strip()]
    sentences = []
    for p in paragraphs:
        splits = SENTENCE_SPLIT_REGEX.split(p)
        for s in splits:
            s_clean = s.strip()
            if s_clean:
                sentences.append(s_clean)
    return sentences

def extract_target_clause_from_sentence(sentence_obj, target_str):
    target_words = target_str.lower().split()
    words = sentence_obj.words
    matched_ids = []
    for i in range(len(words)):
        match = True
        for j, tw in enumerate(target_words):
            if i + j >= len(words):
                match = False
                break
            w_curr = words[i + j]
            text_low = w_curr.text.lower()
            lemma_low = (w_curr.lemma or "").lower()
            if tw not in text_low and tw not in lemma_low:
                match = False
                break
        if match:
            matched_ids = [w.id for w in words[i:i + len(target_words)]]
            break

    if not matched_ids:
        return sentence_obj.text

    word_by_id = {w.id: w for w in words}
    children_map = {}
    for w in words:
        children_map.setdefault(w.head, []).append(w.id)

    target_word = word_by_id[matched_ids[0]]
    curr = target_word
    visited = set()
    while curr.head != 0 and curr.id not in visited:
        visited.add(curr.id)
        head_word = word_by_id.get(curr.head)
        if not head_word:
            break
        if curr.deprel in ("nsubj", "obj", "iobj", "obl", "nsubj:pass"):
            curr = head_word
            break
        if head_word.upos in ("VERB", "ADJ", "AUX"):
            curr = head_word
            break
        curr = head_word

    clause_root_id = curr.id

    def get_subtree(root_id):
        sub = [root_id]
        stack = [root_id]
        while stack:
            nid = stack.pop()
            for cid in children_map.get(nid, []):
                cw = word_by_id[cid]
                if cw.deprel in ("conj", "advcl") and cid != root_id:
                    continue
                sub.append(cid)
                stack.append(cid)
        return sub

    subtree_ids = set(get_subtree(clause_root_id))
    clause_words = [w for w in words if w.id in subtree_ids]
    clause_words.sort(key=lambda w: w.id)
    raw_clause = " ".join(w.text for w in clause_words).strip()
    if len(raw_clause) < 12:
        return sentence_obj.text
    return raw_clause

def extract_entity_mentions_from_article(doc_id, url, title, text, entity_dict, nlp=None, use_syntax=True, window_size=0):
    sentences = split_into_sentences(text)
    if not sentences or not entity_dict:
        return []

    entity_patterns = {}
    for ename in entity_dict.keys():
        escaped = re.escape(ename)
        entity_patterns[ename] = re.compile(rf'(?<!\w){escaped}(?!\w)', re.IGNORECASE)

    sentence_mentions = []
    for s_idx, s_text in enumerate(sentences):
        matched_in_sent = []
        for ename, pattern in entity_patterns.items():
            if pattern.search(s_text):
                matched_in_sent.append(ename)
        if matched_in_sent:
            sentence_mentions.append((s_idx, s_text, matched_in_sent))

    if not sentence_mentions:
        return []

    records = []
    for s_idx, s_text, matched_entities in sentence_mentions:
        stanza_sent = None
        if use_syntax and nlp is not None:
            try:
                doc = nlp(s_text)
                if doc and doc.sentences:
                    stanza_sent = doc.sentences[0]
            except Exception:
                stanza_sent = None

        start_w = max(0, s_idx - window_size)
        end_w = min(len(sentences), s_idx + window_size + 1)
        window_text = " ".join(sentences[start_w:end_w])

        for ename in matched_entities:
            etype = entity_dict.get(ename, "MISC")
            if stanza_sent is not None:
                clause = extract_target_clause_from_sentence(stanza_sent, ename)
            else:
                clause = window_text

            records.append({
                "doc_id": doc_id,
                "url": url,
                "title": title,
                "entity": ename,
                "type": etype,
                "clause": clause,
                "sentence": s_text,
                "sentence_idx": s_idx
            })

    return records

def infer_sentiment_batch(clauses, session, tokenizer, max_len=256, batch_size=32):
    if not clauses:
        return []
    results = []
    total = len(clauses)
    for i in range(0, total, batch_size):
        batch = clauses[i:i + batch_size]
        inputs = tokenizer(
            batch,
            max_length=max_len,
            padding=True,
            truncation=True,
            return_tensors="np"
        )
        feed = {
            "input_ids": inputs["input_ids"].astype(np.int64),
            "attention_mask": inputs["attention_mask"].astype(np.int64)
        }
        logits = session.run(None, feed)[0]
        exp_logits = np.exp(logits - np.max(logits, axis=-1, keepdims=True))
        probs = exp_logits / np.sum(exp_logits, axis=-1, keepdims=True)

        for p in probs:
            best_idx = int(np.argmax(p))
            polarity_score = float(p[2] - p[0])
            results.append({
                "label": LABEL_MAP[best_idx],
                "polarity_score": round(polarity_score, 4),
                "p_neg": round(float(p[0]), 4),
                "p_neu": round(float(p[1]), 4),
                "p_pos": round(float(p[2]), 4)
            })
    return results

def aggregate_entity_sentiment(mentions_records, macro=True):
    if not mentions_records:
        return []

    grouped = defaultdict(list)
    for m in mentions_records:
        grouped[m["entity"]].append(m)

    aggregated = []
    for ename, group in grouped.items():
        etype = group[0]["type"]
        scores = [m["polarity_score"] for m in group]
        mentions_count = len(scores)

        doc_groups = defaultdict(list)
        for m in group:
            doc_key = m.get("url") or str(m.get("doc_id", ""))
            doc_groups[doc_key].append(m["polarity_score"])

        articles_count = len(doc_groups)

        if macro:
            doc_averages = [float(np.mean(vals)) for vals in doc_groups.values()]
            avg_polarity = float(np.mean(doc_averages))
        else:
            avg_polarity = float(np.mean(scores))

        min_polarity = float(np.min(scores))
        max_polarity = float(np.max(scores))

        if avg_polarity >= 0.15:
            cat = "positive"
        elif avg_polarity <= -0.15:
            cat = "negative"
        else:
            cat = "neutral"

        aggregated.append({
            "entity": ename,
            "type": etype,
            "mentions": mentions_count,
            "articles": articles_count,
            "avg_polarity": round(avg_polarity, 4),
            "min_polarity": round(min_polarity, 4),
            "max_polarity": round(max_polarity, 4),
            "polarity_label": cat
        })

    aggregated.sort(key=lambda x: (x["mentions"], abs(x["avg_polarity"])), reverse=True)
    return aggregated

def aggregate_mentions_per_article(mentions_records):
    if not mentions_records:
        return []

    grouped = defaultdict(list)
    for m in mentions_records:
        key = (m.get("doc_id", 0), m.get("entity", ""))
        grouped[key].append(m)

    rows = []
    for (doc_id, ename), group in grouped.items():
        first = group[0]
        etype = first.get("type", "")
        scores = [m["polarity_score"] for m in group]
        mentions_count = len(scores)
        avg_pol = float(np.mean(scores))
        min_pol = float(np.min(scores))
        max_pol = float(np.max(scores))

        if avg_pol >= 0.15:
            cat = "positive"
        elif avg_pol <= -0.15:
            cat = "negative"
        else:
            cat = "neutral"

        rows.append({
            "doc_id": doc_id,
            "url": first.get("url", ""),
            "title": first.get("title", ""),
            "entity": ename,
            "type": etype,
            "mentions": mentions_count,
            "avg_polarity": round(avg_pol, 4),
            "min_polarity": round(min_pol, 4),
            "max_polarity": round(max_pol, 4),
            "polarity_label": cat
        })

    rows.sort(key=lambda x: (x.get("doc_id", 0), -x["mentions"]))
    return rows

def build_output_tables(aggregated_entities, mentions_records, corpus=None, mentions_format="per_sentence"):
    has_any_types = any(bool(ent.get("type")) for ent in aggregated_entities)
    if not aggregated_entities:
        ent_metas = [StringVariable("Entity")]
        if has_any_types:
            ent_metas.append(StringVariable("Type"))
        ent_metas.append(StringVariable("Polarity"))
        ent_domain = Domain(
            [
                ContinuousVariable("Mentions"),
                ContinuousVariable("Articles"),
                ContinuousVariable("Avg_Polarity"),
                ContinuousVariable("Min_Polarity"),
                ContinuousVariable("Max_Polarity")
            ],
            metas=ent_metas
        )
        ent_table = Table.from_numpy(ent_domain, np.empty((0, 5)), metas=np.empty((0, len(ent_metas)), dtype=object))
    else:
        var_entity = StringVariable("Entity")
        var_mentions = ContinuousVariable("Mentions")
        var_articles = ContinuousVariable("Articles")
        var_avg = ContinuousVariable("Avg_Polarity")
        var_min = ContinuousVariable("Min_Polarity")
        var_max = ContinuousVariable("Max_Polarity")
        var_label = StringVariable("Polarity")

        ent_metas = [var_entity]
        if has_any_types:
            ent_metas.append(StringVariable("Type"))
        ent_metas.append(var_label)

        ent_domain = Domain(
            [var_mentions, var_articles, var_avg, var_min, var_max],
            metas=ent_metas
        )
        n_ents = len(aggregated_entities)
        x_data = np.zeros((n_ents, 5), dtype=np.float64)
        metas = np.empty((n_ents, len(ent_metas)), dtype=object)

        for i, ent in enumerate(aggregated_entities):
            x_data[i, 0] = ent["mentions"]
            x_data[i, 1] = ent["articles"]
            x_data[i, 2] = ent["avg_polarity"]
            x_data[i, 3] = ent["min_polarity"]
            x_data[i, 4] = ent["max_polarity"]
            metas[i, 0] = ent["entity"]
            if has_any_types:
                metas[i, 1] = ent.get("type", "")
                metas[i, 2] = ent["polarity_label"]
            else:
                metas[i, 1] = ent["polarity_label"]

        ent_table = Table.from_numpy(ent_domain, x_data, metas=metas)

    if mentions_format == "per_article":
        article_mentions = aggregate_mentions_per_article(mentions_records)
        has_any_art_types = any(bool(r.get("type")) for r in article_mentions)
        var_art_mentions = ContinuousVariable("Mentions")
        var_art_avg = ContinuousVariable("Avg_Polarity")
        var_art_min = ContinuousVariable("Min_Polarity")
        var_art_max = ContinuousVariable("Max_Polarity")
        var_art_url = StringVariable("Article_URL")
        var_art_title = StringVariable("Article_Title")
        var_art_entity = StringVariable("Entity")
        var_art_lbl = StringVariable("Polarity")

        art_metas = [var_art_url, var_art_title, var_art_entity]
        if has_any_art_types:
            art_metas.append(StringVariable("Type"))
        art_metas.append(var_art_lbl)

        ment_domain = Domain([var_art_mentions, var_art_avg, var_art_min, var_art_max], metas=art_metas)

        if not article_mentions:
            ment_table = Table.from_numpy(ment_domain, np.empty((0, 4)), metas=np.empty((0, len(art_metas)), dtype=object))
        else:
            n_rows = len(article_mentions)
            x_data = np.zeros((n_rows, 4), dtype=np.float64)
            metas = np.empty((n_rows, len(art_metas)), dtype=object)
            for i, r in enumerate(article_mentions):
                x_data[i, 0] = r["mentions"]
                x_data[i, 1] = r["avg_polarity"]
                x_data[i, 2] = r["min_polarity"]
                x_data[i, 3] = r["max_polarity"]
                metas[i, 0] = r.get("url", "")
                metas[i, 1] = r.get("title", "")
                metas[i, 2] = r.get("entity", "")
                if has_any_art_types:
                    metas[i, 3] = r.get("type", "")
                    metas[i, 4] = r.get("polarity_label", "")
                else:
                    metas[i, 3] = r.get("polarity_label", "")

            ment_table = Table.from_numpy(ment_domain, x_data, metas=metas)

    else:
        if not mentions_records:
            ment_domain = Domain([], metas=[
                StringVariable("Article_URL"),
                StringVariable("Article_Title"),
                StringVariable("Entity"),
                StringVariable("Context_Clause"),
                StringVariable("Sentence"),
                ContinuousVariable("Polarity_Score"),
                StringVariable("Polarity_Label")
            ])
            ment_table = Table.from_numpy(ment_domain, np.empty((0, 0)), metas=np.empty((0, 7), dtype=object))
        else:
            var_score = ContinuousVariable("Polarity_Score")
            var_url = StringVariable("Article_URL")
            var_title = StringVariable("Article_Title")
            var_entity = StringVariable("Entity")
            var_clause = StringVariable("Context_Clause")
            var_sent = StringVariable("Sentence")
            var_lbl = StringVariable("Polarity_Label")

            ment_domain = Domain([var_score], metas=[var_url, var_title, var_entity, var_clause, var_sent, var_lbl])
            n_mentions = len(mentions_records)
            x_data = np.zeros((n_mentions, 1), dtype=np.float64)
            metas = np.empty((n_mentions, 6), dtype=object)

            for i, m in enumerate(mentions_records):
                x_data[i, 0] = m["polarity_score"]
                metas[i, 0] = m.get("url", "")
                metas[i, 1] = m.get("title", "")
                metas[i, 2] = m.get("entity", "")
                metas[i, 3] = m.get("clause", "")
                metas[i, 4] = m.get("sentence", "")
                metas[i, 5] = m.get("polarity_label", "")

            ment_table = Table.from_numpy(ment_domain, x_data, metas=metas)

    enriched_corpus = None
    if corpus is not None and Corpus is not None:
        try:
            entity_sentiment_map = defaultdict(dict)
            for m in mentions_records:
                did = m["doc_id"]
                ename = m["entity"]
                if ename not in entity_sentiment_map[did]:
                    entity_sentiment_map[did][ename] = []
                entity_sentiment_map[did][ename].append(m["polarity_score"])

            doc_sentiment_json = []
            for did in range(len(corpus)):
                doc_ents = entity_sentiment_map.get(did, {})
                doc_summary = {}
                for ename, scores in doc_ents.items():
                    doc_summary[ename] = {
                        "avg": round(float(np.mean(scores)), 4),
                        "count": len(scores)
                    }
                doc_sentiment_json.append(json.dumps(doc_summary, ensure_ascii=False))

            var_json = StringVariable("ENTITY_SENTIMENT_JSON")
            curr_metas = list(corpus.domain.metas)
            existing_names = [m.name for m in curr_metas]
            if "ENTITY_SENTIMENT_JSON" in existing_names:
                j_idx = existing_names.index("ENTITY_SENTIMENT_JSON")
                new_metas = np.array(corpus.metas, copy=True)
                for did in range(len(corpus)):
                    new_metas[did, j_idx] = doc_sentiment_json[did]
                enriched_corpus = Corpus.from_numpy(corpus.domain, corpus.X, corpus.Y, new_metas, text_features=corpus.text_features)
            else:
                new_domain = Domain(corpus.domain.attributes, corpus.domain.class_vars, metas=curr_metas + [var_json])
                new_metas = np.empty((len(corpus), len(curr_metas) + 1), dtype=object)
                for did in range(len(corpus)):
                    for mid in range(len(curr_metas)):
                        new_metas[did, mid] = corpus.metas[did, mid]
                    new_metas[did, len(curr_metas)] = doc_sentiment_json[did]
                enriched_corpus = Corpus.from_numpy(new_domain, corpus.X, corpus.Y, new_metas, text_features=corpus.text_features)
        except Exception:
            enriched_corpus = corpus

    return ent_table, ment_table, enriched_corpus
