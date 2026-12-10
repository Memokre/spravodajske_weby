from .core import init_db, get_connection, get_cache_limits

def get_lemmas_batch(raw_texts):
    if not raw_texts:
        return {}
    init_db()
    conn = get_connection()
    c = conn.cursor()
    try:
        unique_texts = list(set(raw_texts))
        results = {}
        # SQLite max variables is usually 999, so we chunk in 500s
        for chunk_start in range(0, len(unique_texts), 500):
            chunk = unique_texts[chunk_start:chunk_start + 500]
            placeholders = ','.join(['?'] * len(chunk))
            
            c.execute(f"SELECT raw_text, lemma_text, pos_tag FROM stanza_cache WHERE raw_text IN ({placeholders})", chunk)
            rows = c.fetchall()
            
            if rows:
                hit_texts = []
                for row in rows:
                    results[row['raw_text']] = {'lemma': row['lemma_text'], 'pos': row['pos_tag']}
                    hit_texts.append(row['raw_text'])
                
                hit_placeholders = ','.join(['?'] * len(hit_texts))
                c.execute(
                    f"UPDATE stanza_cache SET last_accessed = CURRENT_TIMESTAMP "
                    f"WHERE raw_text IN ({hit_placeholders}) AND last_accessed < datetime('now', '-16 hours')",
                    hit_texts,
                )
        
        conn.commit()
        return results
    except Exception as e:
        print(f"Cache read error: {e}")
        return {}
    finally:
        conn.close()

def save_lemmas_batch(mapping_data):
    if not mapping_data:
        return
    init_db()
    conn = get_connection()
    c = conn.cursor()
    try:
        to_insert = []
        for raw, data in mapping_data.items():
            to_insert.append((raw, data.get('lemma', ''), data.get('pos', '')))
            
        c.executemany('''
            INSERT OR REPLACE INTO stanza_cache (raw_text, lemma_text, pos_tag, last_accessed)
            VALUES (?, ?, ?, CURRENT_TIMESTAMP)
        ''', to_insert)
        conn.commit()
    except Exception as e:
        print(f"Cache write error: {e}")
    finally:
        conn.close()

def prune_lemmas_cache(limit=None, headroom=0.0):
    if limit is None:
        cfg = get_cache_limits()
        if not cfg.get("stanza_enabled", True):
            return 0
        limit = cfg.get("stanza_limit", 500000)
    limit = max(1, int(limit))
    init_db()
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute("SELECT MAX(rowid) FROM stanza_cache")
        max_rowid = c.fetchone()[0] or 0
        if max_rowid <= limit:
            return 0
        c.execute("SELECT COUNT(*) FROM stanza_cache")
        count = c.fetchone()[0]
        if count <= limit:
            return 0
        headroom = min(max(float(headroom), 0.0), 0.5)
        target = max(1, int(limit * (1.0 - headroom)))
        overflow = count - target
        c.execute(
            "DELETE FROM stanza_cache WHERE raw_text IN ("
            "SELECT raw_text FROM stanza_cache "
            "ORDER BY last_accessed ASC, LENGTH(raw_text) DESC "
            "LIMIT ?"
            ")",
            (overflow,),
        )
        deleted = conn.execute("SELECT changes()").fetchone()[0]
        conn.commit()
        return deleted
    except Exception:
        return 0
    finally:
        conn.close()

get_cached_stanza_lemmas = get_lemmas_batch
save_cached_stanza_lemmas = save_lemmas_batch
