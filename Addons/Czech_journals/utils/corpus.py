import re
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
    date_candidates = [
        'date_published', 'date', 'datetime', 'date_time', 'datum',
        'published', 'published_date', 'publish_date', 'published_at',
        'time', 'timestamp', 'scraped_at', 'created', 'cas', 'den'
    ]
    date_var = find_corpus_variable(all_vars, date_candidates)
    if not date_var:
        for v in all_vars:
            if getattr(v, "is_time", False):
                date_var = v
                break
    if not date_var:
        for v in all_vars:
            v_lower = v.name.lower()
            if any(term in v_lower for term in ('date', 'datum', 'publish', 'scraped', 'created')):
                date_var = v
                break
    v_info["date"] = date_var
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
    v_info["theme_label"] = find_corpus_variable(all_vars, ['theme_label'])
    v_info["awareness_score"] = find_corpus_variable(all_vars, ['awareness_score'])
    v_info["max_awareness"] = find_corpus_variable(all_vars, ['max_awareness'])
    v_info["strength_ratio"] = find_corpus_variable(all_vars, ['strength_ratio'])
    v_info["main_mentions"] = find_corpus_variable(all_vars, ['main_mentions'])
    v_info["partial_mentions"] = find_corpus_variable(all_vars, ['partial_mentions'])
    v_info["unique_sources"] = find_corpus_variable(all_vars, ['unique_sources'])
    return v_info


_UNUSABLE_COL_NAMES = {
    "url", "link", "source_url", "adresa",
    "id", "uid", "theme_id", "cluster_id",
    "title", "headline", "nadpis", "titulek", "canonical_title",
    "perex", "lead", "abstract", "summary", "anotace",
    "body", "full_content", "content", "text", "clanek", "obsah",
    "filtered_content", "cleaned_text", "cleaned_content",
    "tagged_content", "tokens_json", "lemmatized_content",
    "topics", "topics_json",
    "ner_json", "entities_json", "sentiment_json", "entity_sentiment_json",
}


def discover_usable_domain_targets(corpus, v_info=None, allow_continuous=True):
    if corpus is None or len(corpus) == 0:
        return []

    from Orange.data import ContinuousVariable, DiscreteVariable, StringVariable, TimeVariable

    known_names = set()
    if v_info:
        for k, var in v_info.items():
            if var is not None and k != "author":
                known_names.add(var.name)

    all_vars = list(corpus.domain.variables) + list(corpus.domain.metas)
    sample_n = min(len(corpus), 300)
    candidates = []

    for var in all_vars:
        if isinstance(var, TimeVariable):
            continue
        if var.name in known_names:
            continue
        if var.name.lower() in _UNUSABLE_COL_NAMES:
            continue

        if isinstance(var, ContinuousVariable):
            if not allow_continuous:
                continue
            vals = set()
            for i in range(sample_n):
                val = get_instance_value(corpus[i], var, None)
                if val is not None:
                    vals.add(float(val))
            if len(vals) < 2:
                continue
            candidates.append((3, -len(vals), var.name.lower(), f"COL::{var.name}", f"{var.name} (Numeric)"))
            continue

        if isinstance(var, DiscreteVariable):
            vals = set()
            for i in range(sample_n):
                val = get_instance_value(corpus[i], var, None)
                if val is not None and str(val).strip():
                    vals.add(str(val).strip())
            n_u = len(vals)
            if n_u < 2 or n_u > 80:
                continue
            tier = 0 if n_u <= 30 else 2
            candidates.append((tier, n_u, var.name.lower(), f"COL::{var.name}", var.name))
            continue

        if isinstance(var, StringVariable):
            vals = []
            distinct = set()
            has_json = False
            for i in range(sample_n):
                val = get_instance_value(corpus[i], var, None)
                if val is not None:
                    s = str(val).strip()
                    if s:
                        vals.append(s)
                        distinct.add(s)
                        if s.startswith("{") or s.startswith("["):
                            has_json = True
            if has_json or len(distinct) < 2:
                continue
            avg_len = sum(len(s) for s in vals) / max(1, len(vals))
            if avg_len > 80:
                continue
            n_u = len(distinct)
            if n_u > 40 or (n_u > 15 and n_u / max(1, len(vals)) > 0.6):
                continue
            candidates.append((1, n_u, var.name.lower(), f"COL::{var.name}", var.name))

    candidates.sort(key=lambda item: (item[0], item[1], item[2]))
    return [(key, label) for _, _, _, key, label in candidates]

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


def extract_column(corpus, var, default=None):
    if corpus is None:
        return []
    n = len(corpus)
    if not var or n == 0:
        return [default] * n
    try:
        raw_col = corpus.get_column(var)
    except Exception:
        return [get_instance_value(corpus[i], var, default) for i in range(n)]
    out = []
    for val in raw_col:
        if val is None:
            out.append(default)
            continue
        if isinstance(val, (float, np.floating)) and math.isnan(val):
            out.append(default)
            continue
        if isinstance(val, str):
            s = val.strip()
            if not s or s.lower() in ("nan", "?", "none"):
                out.append(default)
            else:
                out.append(val)
            continue
        str_val = str(val).strip()
        if not str_val or str_val.lower() in ("nan", "?", "none"):
            out.append(default)
        else:
            out.append(val)
    return out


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

def parse_date_value(val):
    if val is None:
        return None
    if hasattr(val, "is_special") and val.is_special():
        return None
    if hasattr(val, "value"):
        val = val.value
    if isinstance(val, (int, float, np.number)):
        if math.isnan(val):
            return None
        f_val = float(val)
        if f_val > 1000000000000:
            f_val /= 1000.0
        if 100000000 <= f_val <= 4000000000:
            try:
                dt = pd.to_datetime(f_val, unit='s')
                if getattr(dt, "tz", None) is not None:
                    dt = dt.tz_localize(None)
                return dt
            except Exception:
                pass
    s = str(val).strip()
    if not s or s.lower() in ("nan", "?", "none", "null", "unknown", ""):
        return None
    s_cleaned = re.sub(r'(\d+)\.\s*(\d+)\.\s*(\d{4})', r'\1.\2.\3', s)
    is_iso = bool(re.match(r'^\d{4}-\d{2}-\d{2}', s_cleaned))
    try:
        dt = pd.to_datetime(s_cleaned, dayfirst=not is_iso)
        if getattr(dt, "tz", None) is not None:
            dt = dt.tz_localize(None)
        return dt
    except Exception:
        pass
    try:
        dt = pd.to_datetime(s)
        if getattr(dt, "tz", None) is not None:
            dt = dt.tz_localize(None)
        return dt
    except Exception:
        pass
    try:
        import dateutil.parser
        dt_obj = dateutil.parser.parse(s_cleaned, dayfirst=True)
        dt = pd.to_datetime(dt_obj)
        if getattr(dt, "tz", None) is not None:
            dt = dt.tz_localize(None)
        return dt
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
