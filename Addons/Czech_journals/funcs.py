import numpy as np
from datetime import datetime
from typing import Dict, Any, Optional, List

try:
    from Orange.data import Table, Domain, StringVariable, TimeVariable
    from orangecontrib.text.corpus import Corpus
    HAS_ORANGE = True
except ImportError:
    HAS_ORANGE = False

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

    
    meta_values = [] 
    for row in rows:
        if row is None:
            continue
        val = row.get('date_published') or row.get('date')
        time_val = float('nan')
        
        if isinstance(val, (int, float)):
            time_val = float(val)
        elif isinstance(val, str) and val.strip() and val != 'None':
            try:
                dt = datetime.fromisoformat(val)
                time_val = dt.timestamp()
            except:
                try: time_val = float(val)
                except: pass
            
        meta_values.append([
            str(row.get('title', 'Unknown')),
            str(row.get('source', 'Unknown')),
            str(row.get('author', 'Unknown')),
            str(row.get('full_content', '')),
            str(row.get('url', '')),
            time_val,
            str(row.get('tagged_content', '')),
            str(row.get('filtered_content', ''))
        ])

    domain = Domain(attributes=[], metas=[title_var, source_var, author_var, text_var, url_var, date_var, tagged_var, filtered_var])
    X = np.empty((len(rows), 0))
    M = np.array(meta_values, dtype=object)
    
    try:
        # HIGHLIGHTING FIX: Instantiate the corpus first, set the text features, and then return it
        corpus = Corpus.from_numpy(domain, X, None, metas=M)
        corpus.set_text_features([text_var, filtered_var])
        return corpus
    except Exception:
        return None