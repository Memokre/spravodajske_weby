import numpy as np
from datetime import datetime
from typing import Dict, Any, Optional, List

# --- ORANGE IMPORTS ---
try:
    from Orange.data import Table, Domain, StringVariable, TimeVariable
    from orangecontrib.text.corpus import Corpus
    HAS_ORANGE = True
except ImportError:
    HAS_ORANGE = False

# --- CORPUS TRANSFORMER ---
def transform_to_corpus(rows: List[Dict[str, Any]]) -> Optional['Corpus']:
    """
    Manually converts a list of dictionaries (from DB) into an Orange Corpus.
    """
    if not HAS_ORANGE or not rows:
        return None

    # 1. Define Variables (The Domain)
    text_var = StringVariable("full_content")  # The main text
    title_var = StringVariable("title")        # The title
    
    # Metadata variables
    url_var = StringVariable("url")
    author_var = StringVariable("author")
    source_var = StringVariable("source")
    snippet_var = StringVariable("content_snippet")
    
    # Time variable (TimeVariable stores data as float timestamps)
    date_var = TimeVariable("date_published")

    # 2. Prepare Data
    metas = []
    times = []
    
    for row in rows:
        # -- Parse Date --
        raw_date = str(row.get('date_published', ''))
        time_val = float('nan')
        
        if raw_date and raw_date != 'None':
            try:
                # Try ISO format (YYYY-MM-DD)
                dt = datetime.fromisoformat(raw_date)
                time_val = dt.timestamp()
            except ValueError:
                try:
                    # Try format with T but no seconds
                    dt = datetime.strptime(raw_date, "%Y-%m-%dT%H:%M:%S") 
                    time_val = dt.timestamp()
                except:
                    pass 
            
        times.append(time_val)

        # -- Prepare Strings --
        # Note: 'tags' was removed from scraper, so we don't include it here
        metas.append([
            str(row.get('full_content', '')),
            str(row.get('title', 'Unknown')),
            str(row.get('url', '')),
            str(row.get('author', '')),
            str(row.get('source', '')),
            str(row.get('content_snippet', ''))
        ])

    # 3. Create Domain
    # Order matches the 'metas' list + the 'times' list
    meta_vars = [text_var, title_var, url_var, author_var, source_var, snippet_var, date_var]
    domain = Domain(attributes=[], class_vars=[], metas=meta_vars)

    # 4. Combine Data for Orange
    X = np.zeros((len(rows), 0)) # Empty main attributes
    Y = None
    
    # Combine string metas and time column
    M_strings = np.array(metas, dtype=object)
    M_time = np.array(times).reshape(-1, 1)
    
    # Stack them horizontally
    M = np.hstack((M_strings, M_time))

    # 5. Create Corpus Directly
    try:
        # Use Corpus.from_numpy (safest approach)
        corpus = Corpus.from_numpy(
            domain, 
            X, 
            Y, 
            metas=M
        )
        
        # Set text features manually (Crucial for Bag of Words)
        corpus.set_text_features([text_var])
        
        # Set title for viewer
        corpus.set_title_variable(title_var)
        
        return corpus
        
    except Exception as e:
        # print(f"Corpus creation failed: {e}")
        # Fallback: Create normal table
        return Table.from_numpy(domain, X, Y, metas=M)