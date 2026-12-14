import json
import math
import numpy as np

POLARITY_KEYS = ["positive", "neutral", "negative"]
EMOTION_KEYS = ["joy", "sadness", "anger", "fear", "disgust", "neutral"]

from Addons.Czech_journals.utils.corpus import find_corpus_variable as find_variable

def detect_sentiment_variables(corpus):
    if not corpus:
        return {}
    all_vars = list(corpus.domain.variables) + list(corpus.domain.metas)
    v_info = {}
    v_info["sentiment_json"] = find_variable(all_vars, ["SENTIMENT_JSON", "sentiment_json"])
    v_info["pol_var"] = find_variable(all_vars, ["Polarity", "polarity"])
    v_info["pol_score_var"] = find_variable(all_vars, ["Polarity_Score", "polarity_score"])
    v_info["p_pos"] = find_variable(all_vars, ["P_positive", "p_positive"])
    v_info["p_neu"] = find_variable(all_vars, ["P_neutral", "p_neutral"])
    v_info["p_neg"] = find_variable(all_vars, ["P_negative", "p_negative"])
    v_info["emo_var"] = find_variable(all_vars, ["Emotion", "emotion"])
    v_info["emo_score_var"] = find_variable(all_vars, ["Emotion_Score", "emotion_score"])
    v_info["p_joy"] = find_variable(all_vars, ["P_joy", "p_joy"])
    v_info["p_sad"] = find_variable(all_vars, ["P_sadness", "p_sadness"])
    v_info["p_ang"] = find_variable(all_vars, ["P_anger", "p_anger"])
    v_info["p_fear"] = find_variable(all_vars, ["P_fear", "p_fear"])
    v_info["p_disg"] = find_variable(all_vars, ["P_disgust", "p_disgust"])
    v_info["p_neu_emo"] = find_variable(all_vars, ["P_neutral_emotion", "p_neutral_emotion"])
    return v_info

def get_row_value(row, var):
    if not var:
        return None
    val = row[var]
    if isinstance(val, float) and math.isnan(val):
        return None
    s = str(val).strip()
    if not s or s == "nan" or s == "Unknown":
        return None
    return val

def extract_sentiment_records(corpus, is_stopped_cb=None):
    if not corpus or len(corpus) == 0:
        empty_stats = {
            "total": 0,
            "has_polarity_data": False,
            "has_emotion_data": False,
            "polarity": {k: {"count": 0, "percent": 0.0, "avg_prob": 0.0, "median_prob": 0.50} for k in POLARITY_KEYS},
            "emotion": {k: {"count": 0, "percent": 0.0, "avg_prob": 0.0, "median_prob": 0.50} for k in EMOTION_KEYS}
        }
        return [], empty_stats

    v_info = detect_sentiment_variables(corpus)
    records = []
    total = len(corpus)

    has_global_polarity = False
    has_global_emotion = False

    pol_counts = {k: 0 for k in POLARITY_KEYS}
    pol_prob_sums = {k: 0.0 for k in POLARITY_KEYS}
    pol_vals = {k: [] for k in POLARITY_KEYS}

    emo_counts = {k: 0 for k in EMOTION_KEYS}
    emo_prob_sums = {k: 0.0 for k in EMOTION_KEYS}
    emo_vals = {k: [] for k in EMOTION_KEYS}

    for row in corpus:
        if is_stopped_cb and is_stopped_cb():
            return [], {}
        rec = {
            "has_polarity": False,
            "polarity_label": None,
            "polarity_score": 0.0,
            "polarity_probs": {k: 0.0 for k in POLARITY_KEYS},
            "has_emotion": False,
            "emotion_label": None,
            "emotion_score": 0.0,
            "emotion_probs": {k: 0.0 for k in EMOTION_KEYS}
        }

        from Addons.Czech_journals.utils.corpus import parse_sentiment_json
        parsed_json = parse_sentiment_json(row, v_info.get("sentiment_json"))

        if parsed_json and isinstance(parsed_json, dict):
            if "polarity" in parsed_json and isinstance(parsed_json["polarity"], dict):
                p_dict = parsed_json["polarity"]
                lbl = str(p_dict.get("label", "")).lower()
                if lbl in POLARITY_KEYS:
                    rec["has_polarity"] = True
                    rec["polarity_label"] = lbl
                    rec["polarity_score"] = float(p_dict.get("score", 0.0))
                    probs = p_dict.get("probs", {})
                    if isinstance(probs, dict):
                        for k in POLARITY_KEYS:
                            rec["polarity_probs"][k] = float(probs.get(k, 0.0))

            if "emotion" in parsed_json and isinstance(parsed_json["emotion"], dict):
                e_dict = parsed_json["emotion"]
                lbl = str(e_dict.get("label", "")).lower()
                if lbl in EMOTION_KEYS:
                    rec["has_emotion"] = True
                    rec["emotion_label"] = lbl
                    rec["emotion_score"] = float(e_dict.get("score", 0.0))
                    probs = e_dict.get("probs", {})
                    if isinstance(probs, dict):
                        for k in EMOTION_KEYS:
                            rec["emotion_probs"][k] = float(probs.get(k, 0.0))

        if not rec["has_polarity"]:
            p_val = get_row_value(row, v_info.get("pol_var"))
            if p_val is not None:
                lbl = str(p_val).strip().lower()
                if lbl in POLARITY_KEYS:
                    rec["has_polarity"] = True
                    rec["polarity_label"] = lbl
                    sc_val = get_row_value(row, v_info.get("pol_score_var"))
                    if sc_val is not None:
                        try:
                            rec["polarity_score"] = float(sc_val)
                        except Exception:
                            rec["polarity_score"] = 1.0
                    else:
                        rec["polarity_score"] = 1.0

                    pos_val = get_row_value(row, v_info.get("p_pos"))
                    neu_val = get_row_value(row, v_info.get("p_neu"))
                    neg_val = get_row_value(row, v_info.get("p_neg"))
                    if pos_val is not None and neu_val is not None and neg_val is not None:
                        try:
                            rec["polarity_probs"]["positive"] = float(pos_val)
                            rec["polarity_probs"]["neutral"] = float(neu_val)
                            rec["polarity_probs"]["negative"] = float(neg_val)
                        except Exception:
                            rec["polarity_probs"][lbl] = rec["polarity_score"]
                    else:
                        rec["polarity_probs"][lbl] = rec["polarity_score"]
            if not rec["has_polarity"]:
                pos_val = get_row_value(row, v_info.get("p_pos"))
                neu_val = get_row_value(row, v_info.get("p_neu"))
                neg_val = get_row_value(row, v_info.get("p_neg"))
                if pos_val is not None or neu_val is not None or neg_val is not None:
                    try:
                        rec["polarity_probs"]["positive"] = float(pos_val) if pos_val is not None else 0.0
                        rec["polarity_probs"]["neutral"] = float(neu_val) if neu_val is not None else 0.0
                        rec["polarity_probs"]["negative"] = float(neg_val) if neg_val is not None else 0.0
                        best_pol = max(POLARITY_KEYS, key=lambda k: rec["polarity_probs"][k])
                        rec["has_polarity"] = True
                        rec["polarity_label"] = best_pol
                        rec["polarity_score"] = rec["polarity_probs"][best_pol]
                    except Exception:
                        pass

        if not rec["has_emotion"]:
            e_val = get_row_value(row, v_info.get("emo_var"))
            if e_val is not None:
                lbl = str(e_val).strip().lower()
                if lbl in EMOTION_KEYS:
                    rec["has_emotion"] = True
                    rec["emotion_label"] = lbl
                    sc_val = get_row_value(row, v_info.get("emo_score_var"))
                    if sc_val is not None:
                        try:
                            rec["emotion_score"] = float(sc_val)
                        except Exception:
                            rec["emotion_score"] = 1.0
                    else:
                        rec["emotion_score"] = 1.0

                    p_map = {
                        "joy": v_info.get("p_joy"),
                        "sadness": v_info.get("p_sad"),
                        "anger": v_info.get("p_ang"),
                        "fear": v_info.get("p_fear"),
                        "disgust": v_info.get("p_disg"),
                        "neutral": v_info.get("p_neu_emo")
                    }
                    extracted_any = False
                    for ek, evar in p_map.items():
                        ev = get_row_value(row, evar)
                        if ev is not None:
                            try:
                                rec["emotion_probs"][ek] = float(ev)
                                extracted_any = True
                            except Exception:
                                pass
                    if not extracted_any:
                        rec["emotion_probs"][lbl] = rec["emotion_score"]

        if rec["has_polarity"]:
            has_global_polarity = True
            pol_counts[rec["polarity_label"]] += 1
            for k in POLARITY_KEYS:
                p_val = rec["polarity_probs"].get(k, 0.0)
                pol_prob_sums[k] += p_val
                pol_vals[k].append(p_val)
            sorted_p = sorted(POLARITY_KEYS, key=lambda k: rec["polarity_probs"].get(k, 0.0), reverse=True)
            if rec["polarity_label"] and rec["polarity_probs"].get(sorted_p[0], 0.0) == 0.0:
                sorted_p.remove(rec["polarity_label"])
                sorted_p.insert(0, rec["polarity_label"])
            rec["top_polarities"] = sorted_p
        else:
            rec["top_polarities"] = []

        if rec["has_emotion"]:
            has_global_emotion = True
            emo_counts[rec["emotion_label"]] += 1
            for k in EMOTION_KEYS:
                e_val = rec["emotion_probs"].get(k, 0.0)
                emo_prob_sums[k] += e_val
                emo_vals[k].append(e_val)
            sorted_e = sorted(EMOTION_KEYS, key=lambda k: rec["emotion_probs"].get(k, 0.0), reverse=True)
            if rec["emotion_label"] and rec["emotion_probs"].get(sorted_e[0], 0.0) == 0.0:
                sorted_e.remove(rec["emotion_label"])
                sorted_e.insert(0, rec["emotion_label"])
            rec["top_emotions"] = sorted_e
        else:
            rec["top_emotions"] = []

        records.append(rec)

    stats = {
        "total": total,
        "has_polarity_data": has_global_polarity,
        "has_emotion_data": has_global_emotion,
        "polarity": {},
        "emotion": {}
    }

    pol_labeled = sum(pol_counts.values())
    for k in POLARITY_KEYS:
        cnt = pol_counts[k]
        pct = (cnt / pol_labeled * 100.0) if pol_labeled > 0 else 0.0
        p_list = pol_vals[k]
        avg_p = (pol_prob_sums[k] / pol_labeled) if pol_labeled > 0 else 0.0
        med_p = float(np.median(p_list)) if p_list else 0.0
        stats["polarity"][k] = {
            "count": cnt,
            "percent": round(pct, 1),
            "avg_prob": round(avg_p, 2),
            "median_prob": round(med_p, 2)
        }

    emo_labeled = sum(emo_counts.values())
    for k in EMOTION_KEYS:
        cnt = emo_counts[k]
        pct = (cnt / emo_labeled * 100.0) if emo_labeled > 0 else 0.0
        e_list = emo_vals[k]
        avg_p = (emo_prob_sums[k] / emo_labeled) if emo_labeled > 0 else 0.0
        med_p = float(np.median(e_list)) if e_list else 0.0
        stats["emotion"][k] = {
            "count": cnt,
            "percent": round(pct, 1),
            "avg_prob": round(avg_p, 2),
            "median_prob": round(med_p, 2)
        }

    return records, stats

def evaluate_sentiment_filter(records, polarity_rules, emotion_rules, combination_mode=0, polarity_match_mode=0, emotion_match_mode=None, exclude_unlabeled=False, is_stopped_cb=None):
    if emotion_match_mode is None:
        emotion_match_mode = polarity_match_mode

    matching_indices = []
    opposite_indices = []

    active_pol = {k: v for k, v in polarity_rules.items() if v.get("rule", "none") != "none"}
    active_emo = {k: v for k, v in emotion_rules.items() if v.get("rule", "none") != "none"}

    for idx, rec in enumerate(records):
        if is_stopped_cb and is_stopped_cb():
            return [], []
        has_pol = rec["has_polarity"]
        has_emo = rec["has_emotion"]

        if exclude_unlabeled:
            if active_pol and not has_pol:
                opposite_indices.append(idx)
                continue
            if active_emo and not has_emo:
                opposite_indices.append(idx)
                continue
            if not active_pol and not active_emo and not has_pol and not has_emo:
                opposite_indices.append(idx)
                continue

        if not active_pol:
            pol_match = True
        else:
            pol_results = []
            for key, rinfo in active_pol.items():
                rule = rinfo.get("rule", "none")
                if rule in ("top", "dominant"):
                    top_x = rinfo.get("top_x", 1)
                    if top_x == 1 and rec.get("polarity_label"):
                        m = rec["polarity_label"] == key
                    else:
                        top_list = rec.get("top_polarities", [])
                        m = (key in top_list[:top_x]) and (rec.get("polarity_label") == key or rec["polarity_probs"].get(key, 0.0) > 0)
                elif rule == "prob":
                    m = rec["polarity_probs"].get(key, 0.0) >= rinfo.get("min_prob", 0.50)
                else:
                    m = False
                pol_results.append(m)

            if polarity_match_mode == 0:
                pol_match = any(pol_results)
            else:
                pol_match = all(pol_results)

        if not active_emo:
            emo_match = True
        else:
            emo_results = []
            for key, rinfo in active_emo.items():
                rule = rinfo.get("rule", "none")
                if rule in ("top", "dominant"):
                    top_x = rinfo.get("top_x", 1)
                    if top_x == 1 and rec.get("emotion_label"):
                        m = rec["emotion_label"] == key
                    else:
                        top_list = rec.get("top_emotions", [])
                        m = (key in top_list[:top_x]) and (rec.get("emotion_label") == key or rec["emotion_probs"].get(key, 0.0) > 0)
                elif rule == "prob":
                    m = rec["emotion_probs"].get(key, 0.0) >= rinfo.get("min_prob", 0.50)
                else:
                    m = False
                emo_results.append(m)

            if emotion_match_mode == 0:
                emo_match = any(emo_results)
            else:
                emo_match = all(emo_results)

        if not active_pol and not active_emo:
            is_match = True
        elif active_pol and not active_emo:
            is_match = pol_match
        elif active_emo and not active_pol:
            is_match = emo_match
        else:
            if combination_mode == 0:
                is_match = pol_match and emo_match
            else:
                is_match = pol_match or emo_match

        if is_match:
            matching_indices.append(idx)
        else:
            opposite_indices.append(idx)

    return matching_indices, opposite_indices
