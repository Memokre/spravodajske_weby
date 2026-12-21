import numpy as np
from Orange.data import (
    ContinuousVariable,
    DiscreteVariable,
    Domain,
    StringVariable,
    Table,
    TimeVariable,
)
from Addons.Czech_journals.utils.funcs import to_unix_timestamp
from Addons.Czech_journals.utils.signals import Corpus, corpus_to_table
from Addons.Czech_journals.widgets.common.schema_mapper import profile_corpus_vars

TYPE_OPTIONS = ("Text", "String", "Categorical", "Numeric", "Date/Time")
ROLE_OPTIONS = ("Meta", "Feature", "Target", "Skip")
PLACEHOLDER_STRINGS = {"", "nan", "none", "null", "?", "n/a", "nat"}


def _is_missing_scalar(val):
    if val is None:
        return True
    if isinstance(val, float) and np.isnan(val):
        return True
    return False


def _clean_text_val(val, normalize_placeholders=True):
    if _is_missing_scalar(val):
        return ""
    s = str(val)
    if normalize_placeholders:
        s = s.strip()
        if s.lower() in PLACEHOLDER_STRINGS:
            return ""
    return s


def _suggest_type_and_role(var, info, is_class_var=False, is_attr=False):
    if info["is_time"]:
        dtype = "Date/Time"
    elif info["is_num"]:
        dtype = "Numeric"
    elif info["is_disc"]:
        dtype = "Categorical"
    elif info["date_ratio"] >= 0.5:
        dtype = "Date/Time"
    elif info["avg_len"] >= 60:
        dtype = "Text"
    else:
        dtype = "String"

    if is_class_var:
        role = "Target"
    elif dtype in ("Numeric", "Categorical", "Date/Time") and is_attr:
        role = "Feature"
    else:
        role = "Meta"
    return dtype, role


def _iter_columns(data):
    dom = data.domain
    raw_items = (
        [("attr", i, v) for i, v in enumerate(dom.attributes)]
        + [("class", i, v) for i, v in enumerate(dom.class_vars)]
        + [("meta", i, v) for i, v in enumerate(dom.metas)]
    )
    counts = {}
    out = []
    for slot, idx, var in raw_items:
        base = var.name
        seen = counts.get(base, 0) + 1
        counts[base] = seen
        key = base if seen == 1 else f"{base} ({seen})"
        out.append((key, slot, idx, var))
    return out


def _read_slot_values(data, slot, idx, var):
    if slot == "attr":
        col = data.X[:, idx]
    elif slot == "class":
        col = data.Y if data.Y.ndim == 1 else data.Y[:, idx]
    else:
        col = data.metas[:, idx]
    return [
        var.repr_val(v) if isinstance(var, DiscreteVariable) and not _is_missing_scalar(v) else v
        for v in col
    ]


def detect_column_defaults(data):
    if data is None:
        return [], {}
    _, stats = profile_corpus_vars(data)
    defaults = {}
    ordered_names = []
    for key, slot, _, var in _iter_columns(data):
        info = stats.get(var.name, {
            "is_time": False,
            "is_num": False,
            "is_disc": False,
            "is_str": True,
            "avg_len": 0.0,
            "date_ratio": 0.0,
        })
        dtype, role = _suggest_type_and_role(
            var,
            info,
            is_class_var=slot == "class",
            is_attr=slot == "attr",
        )
        defaults[key] = {"type": dtype, "role": role}
        ordered_names.append(key)
    return ordered_names, defaults


def transform_dataset(
    data,
    schema_config,
    target_col="",
    normalize_placeholders=True,
    drop_empty_text=False,
    dedup_col="",
):
    if data is None or len(data) == 0:
        return None, None, {"rows_in": 0, "rows_out": 0, "warnings": []}

    n_rows = len(data)
    warnings = []
    col_map = {key: (slot, idx, var) for key, slot, idx, var in _iter_columns(data)}
    raw_cols = {}
    for col_name in schema_config.keys():
        entry = col_map.get(col_name)
        if entry is not None:
            slot, idx, var = entry
            raw_cols[col_name] = _read_slot_values(data, slot, idx, var)

    keep_indices = list(range(n_rows))

    if dedup_col and dedup_col in raw_cols:
        seen = set()
        deduped = []
        col_vals = raw_cols[dedup_col]
        for i in keep_indices:
            key = _clean_text_val(col_vals[i], normalize_placeholders=True)
            if key and key in seen:
                continue
            if key:
                seen.add(key)
            deduped.append(i)
        removed_dup = len(keep_indices) - len(deduped)
        if removed_dup > 0:
            warnings.append(f"Deduplicated {removed_dup} row(s) using '{dedup_col}'.")
        keep_indices = deduped

    text_cols = [
        c for c, cfg in schema_config.items()
        if cfg.get("role") != "Skip" and cfg.get("type") == "Text" and c in raw_cols
    ]
    if drop_empty_text and text_cols:
        filtered = []
        for i in keep_indices:
            if any(_clean_text_val(raw_cols[c][i], normalize_placeholders=True) for c in text_cols):
                filtered.append(i)
        removed_empty = len(keep_indices) - len(filtered)
        if removed_empty > 0:
            warnings.append(f"Dropped {removed_empty} row(s) with empty text.")
        keep_indices = filtered

    if not keep_indices:
        return None, None, {"rows_in": n_rows, "rows_out": 0, "warnings": warnings + ["No rows remain after filtering."]}

    attrs_vars = []
    attrs_cols = []
    class_vars = []
    class_cols = []
    meta_vars = []
    meta_cols = []
    text_feature_vars = []

    for col_name, cfg in schema_config.items():
        if col_name not in raw_cols:
            continue
        dtype = cfg.get("type", "String")
        role = cfg.get("role", "Meta")
        if col_name == target_col:
            role = "Target"
        elif role == "Target" and target_col:
            role = "Meta" if dtype in ("Text", "String") else "Feature"
        if role == "Skip":
            continue

        if dtype in ("Text", "String") and role == "Feature":
            role = "Meta"
            warnings.append(f"Column '{col_name}' ({dtype}) placed in Meta (Orange features must be numeric/categorical/time).")
        elif dtype in ("Text", "String") and role == "Target":
            dtype = "Categorical"
            warnings.append(f"Column '{col_name}' coerced to Categorical for Target (Orange targets must be numeric/categorical/time).")

        vals = [raw_cols[col_name][i] for i in keep_indices]

        if dtype == "Numeric":
            parsed = []
            bad = 0
            for v in vals:
                if _is_missing_scalar(v):
                    parsed.append(np.nan)
                    continue
                s = _clean_text_val(v, normalize_placeholders=normalize_placeholders)
                if not s:
                    parsed.append(np.nan)
                    continue
                try:
                    parsed.append(float(s.replace(",", ".")))
                except Exception:
                    parsed.append(np.nan)
                    bad += 1
            if bad > 0:
                warnings.append(f"Column '{col_name}': {bad} value(s) could not be parsed as Numeric.")
            new_var = ContinuousVariable(col_name)
            arr = np.array(parsed, dtype=float)
        elif dtype == "Date/Time":
            parsed = []
            bad = 0
            for v in vals:
                if _is_missing_scalar(v):
                    parsed.append(np.nan)
                    continue
                if isinstance(v, (int, float)):
                    parsed.append(float(v))
                    continue
                s = _clean_text_val(v, normalize_placeholders=normalize_placeholders)
                if not s:
                    parsed.append(np.nan)
                    continue
                ts = to_unix_timestamp(s)
                if ts is None or (isinstance(ts, float) and np.isnan(ts)):
                    parsed.append(np.nan)
                    bad += 1
                else:
                    parsed.append(float(ts))
            if bad > 0:
                warnings.append(f"Column '{col_name}': {bad} value(s) could not be parsed as Date/Time.")
            new_var = TimeVariable(col_name)
            arr = np.array(parsed, dtype=float)
        elif dtype == "Categorical":
            str_vals = [_clean_text_val(v, normalize_placeholders=normalize_placeholders) for v in vals]
            cats = sorted({s for s in str_vals if s})
            cat_idx = {c: idx for idx, c in enumerate(cats)}
            new_var = DiscreteVariable(col_name, values=cats)
            arr = np.array([float(cat_idx[s]) if s in cat_idx else np.nan for s in str_vals], dtype=float)
        else:
            str_vals = [_clean_text_val(v, normalize_placeholders=normalize_placeholders) for v in vals]
            new_var = StringVariable(col_name)
            arr = np.array(str_vals, dtype=object)

        if role == "Target":
            class_vars.append(new_var)
            class_cols.append(arr)
        elif role == "Feature" and not isinstance(new_var, StringVariable):
            attrs_vars.append(new_var)
            attrs_cols.append(arr)
        else:
            meta_vars.append(new_var)
            meta_cols.append(arr)
            if dtype == "Text" and isinstance(new_var, StringVariable):
                text_feature_vars.append(new_var)

    n_out = len(keep_indices)
    x_arr = np.column_stack(attrs_cols) if attrs_cols else np.empty((n_out, 0), dtype=float)
    if class_cols:
        y_arr = class_cols[0] if len(class_cols) == 1 else np.column_stack(class_cols)
    else:
        y_arr = np.empty((n_out, 0), dtype=float)
    m_arr = np.column_stack(meta_cols) if meta_cols else np.empty((n_out, 0), dtype=object)

    out_domain = Domain(attrs_vars, class_vars, meta_vars)
    if Corpus is not None:
        out_corpus = Corpus.from_numpy(out_domain, x_arr, y_arr, metas=m_arr)
        if text_feature_vars and hasattr(out_corpus, "set_text_features"):
            try:
                out_corpus.set_text_features(text_feature_vars)
            except Exception:
                pass
        out_table = corpus_to_table(out_corpus)
    else:
        out_table = Table.from_numpy(out_domain, x_arr, y_arr, metas=m_arr)
        out_corpus = out_table

    if not text_feature_vars:
        warnings.append("No Text columns assigned: output Corpus has no text_features.")

    stats = {
        "rows_in": n_rows,
        "rows_out": n_out,
        "features": len(attrs_vars),
        "targets": len(class_vars),
        "metas": len(meta_vars),
        "text_features": len(text_feature_vars),
        "warnings": warnings,
    }
    return out_corpus, out_table, stats
