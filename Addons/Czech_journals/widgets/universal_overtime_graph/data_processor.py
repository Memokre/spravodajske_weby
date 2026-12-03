import json
import pandas as pd
from collections import Counter
from Addons.Czech_journals.utils.corpus import (
    POLARITY_PALETTE,
    EMOTION_PALETTE,
    UNIVERSAL_PALETTE as GENERAL_PALETTE,
    detect_corpus_attributes as detect_timeline_variables,
    parse_date_value,
    split_ner_tokens,
)


def get_available_timeline_targets(v_info):
    targets = []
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
                        series_meta[name] = POLARITY_PALETTE.get(name, "#64748B")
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
                        series_meta[name] = EMOTION_PALETTE.get(name, "#64748B")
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
            for cv in cat_vars:
                raw = row[cv]
                for p in split_ner_tokens(raw):
                    ent_counter[p] += 1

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
    is_stopped_cb=None,
):
    df, series_meta = extract_timeline_dataframe(
        corpus, v_info, target_type, target_opts, is_stopped_cb=is_stopped_cb
    )
    if df.empty or not series_meta:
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

    df_vals = df_vals[active_cols]

    def build_bucket_indices(freq):
        if row_idx_series is None:
            return {}
        grouped = row_idx_series.resample(freq).apply(lambda s: sorted({int(x) for x in s.dropna().tolist()}))
        return {ts: idxs for ts, idxs in grouped.items()}

    daily_indices = build_bucket_indices("D")
    weekly_indices = build_bucket_indices("W-MON")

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

    df_daily = trim_zeros(df_vals.resample("D").sum().fillna(0.0))
    df_weekly = trim_zeros(df_vals.resample("W-MON").sum().fillna(0.0))

    if not df_daily.empty:
        df_daily.loc[df_daily.index[-1] + pd.Timedelta(days=1)] = 0.0
    if not df_weekly.empty:
        df_weekly.loc[df_weekly.index[-1] + pd.Timedelta(days=7)] = 0.0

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

    return {
        "topics": series_meta,
        "daily": to_payload(df_daily, format_daily, daily_indices),
        "weekly": to_payload(df_weekly, format_weekly, weekly_indices),
    }
