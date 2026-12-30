import json
import math
from collections import Counter, defaultdict
from Addons.Czech_journals.utils.corpus import (
    POLARITY_PALETTE as POLARITY_COLORS,
    EMOTION_PALETTE as EMOTION_COLORS,
    NER_PALETTE as NER_CAT_COLORS,
    UNIVERSAL_PALETTE as TOPIC_PALETTE,
    detect_corpus_attributes as detect_corpus_variables,
    discover_usable_domain_targets,
    find_corpus_variable,
    get_instance_value as get_inst_val,
    split_ner_tokens as split_ner_items,
)
from Addons.Czech_journals.widgets.common.style import P


def get_available_targets(v_info, corpus=None):
    targets = []
    if v_info.get("theme_label"):
        targets.append(("THEMES", "Dynamic Themes"))
    if v_info.get("topics"):
        targets.append(("TOPICS", "Topics"))
    has_pol = v_info.get("sentiment_json") or v_info.get("pol_var") or v_info.get("p_pos")
    if has_pol:
        targets.append(("POLARITY", "Sentiment: Polarity"))
    has_emo = v_info.get("sentiment_json") or v_info.get("emo_var") or v_info.get("p_joy")
    if has_emo:
        targets.append(("EMOTION", "Sentiment: Emotion"))
    has_ner = (
        v_info.get("ner_per")
        or v_info.get("ner_org")
        or v_info.get("ner_loc")
        or v_info.get("ner_misc")
        or v_info.get("ner_json")
    )
    if has_ner:
        targets.append(("NER", "Named Entities (NER)"))
    if v_info.get("source"):
        targets.append(("SOURCE", "News Sources"))
    if corpus is not None:
        targets.extend(discover_usable_domain_targets(corpus, v_info=v_info, allow_continuous=False))
    return targets


def parse_sentiment_json(inst, v_info):
    val = get_inst_val(inst, v_info.get("sentiment_json"))
    if not val:
        return None
    try:
        parsed = json.loads(str(val))
    except Exception:
        return None
    if isinstance(parsed, dict) and "sentiment" in parsed and isinstance(parsed["sentiment"], dict) and "polarity" not in parsed and "emotion" not in parsed:
        return parsed["sentiment"]
    return parsed


def extract_topics(corpus, v_info, mode, inst=None):
    var_topics = v_info.get("topics")
    if not var_topics:
        return []
    if mode == "ARTICLE":
        if inst is None:
            return []
        val = get_inst_val(inst, var_topics)
        if val is None:
            return []
        try:
            topics = json.loads(str(val))
            res = []
            for i, t in enumerate(topics):
                name = t.get("name", f"Topic {i+1}")
                v = float(t.get("value", 0.0))
                col = t.get("color")
                if not col:
                    col = TOPIC_PALETTE[i % len(TOPIC_PALETTE)]
                res.append({"name": name, "value": v, "color": col})
            return res
        except Exception:
            return []

    topic_sums = {}
    topic_colors = {}
    topic_articles = defaultdict(set)
    for idx, row in enumerate(corpus):
        val = get_inst_val(row, var_topics)
        if not val:
            continue
        try:
            topics = json.loads(str(val))
            for i, t in enumerate(topics):
                name = t.get("name", f"Topic {i+1}")
                v = float(t.get("value", 0.0))
                if not math.isfinite(v) or v <= 0:
                    continue
                topic_sums[name] = topic_sums.get(name, 0.0) + v
                topic_articles[name].add(idx)
                if name not in topic_colors:
                    col = t.get("color")
                    if not col:
                        col = TOPIC_PALETTE[len(topic_colors) % len(TOPIC_PALETTE)]
                    topic_colors[name] = col
        except Exception:
            pass
    total = sum(topic_sums.values())
    if not math.isfinite(total) or total <= 0:
        return []
    res = [
        {
            "name": name,
            "value": val / total,
            "color": topic_colors.get(name, TOPIC_PALETTE[0]),
            "count": len(topic_articles[name]),
            "article_indices": sorted(topic_articles[name]),
        }
        for name, val in topic_sums.items()
    ]
    res.sort(key=lambda x: x["value"], reverse=True)
    return res


def extract_polarity(corpus, v_info, mode, sub_mode, inst=None):
    order = ["positive", "neutral", "negative"]
    if mode == "ARTICLE":
        if inst is None:
            return []
        s_json = parse_sentiment_json(inst, v_info)
        probs = {}
        if s_json and "polarity" in s_json:
            probs = s_json["polarity"].get("probs", {})
        if not probs:
            p_pos = get_inst_val(inst, v_info.get("p_pos"))
            p_neu = get_inst_val(inst, v_info.get("p_neu"))
            p_neg = get_inst_val(inst, v_info.get("p_neg"))
            if p_pos is not None and p_neu is not None and p_neg is not None:
                probs = {"positive": float(p_pos), "neutral": float(p_neu), "negative": float(p_neg)}
        if not probs:
            pol_var = v_info.get("pol_var")
            if pol_var:
                lbl = str(inst[pol_var]).lower()
                if lbl in POLARITY_COLORS:
                    probs = {lbl: 1.0}
        clean_probs = {k: max(0.0, float(probs.get(k, 0.0))) for k in order if math.isfinite(float(probs.get(k, 0.0)))}
        total = sum(clean_probs.values())
        if not math.isfinite(total) or total <= 0:
            return []
        res = []
        for key in order:
            val = clean_probs.get(key, 0.0) / total
            res.append({"name": key.capitalize(), "value": val, "color": POLARITY_COLORS[key]})
        return res

    if sub_mode == "DOMINANT":
        counts = Counter()
        pol_articles = defaultdict(set)
        pol_var = v_info.get("pol_var")
        for idx, row in enumerate(corpus):
            lbl = None
            if pol_var:
                raw = get_inst_val(row, pol_var)
                if raw:
                    lbl = str(raw).lower()
            if not lbl:
                s_json = parse_sentiment_json(row, v_info)
                if s_json and "polarity" in s_json:
                    lbl = s_json["polarity"].get("label", "").lower()
            if lbl in POLARITY_COLORS:
                counts[lbl] += 1
                pol_articles[lbl].add(idx)
        total = sum(counts.values())
        if total <= 0:
            return []
        return [
            {
                "name": key.capitalize(),
                "value": counts[key] / total,
                "color": POLARITY_COLORS[key],
                "count": counts[key],
                "article_indices": sorted(pol_articles[key]),
            }
            for key in order
        ]

    prob_sums = {"positive": 0.0, "neutral": 0.0, "negative": 0.0}
    pol_articles = defaultdict(set)
    valid_rows = 0
    for idx, row in enumerate(corpus):
        s_json = parse_sentiment_json(row, v_info)
        p = {}
        if s_json and "polarity" in s_json:
            p = s_json["polarity"].get("probs", {})
        if not p and v_info.get("p_pos"):
            p_pos = get_inst_val(row, v_info.get("p_pos"))
            p_neu = get_inst_val(row, v_info.get("p_neu"))
            p_neg = get_inst_val(row, v_info.get("p_neg"))
            if p_pos is not None and p_neu is not None and p_neg is not None:
                p = {"positive": float(p_pos), "neutral": float(p_neu), "negative": float(p_neg)}
        if p:
            clean_p = {k: max(0.0, float(p.get(k, 0.0))) for k in prob_sums if math.isfinite(float(p.get(k, 0.0)))}
            total_p = sum(clean_p.values())
            if math.isfinite(total_p) and total_p > 0:
                best_k = max(prob_sums.keys(), key=lambda k: clean_p.get(k, 0.0))
                pol_articles[best_k].add(idx)
                for k in prob_sums:
                    prob_sums[k] += clean_p.get(k, 0.0) / total_p
                valid_rows += 1
    if valid_rows <= 0:
        return []
    return [
        {
            "name": key.capitalize(),
            "value": prob_sums[key] / valid_rows,
            "color": POLARITY_COLORS[key],
            "count": len(pol_articles[key]),
            "article_indices": sorted(pol_articles[key]),
        }
        for key in order
    ]


def extract_emotion(corpus, v_info, mode, sub_mode, inst=None):
    emo_keys = ["joy", "sadness", "anger", "fear", "disgust", "neutral"]
    if mode == "ARTICLE":
        if inst is None:
            return []
        s_json = parse_sentiment_json(inst, v_info)
        probs = {}
        if s_json and "emotion" in s_json:
            probs = s_json["emotion"].get("probs", {})
        if not probs:
            emo_var_map = {
                "joy": "p_joy",
                "sadness": "p_sad",
                "anger": "p_ang",
                "fear": "p_fear",
                "disgust": "p_disg",
                "neutral": "p_neu_emo",
            }
            p_dict = {}
            for k in emo_keys:
                var_key = emo_var_map.get(k, f"p_{k}")
                var_ref = v_info.get(var_key)
                if var_ref:
                    val = get_inst_val(inst, var_ref)
                    if val is not None:
                        p_dict[k] = float(val)
            if len(p_dict) >= 3:
                probs = p_dict
        if not probs:
            emo_var = v_info.get("emo_var")
            if emo_var:
                lbl = str(inst[emo_var]).lower()
                if lbl in EMOTION_COLORS:
                    probs = {lbl: 1.0}
        clean_probs = {k: max(0.0, float(probs.get(k, 0.0))) for k in emo_keys if math.isfinite(float(probs.get(k, 0.0)))}
        total = sum(clean_probs.values())
        if not math.isfinite(total) or total <= 0:
            return []
        res = []
        other_val = 0.0
        for key in emo_keys:
            val = clean_probs.get(key, 0.0) / total
            if val > 0.001:
                res.append({"name": key.capitalize(), "value": val, "color": EMOTION_COLORS[key]})
            else:
                other_val += val
        if other_val > 0.001:
            res.append({"name": "Other", "value": other_val, "color": P.SLATE_500})
        return res

    if sub_mode == "DOMINANT":
        counts = Counter()
        emo_articles = defaultdict(set)
        emo_var = v_info.get("emo_var")
        for idx, row in enumerate(corpus):
            lbl = None
            if emo_var:
                raw = get_inst_val(row, emo_var)
                if raw:
                    lbl = str(raw).lower()
            if not lbl:
                s_json = parse_sentiment_json(row, v_info)
                if s_json and "emotion" in s_json:
                    lbl = s_json["emotion"].get("label", "").lower()
            if lbl in EMOTION_COLORS:
                counts[lbl] += 1
                emo_articles[lbl].add(idx)
        total = sum(counts.values())
        if total <= 0:
            return []
        res = []
        for key in emo_keys:
            if counts[key] > 0:
                res.append({
                    "name": key.capitalize(),
                    "value": counts[key] / total,
                    "color": EMOTION_COLORS[key],
                    "count": counts[key],
                    "article_indices": sorted(emo_articles[key]),
                })
        res.sort(key=lambda x: x["value"], reverse=True)
        return res

    prob_sums = {k: 0.0 for k in emo_keys}
    emo_articles = defaultdict(set)
    valid_rows = 0
    for idx, row in enumerate(corpus):
        s_json = parse_sentiment_json(row, v_info)
        p = {}
        if s_json and "emotion" in s_json:
            p = s_json["emotion"].get("probs", {})
        if not p and v_info.get("p_joy"):
            emo_var_map = {
                "joy": "p_joy",
                "sadness": "p_sad",
                "anger": "p_ang",
                "fear": "p_fear",
                "disgust": "p_disg",
                "neutral": "p_neu_emo",
            }
            p_dict = {}
            for k in emo_keys:
                var_key = emo_var_map.get(k, f"p_{k}")
                var_ref = v_info.get(var_key)
                if var_ref:
                    val = get_inst_val(row, var_ref)
                    if val is not None:
                        p_dict[k] = float(val)
            if len(p_dict) >= 3:
                p = p_dict
        if p:
            clean_p = {k: max(0.0, float(p.get(k, 0.0))) for k in emo_keys if math.isfinite(float(p.get(k, 0.0)))}
            total_p = sum(clean_p.values())
            if math.isfinite(total_p) and total_p > 0:
                best_k = max(emo_keys, key=lambda k: clean_p.get(k, 0.0))
                emo_articles[best_k].add(idx)
                for k in emo_keys:
                    prob_sums[k] += clean_p.get(k, 0.0) / total_p
                valid_rows += 1
    if valid_rows <= 0:
        return []
    res = []
    other_val = 0.0
    for key in emo_keys:
        val = prob_sums[key] / valid_rows
        if val > 0.001:
            res.append({
                "name": key.capitalize(),
                "value": val,
                "color": EMOTION_COLORS[key],
                "count": len(emo_articles[key]),
                "article_indices": sorted(emo_articles[key]),
            })
        else:
            other_val += val
    if other_val > 0.001:
        res.append({"name": "Other", "value": other_val, "color": P.SLATE_500, "count": 0, "article_indices": []})
    res.sort(key=lambda x: x["value"], reverse=True)
    return res


def extract_ner(corpus, v_info, mode, ner_mode, top_n=10, ner_filter="ALL", inst=None):
    cat_map = {
        "Person": v_info.get("ner_per"),
        "Organization": v_info.get("ner_org"),
        "Location": v_info.get("ner_loc"),
        "Misc": v_info.get("ner_misc"),
    }
    if ner_mode == "CATEGORIES":
        counts = Counter()
        cat_articles = defaultdict(set)
        target_rows = [inst] if mode == "ARTICLE" and inst is not None else corpus
        for idx, row in enumerate(target_rows):
            for cat_name, var_ref in cat_map.items():
                if var_ref:
                    raw = get_inst_val(row, var_ref)
                    if raw:
                        items = split_ner_items(raw)
                        if items:
                            counts[cat_name] += len(items)
                            if mode != "ARTICLE":
                                cat_articles[cat_name].add(idx)
        total = sum(counts.values())
        if total <= 0:
            return []
        res = []
        for cat_name in ["Person", "Organization", "Location", "Misc"]:
            if counts[cat_name] > 0:
                entry = {
                    "name": cat_name,
                    "value": counts[cat_name] / total,
                    "color": NER_CAT_COLORS[cat_name],
                    "count": counts[cat_name],
                }
                if mode != "ARTICLE":
                    entry["article_indices"] = sorted(cat_articles[cat_name])
                res.append(entry)
        return res

    entity_counts = Counter()
    entity_articles = defaultdict(set)
    target_rows = [inst] if mode == "ARTICLE" and inst is not None else corpus
    if isinstance(ner_filter, (list, tuple, set)):
        active_cats = [c for c in ner_filter if c in cat_map]
    elif ner_filter == "ALL":
        active_cats = list(cat_map.keys())
    else:
        active_cats = [ner_filter] if ner_filter in cat_map else []
    if not active_cats:
        return []
    for idx, row in enumerate(target_rows):
        for cat_name in active_cats:
            var_ref = cat_map.get(cat_name)
            if var_ref:
                raw = get_inst_val(row, var_ref)
                if raw:
                    items = split_ner_items(raw)
                    for item in items:
                        entity_counts[item] += 1
                        if mode != "ARTICLE":
                            entity_articles[item].add(idx)
    total = sum(entity_counts.values())
    if total <= 0:
        return []
    most_common = entity_counts.most_common(top_n)
    top_names = {name for name, _ in most_common}
    res = []
    top_sum = 0
    for i, (name, cnt) in enumerate(most_common):
        top_sum += cnt
        color = TOPIC_PALETTE[i % len(TOPIC_PALETTE)]
        entry = {
            "name": name,
            "value": cnt / total,
            "color": color,
            "count": cnt,
        }
        if mode != "ARTICLE":
            entry["article_indices"] = sorted(entity_articles[name])
        res.append(entry)
    remainder = total - top_sum
    if remainder > 0:
        entry = {
            "name": "Other",
            "value": remainder / total,
            "color": P.SLATE_300,
            "count": remainder,
        }
        if mode != "ARTICLE":
            other_indices = set()
            for ename, idxs in entity_articles.items():
                if ename not in top_names:
                    other_indices.update(idxs)
            entry["article_indices"] = sorted(other_indices)
        res.append(entry)
    return res


def extract_category_column(corpus, v_info, target_type, mode, inst=None):
    if target_type == "THEMES":
        col_var = v_info.get("theme_label")
    elif target_type == "SOURCE":
        col_var = v_info.get("source")
    elif target_type.startswith("COL::"):
        all_vars = list(corpus.domain.variables) + list(corpus.domain.metas)
        col_var = find_corpus_variable(all_vars, [target_type[5:]])
    else:
        col_var = None

    if col_var is None:
        return []

    counts = Counter()
    cat_articles = defaultdict(set)
    target_rows = [inst] if mode == "ARTICLE" and inst is not None else corpus
    for idx, row in enumerate(target_rows):
        raw = get_inst_val(row, col_var)
        if raw is None:
            continue
        val = str(raw).strip()
        if not val:
            continue
        counts[val] += 1
        if mode != "ARTICLE":
            cat_articles[val].add(idx)

    total = sum(counts.values())
    if total <= 0:
        return []

    res = []
    for i, (name, cnt) in enumerate(counts.most_common()):
        entry = {
            "name": name,
            "value": cnt / total,
            "color": TOPIC_PALETTE[i % len(TOPIC_PALETTE)],
            "count": cnt,
        }
        if mode != "ARTICLE":
            entry["article_indices"] = sorted(cat_articles[name])
        res.append(entry)
    return res
