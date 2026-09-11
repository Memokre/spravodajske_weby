import json
import math
import pandas as pd
import numpy as np
from typing import Dict, Any, Optional, List

POLARITY_PALETTE = {
    "positive": "#10B981",
    "neutral": "#64748B",
    "negative": "#EF4444",
    "Positive": "#10B981",
    "Neutral": "#64748B",
    "Negative": "#EF4444"
}

EMOTION_PALETTE = {
    "joy": "#F59E0B",
    "sadness": "#3B82F6",
    "anger": "#EF4444",
    "fear": "#8B5CF6",
    "disgust": "#84CC16",
    "neutral": "#94A3B8",
    "Joy": "#F59E0B",
    "Sadness": "#3B82F6",
    "Anger": "#EF4444",
    "Fear": "#8B5CF6",
    "Disgust": "#84CC16",
    "Neutral": "#94A3B8"
}

NER_PALETTE = {
    "Person": "#6366F1",
    "Organization": "#0284C7",
    "Location": "#10B981",
    "Misc": "#F97316"
}

UNIVERSAL_PALETTE = [
    "#3B82F6", "#10B981", "#F59E0B", "#EF4444",
    "#8B5CF6", "#EC4899", "#06B6D4", "#F97316",
    "#14B8A6", "#6366F1", "#84CC16", "#E11D48",
    "#0EA5E9", "#D97706", "#A855F7", "#64748B"
]

def find_corpus_variable(all_vars, candidates):
    var_names = [v.name for v in all_vars]
    for c in candidates:
        if c in var_names:
            return all_vars[var_names.index(c)]
    lowers = [n.lower() for n in var_names]
    for c in candidates:
        if c.lower() in lowers:
            return all_vars[lowers.index(c.lower())]
    return None

def detect_corpus_attributes(corpus) -> Dict[str, Any]:
    if not corpus:
        return {}
    all_vars = corpus.domain.variables + corpus.domain.metas
    v_info = {}
    v_info["title"] = find_corpus_variable(all_vars, ['title', 'nadpis'])
    v_info["source"] = find_corpus_variable(all_vars, ['source', 'zdroj', 'domain'])
    v_info["author"] = find_corpus_variable(all_vars, ['author', 'autor', 'by'])
    v_info["date"] = find_corpus_variable(all_vars, ['date_published', 'date', 'datum', 'published', 'time', 'created'])
    v_info["body"] = find_corpus_variable(all_vars, ['full_content', 'filtered_content', 'text', 'content', 'body', 'obsah', 'clanek'])
    v_info["topics"] = find_corpus_variable(all_vars, ['TOPICS', 'topics_json', 'topics'])
    v_info["sentiment_json"] = find_corpus_variable(all_vars, ['SENTIMENT_JSON', 'sentiment_json'])
    v_info["pol_var"] = find_corpus_variable(all_vars, ['Polarity', 'polarity'])
    v_info["p_pos"] = find_corpus_variable(all_vars, ['P_positive', 'p_positive'])
    v_info["p_neu"] = find_corpus_variable(all_vars, ['P_neutral', 'p_neutral'])
    v_info["p_neg"] = find_corpus_variable(all_vars, ['P_negative', 'p_negative'])
    v_info["emo_var"] = find_corpus_variable(all_vars, ['Emotion', 'emotion'])
    v_info["p_joy"] = find_corpus_variable(all_vars, ['P_joy', 'p_joy'])
    v_info["p_sad"] = find_corpus_variable(all_vars, ['P_sadness', 'p_sadness'])
    v_info["p_ang"] = find_corpus_variable(all_vars, ['P_anger', 'p_anger'])
    v_info["p_fear"] = find_corpus_variable(all_vars, ['P_fear', 'p_fear'])
    v_info["p_disg"] = find_corpus_variable(all_vars, ['P_disgust', 'p_disgust'])
    v_info["p_neu_emo"] = find_corpus_variable(all_vars, ['P_neutral_emotion', 'p_neutral_emotion'])
    v_info["ner_per"] = find_corpus_variable(all_vars, ['NER_PER', 'entities_person', 'ner_per'])
    v_info["ner_org"] = find_corpus_variable(all_vars, ['NER_ORG', 'entities_org', 'ner_org'])
    v_info["ner_loc"] = find_corpus_variable(all_vars, ['NER_LOC', 'entities_loc', 'ner_loc'])
    v_info["ner_misc"] = find_corpus_variable(all_vars, ['NER_MISC', 'entities_misc', 'ner_misc'])
    v_info["ner_json"] = find_corpus_variable(all_vars, ['NER_JSON', 'entities_json', 'ner_json'])
    return v_info

def get_instance_value(inst, var, default=None):
    if inst is None or not var:
        return default
    try:
        val = inst[var]
    except Exception:
        return default
    if val is None:
        return default
    if hasattr(val, "is_special") and val.is_special():
        return default
    if isinstance(val, float) and math.isnan(val):
        return default
    str_val = str(val).strip()
    if not str_val or str_val.lower() in ("nan", "?", "none"):
        return default
    return val

def parse_date_value(val):
    if val is None:
        return None
    s = str(val).strip()
    if not s or s.lower() in ("nan", "?", "none"):
        return None
    try:
        if s.replace('.', '', 1).isdigit() and float(s) > 100000000:
            return pd.to_datetime(float(s), unit='s')
        return pd.to_datetime(s)
    except Exception:
        return None

def parse_sentiment_json(inst, var_sentiment_json):
    val = get_instance_value(inst, var_sentiment_json)
    if not val:
        return None
    try:
        return json.loads(str(val))
    except Exception:
        return None

def split_ner_tokens(val_str) -> List[str]:
    if not val_str:
        return []
    if hasattr(val_str, "is_special") and val_str.is_special():
        return []
    raw = str(val_str).strip()
    if not raw or raw.lower() in ("nan", "?", "none"):
        return []
    return [p.strip() for p in raw.split(",") if p.strip() and p.strip().lower() not in ("?", "nan", "none") and len(p.strip()) > 1]
