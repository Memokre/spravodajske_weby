import math
import re
import numpy as np


def temperature_scale_dict(probs, temperature):
    if not probs:
        return {}
    t_val = max(0.05, float(temperature))
    if abs(t_val - 1.0) < 1e-6:
        return dict(probs)
    keys = list(probs.keys())
    vals = np.array([max(1e-9, float(probs.get(k, 0.0))) for k in keys], dtype=float)
    logits = np.log(vals) / t_val
    logits -= np.max(logits)
    exp_v = np.exp(logits)
    norm = exp_v / np.sum(exp_v)
    return {k: round(float(v), 4) for k, v in zip(keys, norm)}


def apply_prior_correction(probs, neutral_prior_boost=1.0):
    if not probs:
        return {}
    boost = max(0.1, float(neutral_prior_boost))
    if abs(boost - 1.0) < 1e-6:
        return dict(probs)
    adjusted = {k: max(0.0, float(v)) for k, v in probs.items()}
    if "neutral" in adjusted:
        adjusted["neutral"] *= boost
    total = sum(adjusted.values())
    if total <= 0.0 or not math.isfinite(total):
        return dict(probs)
    return {k: round(v / total, 4) for k, v in adjusted.items()}


def compute_subjectivity_score(text, evidence=None):
    if not text:
        return 0.0
    tokens = re.findall(r"[a-záčďéěíňóřšťúůýž]+", text.lower())
    if not tokens:
        return 0.0
    excl_q = text.count("!") + text.count("?")
    punct_density = min(1.0, excl_q / max(1, len(tokens) / 30.0))
    disp = float(evidence.get("std", 0.0)) if evidence else 0.0
    abs_mean = abs(float(evidence.get("mean", 0.0))) if evidence else 0.0
    cov = float(evidence.get("coverage", 0.0)) if evidence else 0.0
    score = 0.45 * min(1.0, disp * 3.0) + 0.35 * min(1.0, abs_mean * 2.0) + 0.15 * punct_density + 0.05 * min(1.0, cov * 20.0)
    return round(float(min(1.0, score)), 4)


def postprocess_polarity_record(
    pol_data,
    temperature=1.0,
    neutral_prior_boost=1.0,
    uncertain_threshold=0.0,
    use_subjectivity_filter=False,
    subjectivity_threshold=0.15,
    subjectivity_score=None,
):
    raw_probs = dict(pol_data.get("probs") or {})
    if not raw_probs:
        lbl = pol_data.get("label", "neutral")
        raw_probs = {"positive": 0.0, "neutral": 0.0, "negative": 0.0}
        if lbl in raw_probs:
            raw_probs[lbl] = 1.0
        else:
            raw_probs["neutral"] = 1.0

    scaled = temperature_scale_dict(raw_probs, temperature)
    adjusted = apply_prior_correction(scaled, neutral_prior_boost)

    if use_subjectivity_filter and subjectivity_score is not None:
        if float(subjectivity_score) < float(subjectivity_threshold):
            n_prob = max(0.65, adjusted.get("neutral", 0.0))
            rem = max(0.0, 1.0 - n_prob)
            p_pos = adjusted.get("positive", 0.0)
            p_neg = adjusted.get("negative", 0.0)
            p_sum = p_pos + p_neg
            if p_sum > 0:
                adjusted = {
                    "positive": round(rem * (p_pos / p_sum), 4),
                    "neutral": round(n_prob, 4),
                    "negative": round(rem * (p_neg / p_sum), 4),
                }
            else:
                adjusted = {"positive": 0.0, "neutral": 1.0, "negative": 0.0}
            return {
                "label": "neutral",
                "score": round(float(adjusted.get("positive", 0.0) - adjusted.get("negative", 0.0)), 4),
                "probs": adjusted,
                "filtered_objective": True,
            }

    best_lbl = max(("positive", "neutral", "negative"), key=lambda k: adjusted.get(k, 0.0))
    max_p = float(adjusted.get(best_lbl, 0.0))
    if uncertain_threshold > 0.0 and max_p < float(uncertain_threshold):
        best_lbl = "uncertain/mixed"

    score = round(float(adjusted.get("positive", 0.0) - adjusted.get("negative", 0.0)), 4)
    return {
        "label": best_lbl,
        "score": score,
        "probs": adjusted,
        "filtered_objective": False,
    }


def compute_ece(probs_matrix, y_true, n_bins=10):
    if len(y_true) == 0:
        return 0.0
    confidences = np.max(probs_matrix, axis=1)
    predictions = np.argmax(probs_matrix, axis=1)
    accuracies = (predictions == y_true).astype(float)
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    for i in range(n_bins):
        mask = (confidences > bins[i]) & (confidences <= bins[i + 1])
        if np.any(mask):
            ece += (np.sum(mask) / len(y_true)) * abs(float(np.mean(accuracies[mask])) - float(np.mean(confidences[mask])))
    return float(ece)
