from .core import init_db, get_connection, get_cache_limits

def _ns_key(raw_text, namespace="lemmatizer"):
    if not namespace or namespace == "lemmatizer":
        return raw_text
    return f"{namespace}\x00{raw_text}"


def _un_ns_key(stored_key, namespace="lemmatizer"):
    if not namespace or namespace == "lemmatizer":
        return stored_key
    prefix = f"{namespace}\x00"
    if stored_key.startswith(prefix):
        return stored_key[len(prefix):]
    return stored_key


def get_lemmas_batch(raw_texts, namespace="lemmatizer"):
    if not raw_texts:
        return {}
    init_db()
    conn = get_connection()
    c = conn.cursor()
    try:
        unique_keys = list({_ns_key(t, namespace) for t in raw_texts})
        results = {}
        for chunk_start in range(0, len(unique_keys), 500):
            chunk = unique_keys[chunk_start:chunk_start + 500]
            placeholders = ','.join(['?'] * len(chunk))

            c.execute(f"SELECT raw_text, lemma_text, pos_tag FROM stanza_cache WHERE raw_text IN ({placeholders})", chunk)
            rows = c.fetchall()

            if rows:
                hit_texts = []
                for row in rows:
                    orig_raw = _un_ns_key(row['raw_text'], namespace)
                    results[orig_raw] = {'lemma': row['lemma_text'], 'pos': row['pos_tag']}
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

def save_lemmas_batch(mapping_data, namespace="lemmatizer"):
    if not mapping_data:
        return
    init_db()
    conn = get_connection()
    c = conn.cursor()
    try:
        to_insert = []
        for raw, data in mapping_data.items():
            lemma_val = data.get('lemma', '')
            pos_val = data.get('pos', '')
            if raw and lemma_val:
                to_insert.append((_ns_key(raw, namespace), lemma_val, pos_val))
        if not to_insert:
            return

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
