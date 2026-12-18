import json
import os
from collections import defaultdict
import numpy as np

LABEL_MAP = {0: "negative", 1: "neutral", 2: "positive"}


def resolve_polarity_label_map(model_dir=None, model_config=None):
    raw_map = getattr(model_config, "id2label", None) if model_config is not None else None
    if not raw_map and model_dir:
        cfg_path = os.path.join(model_dir, "config.json")
        if os.path.isfile(cfg_path):
            try:
                with open(cfg_path, "r", encoding="utf-8") as f:
                    raw_map = json.load(f).get("id2label")
            except Exception:
                raw_map = None
    if not raw_map or not isinstance(raw_map, dict):
        return dict(LABEL_MAP)
    first_val = str(next(iter(raw_map.values()))).lower()
    if "label_" in first_val:
        return dict(LABEL_MAP)
    mapped = {}
    for k, v in raw_map.items():
        try:
            idx = int(k)
        except Exception:
            continue
        val_str = str(v).lower()
        if "pos" in val_str:
            mapped[idx] = "positive"
        elif "neg" in val_str:
            mapped[idx] = "negative"
        elif "neu" in val_str:
            mapped[idx] = "neutral"
        else:
            mapped[idx] = val_str
    return mapped or dict(LABEL_MAP)


def infer_sentiment_batch(clauses, session, tokenizer, max_len=256, batch_size=32, label_map=None):
    if not clauses:
        return []
    active_map = label_map or LABEL_MAP
    inv_map = {lbl: idx for idx, lbl in active_map.items()}
    neg_idx = inv_map.get("negative", 0)
    neu_idx = inv_map.get("neutral", 1)
    pos_idx = inv_map.get("positive", 2)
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
            p_neg = float(p[neg_idx]) if neg_idx < len(p) else 0.0
            p_neu = float(p[neu_idx]) if neu_idx < len(p) else 0.0
            p_pos = float(p[pos_idx]) if pos_idx < len(p) else 0.0
            polarity_score = p_pos - p_neg
            results.append({
                "label": active_map.get(best_idx, f"class_{best_idx}"),
                "polarity_score": round(polarity_score, 4),
                "p_neg": round(p_neg, 4),
                "p_neu": round(p_neu, 4),
                "p_pos": round(p_pos, 4)
            })
    return results

def aggregate_entity_sentiment(mentions_records, macro=True, prior_m=5.0):
    if not mentions_records:
        return []

    all_scores = [m["polarity_score"] for m in mentions_records]
    corpus_prior = float(np.mean(all_scores)) if all_scores else 0.0

    grouped = defaultdict(list)
    for m in mentions_records:
        grouped[m["entity"]].append(m)

    aggregated = []
    for ename, group in grouped.items():
        etype = group[0].get("type", "")
        scores = [m["polarity_score"] for m in group]
        mentions_count = len(scores)

        doc_groups = defaultdict(list)
        doc_conf_groups = defaultdict(list)
        for m in group:
            doc_key = m.get("url") or str(m.get("doc_id", ""))
            doc_groups[doc_key].append(m["polarity_score"])
            conf = max(
                float(m.get("p_neg", 0.0)),
                float(m.get("p_neu", 0.0)),
                float(m.get("p_pos", 0.0)),
            )
            if conf <= 0.0:
                conf = 1.0
            doc_conf_groups[doc_key].append((m["polarity_score"], conf))

        articles_count = len(doc_groups)

        if macro:
            doc_averages = [float(np.mean(vals)) for vals in doc_groups.values()]
            avg_polarity = float(np.mean(doc_averages))
            doc_conf_avgs = []
            for pairs in doc_conf_groups.values():
                w_sum = sum(w for _, w in pairs)
                if w_sum > 0:
                    doc_conf_avgs.append(sum(s * w for s, w in pairs) / w_sum)
                else:
                    doc_conf_avgs.append(float(np.mean([s for s, _ in pairs])))
            conf_net = float(np.mean(doc_conf_avgs)) if doc_conf_avgs else avg_polarity
        else:
            avg_polarity = float(np.mean(scores))
            conf_net = avg_polarity

        shrunk_net = (mentions_count * conf_net + prior_m * corpus_prior) / (mentions_count + prior_m)
        pos_share = sum(1 for m in group if m.get("polarity_label") == "positive") / mentions_count
        neg_share = sum(1 for m in group if m.get("polarity_label") == "negative") / mentions_count
        neu_share = sum(1 for m in group if m.get("polarity_label") == "neutral") / mentions_count
        subj_rate = 1.0 - neu_share
        dispersion = float(np.std(scores)) if mentions_count > 1 else 0.0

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
            "conf_net": round(conf_net, 4),
            "shrunk_net": round(shrunk_net, 4),
            "pos_share": round(pos_share, 4),
            "neu_share": round(neu_share, 4),
            "neg_share": round(neg_share, 4),
            "subjective_rate": round(subj_rate, 4),
            "dispersion": round(dispersion, 4),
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

    aggregated.sort(key=lambda x: (x["mentions"], abs(x["shrunk_net"])), reverse=True)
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
