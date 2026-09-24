import re
import math
import numpy as np
from datetime import datetime
from typing import Dict, Any, Optional, List

try:
    from Orange.data import Table, Domain, StringVariable, TimeVariable
    from orangecontrib.text.corpus import Corpus
    HAS_ORANGE = True
except ImportError:
    HAS_ORANGE = False
import dateutil.parser

def to_unix_timestamp(val: Any) -> float:
    if val is None:
        return float('nan')
    if hasattr(val, "is_special") and val.is_special():
        return float('nan')
    if hasattr(val, "value"):
        val = val.value
    if isinstance(val, (int, float, np.number)):
        if math.isnan(val):
            return float('nan')
        f_val = float(val)
        if f_val > 1000000000000:
            f_val /= 1000.0
        return f_val
    if isinstance(val, datetime):
        return val.timestamp()
    if hasattr(val, "timestamp") and callable(getattr(val, "timestamp")):
        try:
            return val.timestamp()
        except Exception:
            pass
    s = str(val).strip()
    if not s or s.lower() in ('none', 'nan', 'unknown', 'null', '?'):
        return float('nan')
    try:
        f_val = float(s)
        if not math.isnan(f_val):
            if f_val > 1000000000000:
                f_val /= 1000.0
            return f_val
    except ValueError:
        pass
    s_cleaned = re.sub(r'(\d+)\.\s*(\d+)\.\s*(\d{4})', r'\1.\2.\3', s)
    try:
        dt = datetime.fromisoformat(s_cleaned)
        return dt.timestamp()
    except Exception:
        pass
    try:
        dt = dateutil.parser.parse(s_cleaned, dayfirst=True)
        return dt.timestamp()
    except Exception:
        pass
    try:
        import pandas as pd
        dt = pd.to_datetime(s_cleaned, dayfirst=True)
        return dt.timestamp()
    except Exception:
        return float('nan')

def from_unix_timestamp(ts: float, default: str = "Unknown") -> str:
    try:
        if np.isnan(ts):
            return default
        return datetime.fromtimestamp(ts).isoformat()
    except Exception:
        return default

def transform_to_corpus(rows: List[Dict[str, Any]]) -> Optional['Corpus']:
    if not HAS_ORANGE or not rows:
        return None

    valid_rows = [r for r in rows if isinstance(r, dict)]
    if not valid_rows:
        return None

    all_keys = set()
    for r in valid_rows:
        all_keys.update(r.keys())

    title_var = StringVariable("title")
    source_var = StringVariable("source")
    author_var = StringVariable("author")
    url_var = StringVariable("url")
    date_var = TimeVariable("date_published", have_date=1, have_time=1)

    all_metas = [title_var, source_var, author_var, url_var, date_var]

    text_var = None
    if "full_content" in all_keys:
        text_var = StringVariable("full_content")
        all_metas.append(text_var)

    tagged_var = None
    if "tagged_content" in all_keys:
        tagged_var = StringVariable("tagged_content")
        all_metas.append(tagged_var)

    filtered_var = None
    if "filtered_content" in all_keys:
        filtered_var = StringVariable("filtered_content")
        all_metas.append(filtered_var)

    base_keys = {'title', 'source', 'author', 'full_content', 'url', 'date_published', 'date', 'tagged_content', 'filtered_content'}
    extra_keys = []
    for r in valid_rows:
        for k in r.keys():
            if k not in base_keys and k not in extra_keys:
                extra_keys.append(k)

    extra_vars = [StringVariable(k) for k in extra_keys]
    all_metas.extend(extra_vars)

    domain = Domain(attributes=[], metas=all_metas)

    meta_values = []
    for row in valid_rows:
        val = (
            row.get('date_published')
            or row.get('date')
            or row.get('datetime')
            or row.get('published')
            or row.get('scraped_at')
            or row.get('created')
        )
        time_val = to_unix_timestamp(val)

        row_vals = [
            str(row.get('title', 'Unknown')),
            str(row.get('source', 'Unknown')),
            str(row.get('author', 'Unknown')),
            str(row.get('url', '')),
            time_val
        ]
        if text_var is not None:
            row_vals.append(str(row.get('full_content', '')))
        if tagged_var is not None:
            row_vals.append(str(row.get('tagged_content', '')))
        if filtered_var is not None:
            row_vals.append(str(row.get('filtered_content', '')))

        for k in extra_keys:
            extra_val = row.get(k, '')
            row_vals.append("" if extra_val is None else str(extra_val))

        meta_values.append(row_vals)

    X = np.empty((len(valid_rows), 0))
    M = np.array(meta_values, dtype=object)

    try:
        corpus = Corpus.from_numpy(domain, X, None, metas=M)
        text_features = []
        if filtered_var is not None:
            text_features.append(filtered_var)
        if text_var is not None:
            text_features.append(text_var)
        if text_features:
            corpus.set_text_features(text_features)
        return corpus
    except Exception:
        return None

def mark_workflow_unsaved(widget: Any) -> None:
    marked = False
    try:
        if getattr(widget, "signalManager", None) is not None:
            scheme = widget.signalManager.parent()
            if scheme is not None:
                if hasattr(scheme, "sync_node_properties"):
                    scheme.sync_node_properties()
                parent = getattr(scheme, "parent", lambda: None)()
                if parent is not None:
                    if hasattr(parent, "scheme_widget") and parent.scheme_widget is not None:
                        parent.scheme_widget.setModified(True)
                        parent.scheme_widget.setWindowModified(True)
                        parent.scheme_widget.modificationChanged.emit(True)
                        marked = True
                    if hasattr(parent, "setWindowModified"):
                        parent.setWindowModified(True)
                        marked = True
    except Exception:
        pass

    if not marked:
        try:
            from AnyQt.QtWidgets import QApplication
            for top_w in QApplication.topLevelWidgets():
                if hasattr(top_w, "scheme_widget") and top_w.scheme_widget is not None:
                    try:
                        top_w.scheme_widget.setModified(True)
                        top_w.scheme_widget.setWindowModified(True)
                        top_w.scheme_widget.modificationChanged.emit(True)
                        top_w.setWindowModified(True)
                        marked = True
                    except Exception:
                        pass
        except Exception:
            pass