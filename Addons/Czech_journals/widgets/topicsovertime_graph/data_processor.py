import json
import os
import numpy as np
import pandas as pd

def process_corpus(corpus, topics_var, date_var, use_dominant=True, remove_empty=True, normalize=True):
    debug_info = {
        "total_rows": len(corpus) if corpus else 0,
        "topics_var_name": topics_var.name if topics_var else None,
        "date_var_name": date_var.name if date_var else None,
        "skipped_na": 0,
        "skipped_nan_string": 0,
        "failed_json_parse": 0,
        "failed_date_parse": 0,
        "successful_rows": 0,
        "sample_date_string": None,
        "sample_topic_string": None,
        "errors": []
    }

    if not corpus:
        _dump_debug(debug_info)
        return {"topics": [], "hourly": [], "daily": [], "weekly": []}

    records = []
    for inst in corpus:
        val_topic = inst[topics_var]
        val_date = inst[date_var]
        
        # Safe NaN check for Orange Value objects
        if (isinstance(val_date, float) and np.isnan(val_date)) or (isinstance(val_topic, float) and np.isnan(val_topic)):
            debug_info["skipped_na"] += 1
            continue
            
        str_topic = topics_var.str_val(val_topic)
        str_date = date_var.str_val(val_date)
        
        if not debug_info["sample_date_string"]:
            debug_info["sample_date_string"] = str_date
        if not debug_info["sample_topic_string"]:
            debug_info["sample_topic_string"] = str_topic
            
        if str_topic in ["nan", "Unknown", ""] or str_date in ["nan", "Unknown", ""]:
            debug_info["skipped_nan_string"] += 1
            continue
            
        # Parse JSON
        parsed = None
        try:
            parsed = json.loads(str_topic)
        except Exception as e:
            debug_info["failed_json_parse"] += 1
            if len(debug_info["errors"]) < 5:
                debug_info["errors"].append(f"JSON Parse Error: {str(e)} on string: {str_topic[:50]}")
            continue
            
        # Parse Date
        dt = None
        try:
            from Addons.Czech_journals.utils.funcs import to_unix_timestamp
            unix_ts = to_unix_timestamp(str_date)
            if np.isnan(unix_ts):
                raise ValueError("Parsed to NaT")
            dt = pd.to_datetime(unix_ts, unit='s')
        except Exception as e:
            debug_info["failed_date_parse"] += 1
            if len(debug_info["errors"]) < 5:
                debug_info["errors"].append(f"Date Parse Error: {str(e)} on string: {str_date}")
            continue
            
        t_dict = {}
        for item in parsed:
            n = item.get("name")
            v = item.get("value", 0.0)
            if n: t_dict[n] = v
            
        records.append({
            "date": dt,
            **t_dict
        })
        debug_info["successful_rows"] += 1
            
    _dump_debug(debug_info)

    if not records:
        return {"topics": [], "hourly": [], "daily": [], "weekly": []}
        
    df = pd.DataFrame(records)
    df = df.set_index("date")
    df = df.sort_index()
    df = df.fillna(0.0)
    
    topic_cols = [c for c in df.columns if c != "date"]
    
    if use_dominant and topic_cols:
        topic_df = df[topic_cols]
        dominant_cols = topic_df.idxmax(axis=1)
        max_vals = topic_df.max(axis=1)
        
        # Reset all to 0
        df[topic_cols] = 0.0
        
        # Iterate over dominant column assignments and set to 1.0 (where max > 0)
        valid_mask = max_vals > 0
        for col in topic_cols:
            df.loc[(dominant_cols == col) & valid_mask, col] = 1.0

    # Sort topics alphabetically
    topic_cols = sorted(topic_cols)
    palette = ['#3b82f6', '#a855f7', '#06b6d4', '#ef4444', '#f59e0b', '#10b981', '#ec4899', '#6366f1', 
               '#f43f5e', '#8b5cf6', '#14b8a6', '#f97316', '#84cc16', '#0ea5e9']
    
    topics_meta = []
    for i, c in enumerate(topic_cols):
        topics_meta.append({
            "id": c,
            "name": c,
            "color": palette[i % len(palette)]
        })
        
    def trim_zeros(df_agg):
        if df_agg.empty: return df_agg
        mask = (df_agg != 0).any(axis=1)
        if not mask.any(): return df_agg.iloc[0:0]
        
        if remove_empty:
            return df_agg[mask]
        else:
            first_valid = mask.idxmax()
            last_valid = mask[::-1].idxmax()
            return df_agg.loc[first_valid:last_valid]
        
    df_hourly = trim_zeros(df.resample("h").sum().fillna(0))
    df_daily = trim_zeros(df.resample("D").sum().fillna(0))
    df_weekly = trim_zeros(df.resample("W-MON").sum().fillna(0))
    
    # Add trailing padding frame for visual spacing on the right edge of the chart
    if not df_hourly.empty:
        df_hourly.loc[df_hourly.index[-1] + pd.Timedelta(hours=1)] = 0.0
    if not df_daily.empty:
        df_daily.loc[df_daily.index[-1] + pd.Timedelta(days=1)] = 0.0
    if not df_weekly.empty:
        df_weekly.loc[df_weekly.index[-1] + pd.Timedelta(days=7)] = 0.0
    
    def format_daily(ts):
        return f"{ts.day}.{ts.month}\\n{ts.year}"
        
    def format_weekly(ts):
        start = ts - pd.Timedelta(days=ts.weekday())
        end = start + pd.Timedelta(days=6)
        if start.year != end.year:
            return f"{start.day}.{start.month} - {end.day}.{end.month}\\n{start.year}/{end.year}"
        return f"{start.day}.{start.month} - {end.day}.{end.month}\\n{ts.year}"
    
    def to_payload(df_agg, format_func):
        arr = []
        for ts, row in df_agg.iterrows():
            if pd.isna(ts): continue
            time_str = format_func(ts)
            vals = { t: float(row[t]) if not pd.isna(row[t]) else 0.0 for t in topic_cols }
            total = sum(vals.values())
            
            if normalize and total > 0:
                norm_vals = { t: (v / total * 100.0) for t, v in vals.items() }
                arr.append({
                    "time": time_str,
                    "values": norm_vals,
                    "total": 100.0,
                    "true_total": total
                })
            else:
                arr.append({
                    "time": time_str,
                    "values": vals,
                    "total": total
                })
        return arr
        
    return {
        "topics": topics_meta,
        "hourly": to_payload(df_hourly, lambda t: f"{t.day}.{t.month} {t.hour:02d}:00\\n{t.year}"),
        "daily": to_payload(df_daily, format_daily),
        "weekly": to_payload(df_weekly, format_weekly)
    }

def _dump_debug(info):
    try:
        base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', '..', '..', 'PLAYGROUND', 'datadump'))
        os.makedirs(base_dir, exist_ok=True)
        out_path = os.path.join(base_dir, 'topic_trends_debug.json')
        with open(out_path, 'w', encoding='utf-8') as f:
            json.dump(info, f, indent=4, ensure_ascii=False)
    except Exception as e:
        print(f"Failed to write debug info: {e}")
