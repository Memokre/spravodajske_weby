from dataclasses import dataclass, field
import json
import re
from typing import Any, Dict, List, Optional, Tuple

from Orange.data import TimeVariable

from .corpus import (
    CONFIGDATA_META,
    parse_tagged_content,
    read_cj_state,
    read_configdata,
    read_configdata_section,
    resolve_text_variable,
)


CORPUS_FEATURES: Dict[str, Dict[str, Any]] = {
    "text": {
        "label": "article text",
        "columns": (
            "full_content",
            "body",
            "text",
            "content",
            "obsah",
            "clanek",
        ),
        "raw_columns": (
            "full_content",
            "body",
            "text",
            "content",
            "obsah",
            "clanek",
        ),
        "upstream": "News Scraper / Database Insights",
        "hint": "at the start of the pipeline",
        "supports_documents": True,
    },
    "lemmas": {
        "label": "POS-tagged lemmas",
        "columns": ("tagged_content",),
        "upstream": "Lemmatizer",
        "hint": "before this step",
        "requires_pos_json": True,
        "step": "lemmatizer",
    },
    "cleaned": {
        "label": "cleaned text",
        "columns": ("filtered_content", "cleaned_text", "cleaned_content"),
        "upstream": "Corpus Cleaner",
        "hint": "before this step",
        "step": "corpus_cleaner",
    },
    "ner": {
        "label": "NER entities",
        "columns": (
            "NER_PER",
            "NER_ORG",
            "NER_LOC",
            "NER_MISC",
            "NER_JSON",
            "entities_per",
            "entities_person",
            "entities_org",
            "entities_loc",
            "entities_misc",
            "entities_json",
            "ner_json",
        ),
        "upstream": "NER Labeler",
        "hint": "before this step",
        "configdata_section": "ner",
        "step": "ner",
    },
    "sentiment": {
        "label": "sentiment",
        "columns": (
            "Polarity",
            "Emotion",
            "SENTIMENT_JSON",
            "P_POS",
            "P_NEU",
            "P_NEG",
            "P_JOY",
            "P_SAD",
            "P_ANG",
            "P_FEAR",
            "P_DISG",
            "P_NEU_EMO",
            "P_positive",
            "P_neutral",
            "P_negative",
            "P_joy",
            "P_sadness",
            "P_anger",
            "P_fear",
            "P_disgust",
            "P_neutral_emotion",
        ),
        "upstream": "Sentiment Labeler",
        "hint": "before this step",
        "configdata_section": "sentiment",
        "step": "sentiment",
    },
    "entity_sentiment": {
        "label": "entity sentiment",
        "columns": ("ENTITY_SENTIMENT_JSON",),
        "upstream": "Entity Sentiment Labeler",
        "hint": "before this step",
        "configdata_section": "entity_sentiment",
        "step": "entity_sentiment",
    },
    "topics": {
        "label": "topics",
        "columns": ("TOPICS", "topics_json", "Primary_Topic", "Primary_Topic_Score", "maintopic"),
        "upstream": "Topic Map Labeler",
        "hint": "before this step",
    },
    "themes": {
        "label": "dynamic themes",
        "columns": ("theme_label", "theme_status", "state_at_t"),
        "upstream": "Dynamic Themes",
        "hint": "before this step",
        "require_all_columns": ("theme_label", "theme_status"),
    },
    "date": {
        "label": "publication date",
        "columns": ("date_published", "date", "datum", "published", "timestamp"),
        "upstream": "News Scraper / Database Insights",
        "hint": "at the start of the pipeline",
        "supports_time_var": True,
    },
    "source": {
        "label": "source metadata",
        "columns": ("source", "zdroj"),
        "upstream": "News Scraper / Database Insights",
        "hint": "at the start of the pipeline",
    },
    "author": {
        "label": "author metadata",
        "columns": ("author", "autor"),
        "upstream": "News Scraper / Database Insights",
        "hint": "at the start of the pipeline",
    },
    "url": {
        "label": "URL metadata",
        "columns": ("url", "link"),
        "upstream": "News Scraper / Database Insights",
        "hint": "at the start of the pipeline",
    },
    "model_config": {
        "label": "topic model configuration",
        "columns": (),
        "upstream": "Topic Map Labeler (Model Config output)",
        "hint": "alongside the Corpus input",
    },
    "baseline": {
        "label": "baseline corpus",
        "columns": (),
        "upstream": "a second Corpus source",
        "hint": "into the Baseline Corpus input",
    },
    "relationships": {
        "label": "relationship columns",
        "columns": (
            "target_node",
            "type",
            "total_weight",
            "distinct_articles",
            "min_hop",
            "connected_via",
            "source",
            "target",
            "weight",
        ),
        "upstream": "Relationship Explorer",
        "hint": "before Relationship Visualizer",
        "schema_variants": (
            ("target_node", "type", "total_weight"),
            ("source", "target"),
        ),
    },
}

_CZECH_STOPWORDS = frozenset({
    "a", "v", "na", "se", "že", "je", "pro", "do", "z", "k", "o", "s", "to",
    "jako", "za", "po", "od", "u", "ve", "ze", "by", "byl", "byla", "jsou",
})

_PUNCT_RE = re.compile(r"[.,?!:;]")
_EMPTY_VAL_STRS = frozenset({"", "?", "nan", "none", "null", "[]", "{}"})


@dataclass
class Capability:
    feature: str
    status: str
    columns: List[str] = field(default_factory=list)
    missing_columns: List[str] = field(default_factory=list)
    non_empty_count: int = 0
    sample_size: int = 0
    detail: str = ""


@dataclass
class CorpusWarning:
    check_id: str
    severity: str
    message: str
    feature: Optional[str] = None


def _build_column_map(data: Any) -> Dict[str, Tuple[str, Any]]:
    col_map: Dict[str, Tuple[str, Any]] = {}
    domain = getattr(data, "domain", None)
    if domain is None:
        return col_map
    for var in list(getattr(domain, "variables", ())) + list(getattr(domain, "metas", ())):
        if var is not None and getattr(var, "name", None):
            col_map[var.name.lower()] = (var.name, var)
    return col_map


def _is_non_empty_value(val: Any) -> bool:
    if val is None:
        return False
    if hasattr(val, "value"):
        val = val.value
        if val is None:
            return False
    if isinstance(val, float):
        if val != val:
            return False
        return True
    s = str(val).strip()
    if s.lower() in _EMPTY_VAL_STRS:
        return False
    return True


def _is_valid_tagged_value(val: Any) -> bool:
    if not _is_non_empty_value(val):
        return False
    ok, _ = parse_tagged_content(val)
    return bool(ok)


def _sample_feature_rows(
    data: Any,
    matched_vars: List[Any],
    use_documents: bool = False,
    requires_pos_json: bool = False,
    sample_limit: int = 1000,
    configdata_var: Any = None,
    configdata_section: Optional[str] = None,
) -> Tuple[int, int]:
    total = len(data)
    if total == 0:
        return 0, 0
    limit = min(total, sample_limit)
    non_empty = 0
    docs = getattr(data, "documents", None) if use_documents else None
    for idx in range(limit):
        row = data[idx]
        row_ok = False
        for var in matched_vars:
            try:
                val = row[var]
            except Exception:
                val = None
            if requires_pos_json:
                if _is_valid_tagged_value(val):
                    row_ok = True
                    break
            else:
                if _is_non_empty_value(val):
                    row_ok = True
                    break
        if not row_ok and configdata_var is not None and configdata_section:
            sec_val = read_configdata_section(row, configdata_section, var=configdata_var)
            if isinstance(sec_val, (list, dict)) and len(sec_val) > 0:
                row_ok = True
            elif _is_non_empty_value(sec_val):
                row_ok = True
        if not row_ok and docs is not None and idx < len(docs):
            if _is_non_empty_value(docs[idx]):
                row_ok = True
        if row_ok:
            non_empty += 1
    return non_empty, limit


def _heuristic_text_role(texts: List[str]) -> str:
    if not texts:
        return "raw"
    total_words = 0
    punct_hits = 0
    upper_hits = 0
    stopword_hits = 0
    bigram_hits = 0
    for text in texts:
        words = text.split()
        if not words:
            continue
        total_words += len(words)
        punct_hits += len(_PUNCT_RE.findall(text))
        for w in words:
            if len(w) > 1 and w[0].isupper():
                upper_hits += 1
            if "_" in w and not w.startswith("http"):
                bigram_hits += 1
            if w.lower().strip(".,?!:;") in _CZECH_STOPWORDS:
                stopword_hits += 1
    if total_words == 0:
        return "raw"
    punct_ratio = punct_hits / total_words
    upper_ratio = upper_hits / total_words
    stop_per_doc = stopword_hits / max(len(texts), 1)
    if punct_ratio < 0.02 and upper_ratio < 0.04 and (stop_per_doc < 0.5 or bigram_hits > 0):
        return "cleaned"
    return "raw"


def _sample_active_texts(data: Any, text_var: Any, max_samples: int = 30) -> List[str]:
    texts: List[str] = []
    total = len(data)
    if total == 0:
        return texts
    docs = getattr(data, "documents", None)
    for idx in range(min(total, max_samples * 3)):
        val = None
        if text_var is not None:
            try:
                val = data[idx][text_var]
            except Exception:
                val = None
        elif docs is not None and idx < len(docs):
            val = docs[idx]
        if _is_non_empty_value(val):
            texts.append(str(val))
            if len(texts) >= max_samples:
                break
    return texts


def corpus_capabilities(corpus: Any, sample_limit: int = 1000) -> Dict[str, Any]:
    if corpus is None:
        return {}
    col_map = _build_column_map(corpus)
    cd_hit = col_map.get(CONFIGDATA_META.lower())
    cd_var = cd_hit[1] if cd_hit is not None else None
    row_count = len(corpus)
    cd0 = read_configdata(corpus[0], var=cd_var) if (cd_var is not None and row_count > 0) else {}
    features: Dict[str, Capability] = {}

    for feat_name, spec in CORPUS_FEATURES.items():
        matched_names: List[str] = []
        matched_vars: List[Any] = []
        for cand in spec.get("columns", ()):
            hit = col_map.get(cand.lower())
            if hit is not None:
                matched_names.append(hit[0])
                matched_vars.append(hit[1])

        cd_section = spec.get("configdata_section")

        if spec.get("supports_documents"):
            for tf in (getattr(corpus, "text_features", None) or ()):
                tf_name = getattr(tf, "name", None)
                if tf_name and tf_name not in matched_names:
                    matched_names.append(tf_name)
                    matched_vars.append(tf)

        if spec.get("supports_time_var"):
            for orig_name, var in col_map.values():
                if isinstance(var, TimeVariable) and orig_name not in matched_names:
                    matched_names.append(orig_name)
                    matched_vars.append(var)

        use_docs = bool(
            spec.get("supports_documents")
            and hasattr(corpus, "documents")
            and getattr(corpus, "documents", None) is not None
            and len(getattr(corpus, "documents", ())) > 0
        )

        schema_variants = spec.get("schema_variants")
        req_all = spec.get("require_all_columns", ())
        missing_cols: List[str] = []
        effective_req_count = len(req_all)
        if schema_variants:
            best_missing = None
            for variant in schema_variants:
                variant_missing = [req_c for req_c in variant if req_c.lower() not in col_map]
                if not variant_missing:
                    best_missing = []
                    effective_req_count = len(variant)
                    break
                if best_missing is None or len(variant_missing) < len(best_missing):
                    best_missing = variant_missing
                    effective_req_count = len(variant)
            missing_cols = best_missing or []
        elif req_all:
            for req_c in req_all:
                if req_c.lower() not in col_map:
                    missing_cols.append(req_c)

        has_cd_section = bool(cd_section and cd_section in cd0)
        if not matched_vars and not use_docs and not has_cd_section:
            features[feat_name] = Capability(
                feature=feat_name,
                status="absent",
                missing_columns=missing_cols,
            )
            continue

        if row_count == 0:
            status = "partial" if missing_cols and len(missing_cols) < effective_req_count else "present"
            features[feat_name] = Capability(
                feature=feat_name,
                status=status,
                columns=matched_names,
                missing_columns=missing_cols,
                non_empty_count=0,
                sample_size=0,
            )
            continue

        non_empty, sampled = _sample_feature_rows(
            corpus,
            matched_vars,
            use_documents=use_docs,
            requires_pos_json=bool(spec.get("requires_pos_json", False)),
            sample_limit=sample_limit,
            configdata_var=cd_var,
            configdata_section=cd_section,
        )

        if missing_cols and len(missing_cols) < effective_req_count:
            status = "partial"
        elif non_empty == 0:
            status = "empty"
        elif non_empty < sampled:
            status = "partial"
        else:
            status = "present"

        features[feat_name] = Capability(
            feature=feat_name,
            status=status,
            columns=matched_names,
            missing_columns=missing_cols,
            non_empty_count=non_empty,
            sample_size=sampled,
        )

    cj_state = read_cj_state(corpus)
    active_text_var = resolve_text_variable(corpus)
    raw_cols = CORPUS_FEATURES["text"].get("raw_columns", ())
    has_raw_col = any(c.lower() in col_map for c in raw_cols)
    has_raw_docs = bool(
        hasattr(corpus, "documents")
        and getattr(corpus, "documents", None) is not None
        and len(getattr(corpus, "documents", ())) > 0
    )
    cleaned_cap = features["cleaned"]
    lemmas_cap = features["lemmas"]
    text_cap = features["text"]

    has_cleaned_text = cleaned_cap.status in ("present", "partial")
    has_lemmas = lemmas_cap.status in ("present", "partial")

    raw_vars = [col_map[c.lower()][1] for c in raw_cols if c.lower() in col_map]
    if row_count > 0 and raw_vars:
        raw_non_empty, _ = _sample_feature_rows(
            corpus,
            raw_vars,
            use_documents=has_raw_docs,
            sample_limit=min(row_count, 200),
        )
        has_raw_text = raw_non_empty > 0
    else:
        has_raw_text = (has_raw_col or has_raw_docs) and text_cap.status in ("present", "partial")

    stamped_role = cj_state.get("text_role") if isinstance(cj_state, dict) else None
    if stamped_role in ("raw", "tagged", "filtered"):
        text_role = stamped_role
        role_source = "cj_state"
    elif has_cleaned_text and not has_raw_col:
        text_role = "filtered"
        role_source = "columns"
    elif has_lemmas and not has_raw_col and not has_cleaned_text:
        text_role = "tagged"
        role_source = "columns"
    else:
        sampled_texts = _sample_active_texts(corpus, active_text_var, max_samples=30)
        heuristic_role = _heuristic_text_role(sampled_texts)
        if heuristic_role == "cleaned":
            text_role = "filtered"
            role_source = "heuristic"
        elif has_cleaned_text and not has_raw_text:
            text_role = "filtered"
            role_source = "columns"
        else:
            text_role = "raw"
            role_source = "heuristic" if sampled_texts else "default"

    steps = []
    if cd_var is not None and row_count > 0:
        raw_steps = read_configdata_section(corpus[0], "steps", var=cd_var)
        if isinstance(raw_steps, list):
            steps = [str(s) for s in raw_steps]

    return {
        "row_count": row_count,
        "features": features,
        "cj_state": cj_state,
        "steps": steps,
        "text_role": text_role,
        "role_source": role_source,
        "has_raw_text": has_raw_text,
        "has_cleaned_text": has_cleaned_text,
        "has_lemmas": has_lemmas,
        "has_configdata": cd_var is not None,
        "active_text_column": getattr(active_text_var, "name", None),
    }


def _missing_message(feature: str) -> str:
    spec = CORPUS_FEATURES.get(feature, {})
    upstream = spec.get("upstream", "the required upstream widget")
    return f"Use {upstream} to get missing attributes."


def check_corpus(
    corpus: Any,
    requirements: Optional[Dict[str, Any]] = None,
    caps: Optional[Dict[str, Any]] = None,
) -> List[CorpusWarning]:
    reqs = requirements or {}
    if corpus is None:
        return [
            CorpusWarning(
                check_id="C-01",
                severity="info",
                message="Connect a Corpus to start.",
            )
        ]

    row_count = len(corpus)
    min_rows = int(reqs.get("min_rows", 1))
    if row_count == 0:
        return [
            CorpusWarning(
                check_id="C-02",
                severity="warning",
                message="Input corpus is empty.",
            )
        ]

    if caps is None:
        caps = corpus_capabilities(corpus)
    feat_caps: Dict[str, Capability] = caps.get("features", {})
    steps = set(caps.get("steps") or ())
    warnings: List[CorpusWarning] = []

    if row_count < min_rows:
        warnings.append(
            CorpusWarning(
                check_id="C-03",
                severity="warning",
                message=f"Only {row_count} rows ({min_rows} recommended).",
            )
        )

    any_of = reqs.get("any_of")
    if any_of:
        satisfied = False
        any_empty = False
        for feat in any_of:
            cap = feat_caps.get(feat)
            if cap is not None and cap.status in ("present", "partial"):
                satisfied = True
                break
            if cap is not None and cap.status == "empty":
                any_empty = True
        if not satisfied:
            labels = " or ".join(CORPUS_FEATURES.get(f, {}).get("label", f) for f in any_of)
            upstreams = " / ".join(CORPUS_FEATURES.get(f, {}).get("upstream", f) for f in any_of)
            cid = "C-07" if any_empty else "C-06"
            msg = (
                f"Empty {labels} in all sampled rows."
                if any_empty
                else f"Use {' or '.join(upstreams)} to get missing attributes."
            )
            warnings.append(CorpusWarning(check_id=cid, severity="error", message=msg, feature="+".join(any_of)))

    for feat, level in reqs.items():
        if feat in ("text_state", "min_rows", "check_empty_values", "any_of"):
            continue
        if level not in ("required", "recommended", "optional"):
            continue
        cap = feat_caps.get(feat)
        if cap is None:
            continue
        severity = "error" if level == "required" else ("warning" if level == "recommended" else "info")

        spec = CORPUS_FEATURES.get(feat, {})
        step_key = spec.get("step")
        upstream = spec.get("upstream", feat)
        label = spec.get("label", feat)

        if cap.status == "absent":
            cid = "C-04" if feat == "text" else "C-06"
            if step_key and step_key in steps:
                msg = f"{upstream} ran, but its output columns were removed downstream (e.g. via Select Columns)."
            else:
                msg = _missing_message(feat)
            warnings.append(
                CorpusWarning(
                    check_id=cid,
                    severity=severity,
                    message=msg,
                    feature=feat,
                )
            )
        elif cap.status == "empty":
            cid = "C-05" if feat == "text" else "C-07"
            if step_key and step_key in steps:
                msg = f"{upstream} extracted 0 {label}."
            else:
                msg = f"Empty {label} in all {cap.sample_size} sampled rows."
            warnings.append(
                CorpusWarning(
                    check_id=cid,
                    severity=severity,
                    message=msg,
                    feature=feat,
                )
            )
        elif cap.status == "partial":
            if cap.missing_columns:
                missing_str = ", ".join(f"'{c}'" for c in cap.missing_columns)
                warnings.append(
                    CorpusWarning(
                        check_id="C-08",
                        severity=severity,
                        message=f"Missing {missing_str}; results may be incomplete.",
                        feature=feat,
                    )
                )

    expected_state = reqs.get("text_state")
    if expected_state:
        has_raw = caps.get("has_raw_text", False)
        has_cleaned = caps.get("has_cleaned_text", False)
        has_lemmas = caps.get("has_lemmas", False)
        text_role = caps.get("text_role", "raw")

        if expected_state == "raw":
            if not has_raw and (has_cleaned or text_role == "filtered"):
                warnings.append(
                    CorpusWarning(
                        check_id="C-09",
                        severity="warning",
                        message="Only cleaned text available; raw text recommended.",
                        feature="text_state",
                    )
                )
        elif expected_state == "cleaned":
            if not has_cleaned and text_role == "raw":
                warnings.append(
                    CorpusWarning(
                        check_id="C-09",
                        severity="warning",
                        message="Raw text detected; use Corpus Cleaner for statistical models.",
                        feature="text_state",
                    )
                )
        elif expected_state == "tagged":
            if not has_lemmas and text_role == "raw":
                warnings.append(
                    CorpusWarning(
                        check_id="C-09",
                        severity="warning",
                        message="Raw text detected; use Lemmatizer first.",
                        feature="text_state",
                    )
                )

    needs_cd_feature = False
    for feat, lvl in reqs.items():
        if lvl in ("required", "recommended") and CORPUS_FEATURES.get(feat, {}).get("configdata_section"):
            cap = feat_caps.get(feat)
            if cap is not None and cap.status == "absent":
                needs_cd_feature = True
                break
    if not needs_cd_feature and reqs.get("any_of"):
        for feat in reqs["any_of"]:
            if CORPUS_FEATURES.get(feat, {}).get("configdata_section"):
                cap = feat_caps.get(feat)
                if cap is not None and cap.status == "absent":
                    needs_cd_feature = True
                    break
    if reqs.get("check_configdata", True) and "relationships" not in reqs and needs_cd_feature and not caps.get("has_configdata", False):
        warnings.append(
            CorpusWarning(
                check_id="C-17",
                severity="warning",
                message="Missing 'configdata'; keep it in Select Columns to preserve pipeline state.",
                feature="configdata",
            )
        )

    deduped: List[CorpusWarning] = []
    seen = set()
    for w in warnings:
        key = (w.check_id, w.feature)
        if key not in seen:
            seen.add(key)
            deduped.append(w)
    return deduped
