import json
import pandas as pd
from collections import Counter
from Addons.Czech_journals.utils.corpus import (
    POLARITY_PALETTE,
    EMOTION_PALETTE,
    UNIVERSAL_PALETTE as GENERAL_PALETTE,
    detect_corpus_attributes as detect_timeline_variables,
    discover_usable_domain_targets,
    find_corpus_variable,
    get_instance_value,
    parse_date_value,
    split_ner_tokens,
)
from Addons.Czech_journals.widgets.common.style import P


def get_available_timeline_targets(v_info, corpus=None):
    targets = []
    if v_info.get("theme_label"):
        targets.append(("THEMES", "Dynamic Themes"))
    if v_info.get("topics"):
        targets.append(("TOPICS", "Topics"))
    if v_info.get("sentiment_json") or v_info.get("pol_var") or v_info.get("p_pos"):
        targets.append(("POLARITY", "Sentiment: Polarity"))
    if v_info.get("sentiment_json") or v_info.get("emo_var"):
        targets.append(("EMOTION", "Sentiment: Emotion"))
    has_ner = v_info.get("ner_per") or v_info.get("ner_org") or v_info.get("ner_loc") or v_info.get("ner_misc")
    if has_ner:
        targets.append(("NER", "Named Entities"))
    if v_info.get("source"):
        targets.append(("SOURCE", "News Sources (Volume)"))
    if corpus is not None:
        targets.extend(discover_usable_domain_targets(corpus, v_info=v_info, allow_continuous=True))
    return targets


def extract_timeline_dataframe(corpus, v_info, target_type, target_opts, is_stopped_cb=None):
    date_var = v_info.get("date")
    if not date_var:
        return pd.DataFrame(), []

    records = []
    series_meta = {}

    if target_type == "TOPICS":
        var_topics = v_info.get("topics")
        use_dominant = target_opts.get("use_dominant", False)
        for idx, row in enumerate(corpus):
            if is_stopped_cb and is_stopped_cb():
                return pd.DataFrame(), []
            dt = parse_date_value(row[date_var])
            if dt is None:
                continue
            t_val = row[var_topics]
            if not t_val or str(t_val) == "nan":
                continue
            try:
                topics = json.loads(str(t_val))
                row_dict = {"date": dt, "_row_idx": idx}
                if use_dominant and topics:
                    dom = max(topics, key=lambda x: float(x.get("value", 0.0)))
                    dom_name = dom.get("name", "Unknown")
                    row_dict[dom_name] = 1.0
                    if dom_name not in series_meta:
                        col = dom.get("color")
                        if not col:
                            col = GENERAL_PALETTE[len(series_meta) % len(GENERAL_PALETTE)]
                        series_meta[dom_name] = col
                else:
                    for t in topics:
                        name = t.get("name", "Topic")
                        row_dict[name] = float(t.get("value", 0.0))
                        if name not in series_meta:
                            col = t.get("color")
                            if not col:
                                col = GENERAL_PALETTE[len(series_meta) % len(GENERAL_PALETTE)]
                            series_meta[name] = col
                records.append(row_dict)
            except Exception:
                pass

    elif target_type == "POLARITY":
        for idx, row in enumerate(corpus):
            if is_stopped_cb and is_stopped_cb():
                return pd.DataFrame(), []
            dt = parse_date_value(row[date_var])
            if dt is None:
                continue
            probs = {}
            s_val = row[v_info.get("sentiment_json")] if v_info.get("sentiment_json") else None
            if s_val and str(s_val) != "nan":
                try:
                    s_data = json.loads(str(s_val))
                    if "polarity" in s_data:
                        probs = s_data["polarity"].get("probs", {})
                except Exception:
                    pass
            if not probs and v_info.get("p_pos"):
                try:
                    probs = {
                        "positive": float(row[v_info.get("p_pos")]),
                        "neutral": float(row[v_info.get("p_neu")]),
                        "negative": float(row[v_info.get("p_neg")]),
                    }
                except Exception:
                    pass
            if not probs and v_info.get("pol_var"):
                lbl = str(row[v_info.get("pol_var")]).lower()
                if lbl in ("positive", "neutral", "negative"):
                    probs = {lbl: 1.0}
            if probs:
                row_dict = {"date": dt, "_row_idx": idx}
                for k, v in probs.items():
                    name = k.capitalize()
                    row_dict[name] = float(v)
                    if name not in series_meta:
                        series_meta[name] = POLARITY_PALETTE.get(name, P.SLATE_500)
                records.append(row_dict)

    elif target_type == "EMOTION":
        for idx, row in enumerate(corpus):
            if is_stopped_cb and is_stopped_cb():
                return pd.DataFrame(), []
            dt = parse_date_value(row[date_var])
            if dt is None:
                continue
            probs = {}
            s_val = row[v_info.get("sentiment_json")] if v_info.get("sentiment_json") else None
            if s_val and str(s_val) != "nan":
                try:
                    s_data = json.loads(str(s_val))
                    if "emotion" in s_data:
                        probs = s_data["emotion"].get("probs", {})
                except Exception:
                    pass
            if not probs and v_info.get("emo_var"):
                lbl = str(row[v_info.get("emo_var")]).lower()
                if lbl.capitalize() in EMOTION_PALETTE:
                    probs = {lbl: 1.0}
            if probs:
                row_dict = {"date": dt, "_row_idx": idx}
                for k, v in probs.items():
                    name = k.capitalize()
                    row_dict[name] = float(v)
                    if name not in series_meta:
                        series_meta[name] = EMOTION_PALETTE.get(name, P.SLATE_500)
                records.append(row_dict)

    elif target_type == "NER":
        cat_filter = target_opts.get("ner_filter", "ALL")
        top_n = target_opts.get("ner_top_n", 8)
        cat_vars = []
        if cat_filter in ("ALL", "Person") and v_info.get("ner_per"):
            cat_vars.append(v_info.get("ner_per"))
        if cat_filter in ("ALL", "Organization") and v_info.get("ner_org"):
            cat_vars.append(v_info.get("ner_org"))
        if cat_filter in ("ALL", "Location") and v_info.get("ner_loc"):
            cat_vars.append(v_info.get("ner_loc"))
        if cat_filter in ("ALL", "Misc") and v_info.get("ner_misc"):
            cat_vars.append(v_info.get("ner_misc"))

        ent_counter = Counter()
        for row in corpus:
            row_seen = set()
            for cv in cat_vars:
                raw = row[cv]
                row_seen.update(split_ner_tokens(raw))
            ent_counter.update(row_seen)

        top_entities = [e for e, _ in ent_counter.most_common(top_n)]
        for i, ent_name in enumerate(top_entities):
            series_meta[ent_name] = GENERAL_PALETTE[i % len(GENERAL_PALETTE)]

        for idx, row in enumerate(corpus):
            if is_stopped_cb and is_stopped_cb():
                return pd.DataFrame(), []
            dt = parse_date_value(row[date_var])
            if dt is None:
                continue
            row_dict = {"date": dt, "_row_idx": idx}
            row_ents = set()
            for cv in cat_vars:
                raw = row[cv]
                row_ents.update(split_ner_tokens(raw))
            for te in top_entities:
                if te in row_ents:
                    row_dict[te] = 1.0
            records.append(row_dict)

    elif target_type == "THEMES":
        lbl_var = v_info.get("theme_label")
        y_metric = (target_opts or {}).get("y_metric", "AUTO")
        aware_var = v_info.get("awareness_score")
        ratio_var = v_info.get("strength_ratio")
        max_var = v_info.get("max_awareness")
        main_var = v_info.get("main_mentions")
        part_var = v_info.get("partial_mentions")
        src_var = v_info.get("unique_sources")

        if lbl_var:
            for idx, row in enumerate(corpus):
                if is_stopped_cb and is_stopped_cb():
                    return pd.DataFrame(), []
                dt = parse_date_value(row[date_var])
                if dt is None:
                    continue
                lbl = get_instance_value(row, lbl_var, None)
                if lbl is None:
                    continue
                lbl_str = str(lbl).strip()
                if not lbl_str or lbl_str.lower() == "outlier":
                    continue

                val = 1.0
                if y_metric == "strength_ratio" and ratio_var is not None:
                    v = get_instance_value(row, ratio_var, None)
                    val = float(v) if v is not None else 0.0
                elif y_metric == "max_awareness" and max_var is not None:
                    v = get_instance_value(row, max_var, None)
                    val = float(v) if v is not None else 0.0
                elif y_metric == "main_mentions" and main_var is not None:
                    v = get_instance_value(row, main_var, None)
                    val = float(v) if v is not None else 0.0
                elif y_metric == "total_mentions" and main_var is not None and part_var is not None:
                    v1 = get_instance_value(row, main_var, 0.0)
                    v2 = get_instance_value(row, part_var, 0.0)
                    val = float(v1 or 0.0) + float(v2 or 0.0)
                elif y_metric == "unique_sources" and src_var is not None:
                    v = get_instance_value(row, src_var, None)
                    val = float(v) if v is not None else 0.0
                elif y_metric == "count":
                    val = 1.0
                elif aware_var is not None:
                    v = get_instance_value(row, aware_var, None)
                    val = float(v) if v is not None else 0.0

                row_dict = {"date": dt, "_row_idx": idx, lbl_str: val}
                if lbl_str not in series_meta:
                    series_meta[lbl_str] = GENERAL_PALETTE[len(series_meta) % len(GENERAL_PALETTE)]
                records.append(row_dict)

    elif target_type == "SOURCE":
        src_var = v_info.get("source")
        for idx, row in enumerate(corpus):
            if is_stopped_cb and is_stopped_cb():
                return pd.DataFrame(), []
            dt = parse_date_value(row[date_var])
            if dt is None:
                continue
            s_val = row[src_var]
            if not s_val or str(s_val) == "nan":
                continue
            src_name = str(s_val).strip()
            if src_name:
                row_dict = {"date": dt, "_row_idx": idx, src_name: 1.0}
                if src_name not in series_meta:
                    series_meta[src_name] = GENERAL_PALETTE[len(series_meta) % len(GENERAL_PALETTE)]
                records.append(row_dict)

    elif target_type.startswith("COL::"):
        from Orange.data import ContinuousVariable
        col_name = target_type[5:]
        all_vars = list(corpus.domain.variables) + list(corpus.domain.metas)
        col_var = find_corpus_variable(all_vars, [col_name])
        if col_var is not None:
            is_num = isinstance(col_var, ContinuousVariable)
            for idx, row in enumerate(corpus):
                if is_stopped_cb and is_stopped_cb():
                    return pd.DataFrame(), []
                dt = parse_date_value(row[date_var])
                if dt is None:
                    continue
                val = get_instance_value(row, col_var, None)
                if val is None:
                    continue
                if is_num:
                    row_dict = {"date": dt, "_row_idx": idx, col_var.name: float(val)}
                    if col_var.name not in series_meta:
                        series_meta[col_var.name] = GENERAL_PALETTE[0]
                    records.append(row_dict)
                else:
                    cat = str(val).strip()
                    if cat:
                        row_dict = {"date": dt, "_row_idx": idx, cat: 1.0}
                        if cat not in series_meta:
                            series_meta[cat] = GENERAL_PALETTE[len(series_meta) % len(GENERAL_PALETTE)]
                        records.append(row_dict)

    if not records:
        return pd.DataFrame(), []

    df = pd.DataFrame(records)
    df["date"] = pd.to_datetime(df["date"])
    if getattr(df["date"].dt, "tz", None) is not None:
        df["date"] = df["date"].dt.tz_localize(None)
    df = df.set_index("date")
    series_list = [{"id": k, "name": k, "color": v} for k, v in series_meta.items()]
    return df, series_list


def process_universal_timeline(
    corpus,
    v_info,
    target_type,
    target_opts,
    normalize=True,
    remove_empty=True,
    min_occurrence=1,
    top_filter_mode="ALL",
    top_filter_val=15,
    time_granularity="1d",
    range_mode="ALL",
    range_n=14,
    range_from="",
    range_to="",
    is_stopped_cb=None,
):
    df, series_meta = extract_timeline_dataframe(
        corpus, v_info, target_type, target_opts, is_stopped_cb=is_stopped_cb
    )
    if df.empty or not series_meta:
        return {"topics": [], "daily": [], "weekly": []}

    if range_mode == "LAST_DAYS" and range_n > 0:
        max_ts = df.index.max()
        cutoff = max_ts - pd.Timedelta(days=int(range_n))
        df = df[df.index >= cutoff]
    elif range_mode == "LAST_WEEKS" and range_n > 0:
        max_ts = df.index.max()
        cutoff = max_ts - pd.Timedelta(weeks=int(range_n))
        df = df[df.index >= cutoff]
    elif range_mode == "CUSTOM":
        if range_from:
            df = df[df.index >= pd.Timestamp(range_from)]
        if range_to:
            df = df[df.index < (pd.Timestamp(range_to) + pd.Timedelta(days=1))]

    if df.empty:
        return {"topics": [], "daily": [], "weekly": []}

    row_idx_series = df["_row_idx"] if "_row_idx" in df.columns else None
    active_cols = [s["id"] for s in series_meta if s["id"] in df.columns]
    df_vals = df[active_cols].fillna(0.0)

    if min_occurrence > 1:
        col_sums = df_vals.gt(0).sum()
        active_cols = [c for c in active_cols if col_sums.get(c, 0) >= min_occurrence]
        series_meta = [s for s in series_meta if s["id"] in active_cols]

    if not active_cols:
        return {"topics": [], "daily": [], "weekly": []}

    if top_filter_mode in ("TOP_N", "TOP_PCT") and len(active_cols) > 0:
        scores = {c: (float(df_vals[c].max()), float(df_vals[c].sum())) for c in active_cols}
        ranked = sorted(active_cols, key=lambda c: scores[c], reverse=True)
        if top_filter_mode == "TOP_PCT":
            import math
            k = max(1, math.ceil(len(ranked) * float(top_filter_val) / 100.0))
        else:
            k = max(1, int(top_filter_val))
        kept_set = set(ranked[:k])
        active_cols = [c for c in ranked[:k]]
        meta_by_id = {s["id"]: s for s in series_meta}
        series_meta = [meta_by_id[c] for c in active_cols if c in meta_by_id]

    df_vals = df_vals[active_cols]

    def build_bucket_indices(freq):
        if row_idx_series is None:
            return {}
        grouped = row_idx_series.resample(freq).apply(lambda s: sorted({int(x) for x in s.dropna().tolist()}))
        return {ts: idxs for ts, idxs in grouped.items()}

    daily_indices = build_bucket_indices("D")
    weekly_indices = build_bucket_indices("W-SUN")

    def trim_zeros(df_agg):
        if df_agg.empty:
            return df_agg
        mask = (df_agg != 0).any(axis=1)
        if not mask.any():
            return df_agg.iloc[0:0]
        if remove_empty:
            return df_agg[mask]
        first_valid = mask.idxmax()
        last_valid = mask[::-1].idxmax()
        return df_agg.loc[first_valid:last_valid]

    y_metric = (target_opts or {}).get("y_metric", "AUTO")
    is_score_metric = (
        target_type == "THEMES"
        and y_metric != "count"
        and (
            v_info.get("awareness_score") is not None
            or v_info.get("strength_ratio") is not None
            or v_info.get("main_mentions") is not None
        )
    )
    if target_type.startswith("COL::"):
        from Orange.data import ContinuousVariable
        all_vars = list(corpus.domain.variables) + list(corpus.domain.metas)
        c_var = find_corpus_variable(all_vars, [target_type[5:]])
        if isinstance(c_var, ContinuousVariable):
            is_score_metric = True

    freq_map = {
        "1h": ("1h", pd.Timedelta(hours=1)),
        "4h": ("4h", pd.Timedelta(hours=4)),
        "12h": ("12h", pd.Timedelta(hours=12)),
        "1d": ("D", pd.Timedelta(days=1)),
        "1w": ("W-SUN", pd.Timedelta(days=7)),
        "1m": ("ME", pd.Timedelta(days=30)),
    }
    resample_freq, step_delta = freq_map.get(time_granularity, ("D", pd.Timedelta(days=1)))
    active_indices = build_bucket_indices(resample_freq)

    def format_dynamic(ts):
        if time_granularity in ("1h", "4h", "12h"):
            return f"{ts.day}.{ts.month}\n{ts.hour:02d}:00"
        if time_granularity == "1w":
            return format_weekly(ts)
        if time_granularity == "1m":
            return f"{ts.month:02d}/{ts.year}"
        return format_daily(ts)

    if is_score_metric:
        df_daily = trim_zeros(df_vals.resample("D").max().fillna(0.0))
        df_weekly = trim_zeros(df_vals.resample("W-SUN").max().fillna(0.0))
        df_active = trim_zeros(df_vals.resample(resample_freq).max().fillna(0.0))
    else:
        df_daily = trim_zeros(df_vals.resample("D").sum().fillna(0.0))
        df_weekly = trim_zeros(df_vals.resample("W-SUN").sum().fillna(0.0))
        df_active = trim_zeros(df_vals.resample(resample_freq).sum().fillna(0.0))

    if range_mode == "LAST_FRAMES" and range_n > 0:
        n_keep = int(range_n)
        if len(df_active) > n_keep:
            df_active = df_active.iloc[-n_keep:]
        if len(df_daily) > n_keep:
            df_daily = df_daily.iloc[-n_keep:]
        if len(df_weekly) > n_keep:
            df_weekly = df_weekly.iloc[-n_keep:]

    if len(df_daily) == 1:
        df_daily.loc[df_daily.index[-1] + pd.Timedelta(days=1)] = 0.0
    if len(df_weekly) == 1:
        df_weekly.loc[df_weekly.index[-1] + pd.Timedelta(days=7)] = 0.0
    if len(df_active) == 1:
        df_active.loc[df_active.index[-1] + step_delta] = 0.0

    def format_daily(ts):
        return f"{ts.day}.{ts.month}\n{ts.year}"

    def format_weekly(ts):
        start = ts - pd.Timedelta(days=ts.weekday())
        end = start + pd.Timedelta(days=6)
        if start.year != end.year:
            return f"{start.day}.{start.month} - {end.day}.{end.month}\n{start.year}/{end.year}"
        return f"{start.day}.{start.month} - {end.day}.{end.month}\n{ts.year}"

    def to_payload(df_agg, format_func, indices_map):
        arr = []
        for ts, row in df_agg.iterrows():
            if pd.isna(ts):
                continue
            time_str = format_func(ts)
            vals = {c: float(row[c]) if not pd.isna(row[c]) else 0.0 for c in active_cols}
            total = sum(vals.values())
            art_idxs = indices_map.get(ts, [])
            item = {
                "time": time_str,
                "article_indices": art_idxs,
                "article_count": len(art_idxs),
            }
            if normalize and total > 0:
                item["values"] = {c: (v / total * 100.0) for c, v in vals.items()}
                item["total"] = 100.0
                item["true_total"] = total
            else:
                item["values"] = vals
                item["total"] = total
            arr.append(item)
        return arr

    active_payload = to_payload(df_active, format_dynamic, active_indices)
    return {
        "topics": series_meta,
        "daily": active_payload if time_granularity != "1w" else to_payload(df_daily, format_daily, daily_indices),
        "weekly": active_payload if time_granularity == "1w" else to_payload(df_weekly, format_weekly, weekly_indices),
    }
