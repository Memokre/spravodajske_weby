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

def resolve_text_variable(corpus, candidates=None):
    if corpus is None or not hasattr(corpus, "domain"):
        return None
    if candidates is None:
        candidates = ['full_content', 'filtered_content', 'text', 'content', 'body', 'obsah', 'clanek']
    text_features = list(getattr(corpus, "text_features", None) or [])
    if text_features:
        found = find_corpus_variable(text_features, candidates)
        if found is not None:
            return found
        return text_features[0]
    all_vars = list(corpus.domain.variables) + list(corpus.domain.metas)
    return find_corpus_variable(all_vars, candidates)


def extract_row_text(corpus, row_idx, text_var=None):
    if corpus is None or row_idx < 0 or row_idx >= len(corpus):
        return ""
    var = text_var if text_var is not None else resolve_text_variable(corpus)
    if var is not None:
        try:
            val = corpus[row_idx, var]
            if hasattr(val, "value"):
                val = val.value
            if val is not None and not (isinstance(val, float) and np.isnan(val)):
                s = str(val).strip()
                if s and s.lower() not in ("nan", "?", "none", "null"):
                    return s
        except Exception:
            pass
    text_features = list(getattr(corpus, "text_features", None) or [])
    if text_features:
        parts = []
        for tf in text_features:
            try:
                v = corpus[row_idx, tf]
                if hasattr(v, "value"):
                    v = v.value
                if v is not None and not (isinstance(v, float) and np.isnan(v)):
                    s = str(v).strip()
                    if s and s.lower() not in ("nan", "?", "none", "null"):
                        parts.append(s)
            except Exception:
                pass
        if parts:
            return " ".join(parts)
    if hasattr(corpus, "documents"):
        try:
            docs = corpus.documents
            if docs is not None and len(docs) > row_idx:
                d = docs[row_idx]
                if d is not None:
                    s = str(d).strip()
                    if s and s.lower() not in ("nan", "?", "none", "null"):
                        return s
        except Exception:
            pass
    return ""


def require_corpus(data, allow_table=False):
    if data is None:
        return None
    try:
        from Orange.data import Table
        from Addons.Czech_journals.utils.signals import Corpus
        if allow_table:
            if not isinstance(data, (Corpus, Table)):
                return None
        else:
            if not isinstance(data, Corpus):
                return None
        if len(data) == 0:
            return None
        return data
    except Exception:
        return None


CJ_STATE_META = "_cj_state"
CONFIGDATA_META = "configdata"


def read_configdata(row_or_val: Any, var: Any = None) -> Dict[str, Any]:
    if row_or_val is None:
        return {}
    if isinstance(row_or_val, dict):
        return row_or_val
    val = row_or_val
    if var is not None:
        try:
            val = row_or_val[var]
        except Exception:
            val = None
    elif hasattr(row_or_val, "domain"):
        cd_var = find_corpus_variable(list(getattr(row_or_val.domain, "metas", ())), [CONFIGDATA_META])
        if cd_var is None:
            return {}
        try:
            val = row_or_val[cd_var]
        except Exception:
            val = None
    if hasattr(val, "value"):
        val = val.value
    if not val:
        return {}
    s = str(val).strip()
    if s in ("?", "nan", "None", "null", ""):
        return {}
    try:
        parsed = json.loads(s)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def read_configdata_section(row_or_val: Any, section: str, var: Any = None, default: Any = None) -> Any:
    data = read_configdata(row_or_val, var=var)
    return data.get(section, default)


def merge_configdata(existing: Any, var: Any = None, step: Optional[str] = None, **updates) -> str:
    base = dict(read_configdata(existing, var=var))
    if step:
        prev_steps = base.get("steps")
        steps = list(prev_steps) if isinstance(prev_steps, list) else []
        if step not in steps:
            steps.append(step)
        base["steps"] = steps
    for k, v in updates.items():
        if v is None:
            continue
        if k == "state" and isinstance(v, dict):
            prev_state = base.get("state")
            merged_state = dict(prev_state) if isinstance(prev_state, dict) else {}
            merged_state.update({sk: sv for sk, sv in v.items() if sv is not None})
            base["state"] = merged_state
        else:
            base[k] = v
    return json.dumps(base, ensure_ascii=False, separators=(",", ":"))


def read_cj_state(corpus) -> Dict[str, Any]:
    if corpus is None or not hasattr(corpus, "domain") or len(corpus) == 0:
        return {}
    cd_var = find_corpus_variable(list(corpus.domain.metas), [CONFIGDATA_META])
    if cd_var is not None:
        cd = read_configdata(corpus[0], var=cd_var)
        state = cd.get("state")
        if isinstance(state, dict) and state:
            return state
    var = find_corpus_variable(list(corpus.domain.metas), [CJ_STATE_META])
    if var is None:
        return {}
    try:
        val = corpus[0, var]
        if hasattr(val, "value"):
            val = val.value
        if not val or str(val).strip() in ("?", "nan", "None", ""):
            return {}
        parsed = json.loads(str(val))
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def merge_cj_state(existing_state: Optional[Dict[str, Any]], **updates) -> str:
    state = dict(existing_state) if isinstance(existing_state, dict) else {}
    for k, v in updates.items():
        if v is not None:
            state[k] = v
    return json.dumps(state, ensure_ascii=False, sort_keys=True)


def corpus_state(corpus) -> Dict[str, Any]:
    if corpus is None:
        return {}
    v_info = detect_corpus_attributes(corpus)
    state = read_cj_state(corpus)
    if "text_role" not in state:
        if v_info.get("filtered") is not None:
            state["text_role"] = "filtered"
        elif v_info.get("tagged") is not None:
            state["text_role"] = "tagged"
        elif v_info.get("body") is not None or v_info.get("has_documents"):
            state["text_role"] = "raw"
    state["attributes"] = v_info
    return state


def detect_corpus_attributes(corpus) -> Dict[str, Any]:
    if not corpus:
        return {}
    all_vars = corpus.domain.variables + corpus.domain.metas
    v_info = {}
    v_info["url"] = find_corpus_variable(all_vars, ['url', 'link', 'source_url'])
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
    v_info["tagged"] = find_corpus_variable(all_vars, ['tagged_content'])
    v_info["filtered"] = find_corpus_variable(all_vars, ['filtered_content'])
    v_info["body"] = resolve_text_variable(corpus)
    v_info["has_documents"] = bool(hasattr(corpus, "documents") and corpus.documents is not None and len(corpus.documents) > 0)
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
    v_info["configdata"] = find_corpus_variable(all_vars, [CONFIGDATA_META])
    if v_info["configdata"] is not None and len(corpus) > 0:
        cd0 = read_configdata(corpus[0], var=v_info["configdata"])
        if v_info["sentiment_json"] is None and isinstance(cd0.get("sentiment"), dict) and cd0.get("sentiment"):
            v_info["sentiment_json"] = v_info["configdata"]
        if v_info["ner_json"] is None and isinstance(cd0.get("ner"), (dict, list)) and cd0.get("ner"):
            v_info["ner_json"] = v_info["configdata"]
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
    "configdata", "_cj_state",
}


def discover_usable_domain_targets(corpus, v_info=None, allow_continuous=True):
    if corpus is None or len(corpus) == 0:
        return []

    from Orange.data import ContinuousVariable, DiscreteVariable, StringVariable, TimeVariable

    known_names = set()
    if v_info:
        for k, var in v_info.items():
            if var is not None and k != "author" and hasattr(var, "name"):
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

def parse_tagged_content(raw_val):
    if raw_val is None:
        return False, []
    s = str(raw_val).strip()
    if not s or s.lower() in ("none", "nan", "null", "?"):
        return False, []
    try:
        parsed = json.loads(s)
    except Exception:
        return False, []
    if not isinstance(parsed, list):
        return False, []
    if not parsed:
        return True, []
    normalized = []
    for tok in parsed:
        if not isinstance(tok, dict):
            return False, []
        if not any(k in tok for k in ("t", "w", "l", "surface", "lemma")):
            return False, []
        w = tok.get("w")
        if w is None:
            w = tok.get("surface")
        l = tok.get("l")
        if l is None:
            l = tok.get("lemma")
        t = tok.get("t")
        if t is None:
            t = l if l is not None else w
        if w is None:
            w = t or ""
        if l is None:
            l = t or w
        if t is None:
            t = l or w
        p = tok.get("p")
        if p is None:
            p = tok.get("pos", "")
        n = tok.get("n", "O")
        normalized.append({
            "t": str(t) if t is not None else "",
            "w": str(w) if w is not None else "",
            "l": str(l) if l is not None else "",
            "p": str(p) if p is not None else "",
            "n": str(n) if n is not None else "O",
        })
    return True, normalized


def rebuild_corpus_preserving_schema(source_corpus, updated_metas_rows, drop_metas=None, text_features_names=None):
    from Orange.data import Domain, StringVariable, TimeVariable, ContinuousVariable, Table
    from Addons.Czech_journals.utils.signals import Corpus

    if source_corpus is None or len(source_corpus) == 0:
        return None

    drop_set = set(drop_metas or [])
    orig_metas = list(source_corpus.domain.metas)
    kept_metas = [m for m in orig_metas if m.name not in drop_set]
    kept_names = {m.name for m in kept_metas}

    extra_names = []
    seen_extra = set()
    for row in updated_metas_rows:
        if not isinstance(row, dict):
            continue
        for k in row.keys():
            if k not in kept_names and k not in drop_set and k not in seen_extra:
                seen_extra.add(k)
                extra_names.append(k)

    new_metas = kept_metas + [StringVariable(k) for k in extra_names]
    new_domain = Domain(
        list(source_corpus.domain.attributes),
        list(source_corpus.domain.class_vars),
        metas=new_metas,
    )

    n_rows = len(source_corpus)
    metas_arr = np.empty((n_rows, len(new_metas)), dtype=object)
    orig_idx = {m.name: idx for idx, m in enumerate(orig_metas)}

    for r_i in range(n_rows):
        upd = updated_metas_rows[r_i] if r_i < len(updated_metas_rows) and isinstance(updated_metas_rows[r_i], dict) else {}
        for c_i, m in enumerate(new_metas):
            if m.name in upd:
                val = upd[m.name]
            elif m.name in orig_idx and getattr(source_corpus, "metas", None) is not None:
                val = source_corpus.metas[r_i, orig_idx[m.name]]
            else:
                val = None
            if isinstance(m, StringVariable):
                if val is None or (isinstance(val, float) and np.isnan(val)):
                    metas_arr[r_i, c_i] = ""
                else:
                    s = str(val)
                    metas_arr[r_i, c_i] = "" if s in ("None", "nan") else s
            elif isinstance(m, (TimeVariable, ContinuousVariable)):
                metas_arr[r_i, c_i] = np.nan if val is None else val
            else:
                metas_arr[r_i, c_i] = val

    X = source_corpus.X
    Y = source_corpus.Y
    ids = getattr(source_corpus, "ids", None)
    try:
        out = Corpus.from_numpy(new_domain, X, Y, metas=metas_arr)
    except Exception:
        out = Table.from_numpy(new_domain, X, Y, metas=metas_arr)
    if ids is not None and len(ids) == n_rows:
        try:
            out.ids = ids
        except Exception:
            pass

    if text_features_names:
        tf_vars = [v for v in new_domain.metas if v.name in text_features_names]
        if tf_vars and hasattr(out, "set_text_features"):
            out.set_text_features(tf_vars)
    elif hasattr(source_corpus, "text_features") and source_corpus.text_features:
        orig_tf = {v.name for v in source_corpus.text_features}
        tf_vars = [v for v in new_domain.metas if v.name in orig_tf]
        if tf_vars and hasattr(out, "set_text_features"):
            out.set_text_features(tf_vars)

    return out


def count_distinct_ner_entities(corpus, v_info=None):
    if corpus is None or len(corpus) == 0:
        return 10000
    if v_info is None:
        v_info = detect_corpus_attributes(corpus)
    ner_vars = [
        v_info.get("ner_per"),
        v_info.get("ner_org"),
        v_info.get("ner_loc"),
        v_info.get("ner_misc"),
    ]
    ner_vars = [v for v in ner_vars if v is not None]
    json_var = v_info.get("ner_json")
    cd_var = v_info.get("configdata")
    if not ner_vars and json_var is None and cd_var is None:
        return 10000
    seen = set()
    for row in corpus:
        for nv in ner_vars:
            val = row[nv]
            if val is not None and not (isinstance(val, float) and np.isnan(val)):
                for part in str(val).split(","):
                    s = part.strip()
                    if s and s not in ("?", "nan", "None"):
                        seen.add(s)
        if not ner_vars and cd_var is not None:
            ner_sec = read_configdata_section(row, "ner", var=cd_var)
            if isinstance(ner_sec, dict):
                for items in ner_sec.values():
                    if isinstance(items, list):
                        for it in items:
                            s = str(it).strip()
                            if s:
                                seen.add(s)
        if not ner_vars and json_var is not None:
            raw = row[json_var]
            if raw is not None and str(raw).strip() not in ("", "?", "nan", "None"):
                try:
                    parsed = json.loads(str(raw))
                    if isinstance(parsed, dict):
                        for items in parsed.values():
                            if isinstance(items, list):
                                for it in items:
                                    s = str(it).strip()
                                    if s:
                                        seen.add(s)
                    elif isinstance(parsed, list):
                        for it in parsed:
                            if isinstance(it, dict) and it.get("name"):
                                seen.add(str(it["name"]).strip())
                except Exception:
                    pass
    return max(3, len(seen)) if seen else 10000


def parse_sentiment_json(inst, var_sentiment_json=None):
    if var_sentiment_json is not None and getattr(var_sentiment_json, "name", None) == CONFIGDATA_META:
        sec = read_configdata_section(inst, "sentiment", var=var_sentiment_json)
        return sec if isinstance(sec, dict) else None
    if var_sentiment_json is None:
        sec = read_configdata_section(inst, "sentiment")
        return sec if isinstance(sec, dict) else None
    val = get_instance_value(inst, var_sentiment_json)
    if not val:
        sec = read_configdata_section(inst, "sentiment")
        return sec if isinstance(sec, dict) else None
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
