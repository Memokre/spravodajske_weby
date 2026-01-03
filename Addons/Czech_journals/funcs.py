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

    # All these must be Metas because they are Strings
    title_var = StringVariable("title")
    source_var = StringVariable("source")
    author_var = StringVariable("author")
    text_var = StringVariable("full_content")
    url_var = StringVariable("url")
    snippet_var = StringVariable("content_snippet")
    date_var = TimeVariable("date_published")

    meta_values = [] 
    
    for row in rows:
        # Handle Date keys from both Scraper (date) and DB (date_published)
        val = row.get('date_published') or row.get('date')
        time_val = float('nan')
        
        if isinstance(val, (int, float)):
            time_val = float(val)
        elif isinstance(val, str) and val.strip() and val != 'None':
            try:
                dt = datetime.fromisoformat(val)
                time_val = dt.timestamp()
            except:
                try: 
                    time_val = float(val)
                except: 
                    pass
            
        # Meta values must match the order of meta_vars in the Domain below
        meta_values.append([
            str(row.get('title', 'Unknown')),
            str(row.get('source', 'Unknown')),
            str(row.get('author', 'Unknown')),
            str(row.get('full_content', '')),
            str(row.get('url', '')),
            str(row.get('content_snippet', '')),
            time_val
        ])

    # Logic: attributes=[] ensures X is empty/numeric, avoiding the AttributeError
    domain = Domain(
        attributes=[], 
        metas=[title_var, source_var, author_var, text_var, url_var, snippet_var, date_var]
    )

    X = np.empty((len(rows), 0))
    M = np.array(meta_values, dtype=object)
    Y = None 

    try:
        corpus = Corpus.from_numpy(domain, X, Y, metas=M)
        corpus.set_text_features([text_var])
        corpus.set_title_variable(title_var)
        return corpus
    except Exception as e:
        print(f"DEBUG ERROR: {e}")
        return Table.from_numpy(domain, X, Y, metas=M)