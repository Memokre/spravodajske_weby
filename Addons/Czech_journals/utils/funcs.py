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
    """
    Centralized date/time converter.
    Converts various input formats (ISO string, unix float, human-readable string)
    into a standard Unix timestamp (float).
    Returns float('nan') on failure.
    """
    if val is None:
        return float('nan')
    
    # Handle datetime objects
    if isinstance(val, datetime):
        return val.timestamp()
        
    # Handle strings
    if isinstance(val, str):
        val = val.strip()
        if not val or val.lower() in ('none', 'nan', 'unknown', 'null'):
            return float('nan')
        try:
            return float(val)
        except ValueError:
            pass
        try:
            dt = dateutil.parser.parse(val)
            return dt.timestamp()
        except Exception:
            return float('nan')
            
    # Fallback for ints, floats, numpy types, and Orange.data.Value
    try:
        return float(val)
    except (TypeError, ValueError):
        return float('nan')

def from_unix_timestamp(ts: float, default: str = "Unknown") -> str:
    """
    Converts a Unix timestamp back to a standard ISO datetime string.
    """
    try:
        if np.isnan(ts):
            return default
        return datetime.fromtimestamp(ts).isoformat()
    except Exception:
        return default

def transform_to_corpus(rows: List[Dict[str, Any]]) -> Optional['Corpus']:
    if not HAS_ORANGE or not rows:
        return None

    title_var = StringVariable("title")
    source_var = StringVariable("source")
    author_var = StringVariable("author")
    text_var = StringVariable("full_content")
    url_var = StringVariable("url")
    date_var = TimeVariable("date_published")
    tagged_var = StringVariable("tagged_content")
    filtered_var = StringVariable("filtered_content")

    base_keys = {'title', 'source', 'author', 'full_content', 'url', 'date_published', 'date', 'tagged_content', 'filtered_content'}
    
    extra_keys = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        for k in row.keys():
            if k not in base_keys and k not in extra_keys:
                extra_keys.append(k)

    extra_vars = [StringVariable(k) for k in extra_keys]
    all_metas = [title_var, source_var, author_var, text_var, url_var, date_var, tagged_var, filtered_var] + extra_vars
    domain = Domain(attributes=[], metas=all_metas)

    meta_values = []
    for row in rows:
        if row is None:
            continue
        val = row.get('date_published') or row.get('date')
        time_val = to_unix_timestamp(val)

        row_vals = [
            str(row.get('title', 'Unknown')),
            str(row.get('source', 'Unknown')),
            str(row.get('author', 'Unknown')),
            str(row.get('full_content', '')),
            str(row.get('url', '')),
            time_val,
            str(row.get('tagged_content', '')),
            str(row.get('filtered_content', ''))
        ]
        for k in extra_keys:
            extra_val = row.get(k, '')
            row_vals.append("" if extra_val is None else str(extra_val))

        meta_values.append(row_vals)

    X = np.empty((len(rows), 0))
    M = np.array(meta_values, dtype=object)

    try:
        corpus = Corpus.from_numpy(domain, X, None, metas=M)
        corpus.set_text_features([text_var, filtered_var])
        return corpus
    except Exception:
        return None