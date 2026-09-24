from collections import defaultdict
import numpy as np

LABEL_MAP = {0: "negative", 1: "neutral", 2: "positive"}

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
        etype = group[0].get("type", "")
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
        median_polarity = float(np.median(scores))

        source_scores = [m["polarity_score"] for m in group if m.get("role") == "SOURCE"]
        target_scores = [m["polarity_score"] for m in group if m.get("role") == "TARGET"]

        mentions_source = len(source_scores)
        mentions_target = len(target_scores)

        avg_pol_source = round(float(np.mean(source_scores)), 4) if source_scores else np.nan
        avg_pol_target = round(float(np.mean(target_scores)), 4) if target_scores else np.nan

        if mentions_source > mentions_target * 1.5:
            primary_role = "SOURCE"
        elif mentions_target > mentions_source * 1.5:
            primary_role = "TARGET"
        elif mentions_source > 0 or mentions_target > 0:
            primary_role = "BALANCED"
        else:
            primary_role = "MENTION"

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
            "max_polarity": round(max_polarity, 4),
            "median_polarity": round(median_polarity, 4),
            "min_polarity": round(min_polarity, 4),
            "polarity_label": cat,
            "mentions_source": mentions_source,
            "mentions_target": mentions_target,
            "avg_polarity_source": avg_pol_source,
            "avg_polarity_target": avg_pol_target,
            "primary_role": primary_role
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
        median_pol = float(np.median(scores))

        source_scores = [m["polarity_score"] for m in group if m.get("role") == "SOURCE"]
        target_scores = [m["polarity_score"] for m in group if m.get("role") == "TARGET"]

        mentions_source = len(source_scores)
        mentions_target = len(target_scores)

        avg_pol_source = round(float(np.mean(source_scores)), 4) if source_scores else np.nan
        avg_pol_target = round(float(np.mean(target_scores)), 4) if target_scores else np.nan

        if mentions_source > mentions_target:
            art_role = "SOURCE"
        elif mentions_target > mentions_source:
            art_role = "TARGET"
        else:
            art_role = "BALANCED"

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
            "max_polarity": round(max_pol, 4),
            "median_polarity": round(median_pol, 4),
            "min_polarity": round(min_pol, 4),
            "polarity_label": cat,
            "mentions_source": mentions_source,
            "mentions_target": mentions_target,
            "avg_polarity_source": avg_pol_source,
            "avg_polarity_target": avg_pol_target,
            "primary_role": art_role
        })

    rows.sort(key=lambda x: (x.get("doc_id", 0), -x["mentions"]))
    return rows
