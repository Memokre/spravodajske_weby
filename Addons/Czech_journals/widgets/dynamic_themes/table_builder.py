import numpy as np
from Orange.data import Table, Domain, ContinuousVariable, DiscreteVariable, StringVariable, TimeVariable
from Addons.Czech_journals.utils.funcs import to_unix_timestamp


_THEME_COL_NAMES = {
    "theme_id",
    "theme_label",
    "theme_status",
    "mention_type",
    "mention_weight",
    "centroid_similarity",
    "novelty_score",
}


def _fill_theme_columns(out, row_indices, assignments_map, label_to_idx, status_to_idx, mention_to_idx, n_new_attrs):
    n = len(row_indices)
    attr_vals = np.full((n, n_new_attrs), np.nan, dtype=float)
    meta_vals = np.empty((n, 1), dtype=object)
    for pos, idx in enumerate(row_indices):
        info = assignments_map.get(idx, {})
        lbl = str(info.get("theme_label", "Outlier"))
        st = str(info.get("theme_status", "outlier"))
        mt = str(info.get("mention_type", "none"))
        attr_vals[pos, 0] = float(label_to_idx.get(lbl, 0))
        attr_vals[pos, 1] = float(status_to_idx.get(st, 6))
        attr_vals[pos, 2] = float(mention_to_idx.get(mt, 3))
        attr_vals[pos, 3] = float(info.get("mention_weight", 0.0))
        attr_vals[pos, 4] = float(info.get("centroid_similarity", np.nan))
        attr_vals[pos, 5] = float(info.get("novelty_score", np.nan))
        meta_vals[pos, 0] = str(info.get("theme_id", "OUTLIER"))

    start_col = len(out.domain.attributes) - n_new_attrs
    with out.unlocked(out.X):
        out.X[:, start_col:] = attr_vals

    start_meta = len(out.domain.metas) - 1
    with out.unlocked(out.metas):
        out.metas[:, start_meta:] = meta_vals


def build_classified_target(target_corpus, assignments, baseline_corpus=None, baseline_assignments=None):
    if target_corpus is None or len(target_corpus) == 0:
        return None

    n = len(target_corpus)
    raw_labels = [str(assignments.get(i, {}).get("theme_label", "Outlier")) for i in range(n)]
    non_outliers = sorted({lbl for lbl in raw_labels if lbl != "Outlier"})
    label_values = non_outliers + (["Outlier"] if "Outlier" in raw_labels or not non_outliers else [])
    label_to_idx = {lbl: idx for idx, lbl in enumerate(label_values)}

    status_values = ["emerging", "ongoing", "decaying", "resurfacing", "passed", "unverified", "outlier"]
    status_to_idx = {st: idx for idx, st in enumerate(status_values)}

    mention_values = ["main", "partial", "baseline", "none"]
    mention_to_idx = {m: idx for idx, m in enumerate(mention_values)}

    base_attrs = [v for v in target_corpus.domain.attributes if v.name not in _THEME_COL_NAMES]
    base_metas = [v for v in target_corpus.domain.metas if v.name not in _THEME_COL_NAMES]

    new_attrs = [
        DiscreteVariable("theme_label", values=label_values),
        DiscreteVariable("theme_status", values=status_values),
        DiscreteVariable("mention_type", values=mention_values),
        ContinuousVariable("mention_weight"),
        ContinuousVariable("centroid_similarity"),
        ContinuousVariable("novelty_score"),
    ]
    new_metas = [StringVariable("theme_id")]

    new_domain = Domain(
        base_attrs + new_attrs,
        target_corpus.domain.class_vars,
        base_metas + new_metas,
    )
    out = target_corpus.transform(new_domain)
    _fill_theme_columns(
        out,
        list(range(n)),
        assignments,
        label_to_idx,
        status_to_idx,
        mention_to_idx,
        len(new_attrs),
    )

    if baseline_corpus is not None and baseline_assignments:
        base_rows = sorted(baseline_assignments.keys())
        if base_rows:
            sub_base = baseline_corpus[base_rows]
            base_out = sub_base.transform(new_domain)
            _fill_theme_columns(
                base_out,
                base_rows,
                baseline_assignments,
                label_to_idx,
                status_to_idx,
                mention_to_idx,
                len(new_attrs),
            )
            out = Table.concatenate([out, base_out], axis=0)

    return out


def build_themes_summary(themes):
    if not themes:
        return None

    domain = Domain(
        [
            ContinuousVariable("article_count"),
            ContinuousVariable("partial_count"),
            ContinuousVariable("unique_sources"),
            ContinuousVariable("novelty_score"),
            ContinuousVariable("current_awareness"),
            ContinuousVariable("peak_awareness"),
            ContinuousVariable("velocity"),
        ],
        metas=[
            StringVariable("theme_id"),
            StringVariable("theme_label"),
            StringVariable("theme_status"),
            StringVariable("top_ners"),
            StringVariable("top_terms"),
            StringVariable("burst_intervals"),
            StringVariable("changepoint_dates"),
            StringVariable("top_word_shift"),
        ],
    )

    x_rows = []
    m_rows = []
    for th in themes:
        x_rows.append([
            float(th.get("article_count", 0)),
            float(th.get("partial_count", 0)),
            float(th.get("unique_sources", 0)),
            float(th.get("novelty_score", np.nan)),
            float(th.get("current_awareness", 0.0)),
            float(th.get("peak_awareness", 0.0)),
            float(th.get("velocity", 0.0)),
        ])
        m_rows.append([
            str(th.get("theme_id", "")),
            str(th.get("theme_label", "")),
            str(th.get("theme_status", "")),
            str(th.get("top_ners", "")),
            str(th.get("top_terms", "")),
            str(th.get("burst_intervals", "")),
            str(th.get("changepoint_dates", "")),
            str(th.get("top_word_shift", "")),
        ])

    return Table.from_numpy(
        domain,
        np.array(x_rows, dtype=float),
        metas=np.array(m_rows, dtype=object),
    )


def build_theme_timeline_table(timeline_rows):
    if not timeline_rows:
        return None

    domain = Domain(
        [
            ContinuousVariable("awareness_score"),
            ContinuousVariable("max_awareness"),
            ContinuousVariable("strength_ratio"),
            ContinuousVariable("main_mentions"),
            ContinuousVariable("partial_mentions"),
            ContinuousVariable("unique_sources"),
        ],
        metas=[
            TimeVariable("date", have_date=1, have_time=0),
            StringVariable("theme_id"),
            StringVariable("theme_label"),
            StringVariable("theme_status"),
        ],
    )

    x_rows = []
    m_rows = []
    for r in timeline_rows:
        x_rows.append([
            float(r.get("awareness_score", 0.0)),
            float(r.get("max_awareness", 0.0)),
            float(r.get("strength_ratio", 0.0)),
            float(r.get("main_mentions", 0)),
            float(r.get("partial_mentions", 0)),
            float(r.get("unique_sources", 0)),
        ])
        m_rows.append([
            to_unix_timestamp(r.get("date")),
            str(r.get("theme_id", "")),
            str(r.get("theme_label", "")),
            str(r.get("state_at_t", "")),
        ])

    return Table.from_numpy(
        domain,
        np.array(x_rows, dtype=float),
        metas=np.array(m_rows, dtype=object),
    )
