import os
from .core import get_connection, prune_model_cache

def get_model_cache(urls, task_type, model_hash):
    conn = get_connection()
    c = conn.cursor()
    results = {}
    
    for i in range(0, len(urls), 500):
        chunk = urls[i:i + 500]
        placeholders = ','.join(['?'] * len(chunk))
        params = [task_type, model_hash] + chunk
        c.execute(f"SELECT url, outputs FROM model_cache WHERE task_type = ? AND model_hash = ? AND url IN ({placeholders})", params)
        for row in c.fetchall():
            results[row['url']] = row['outputs']
    conn.close()
    return results

def save_model_cache(task_type, model_hash, results_dict):
    conn = get_connection()
    c = conn.cursor()
    for url, outputs in results_dict.items():
        if url:
            c.execute("""
                INSERT OR REPLACE INTO model_cache (url, task_type, model_hash, outputs)
                VALUES (?, ?, ?, ?)
            """, (url, task_type, model_hash, outputs))
    conn.commit()
    conn.close()
    prune_model_cache()
    
def clear_model_cache(task_type):
    conn = get_connection()
    c = conn.cursor()
    c.execute("DELETE FROM model_cache WHERE task_type = ?", (task_type,))
    conn.commit()
    conn.close()
    prune_model_cache()


import hashlib
import json as _json

def compute_entity_sentiment_hash(base_model_hash, entity_name):
    return hashlib.md5(f"{base_model_hash}:{entity_name}".encode("utf-8")).hexdigest()

def get_entity_sentiment_cache(urls, entity_names, model_hash):
    if not urls or not entity_names:
        return {}
    conn = get_connection()
    c = conn.cursor()
    results = {}
    hash_to_entity = {
        compute_entity_sentiment_hash(model_hash, ent): ent
        for ent in entity_names
    }
    target_hashes = list(hash_to_entity.keys())
    url_chunks = [urls[i:i + 400] for i in range(0, len(urls), 400)]
    hash_chunks = [target_hashes[i:i + 100] for i in range(0, len(target_hashes), 100)]
    for url_chunk in url_chunks:
        for h_chunk in hash_chunks:
            url_ph = ",".join(["?"] * len(url_chunk))
            hash_ph = ",".join(["?"] * len(h_chunk))
            params = ["ENTITY_SENTIMENT"] + h_chunk + url_chunk
            c.execute(
                f"SELECT url, model_hash, outputs FROM model_cache WHERE task_type = ? AND model_hash IN ({hash_ph}) AND url IN ({url_ph})",
                params
            )
            for row in c.fetchall():
                ent = hash_to_entity.get(row["model_hash"])
                if ent:
                    try:
                        results[(row["url"], ent)] = _json.loads(row["outputs"])
                    except Exception:
                        results[(row["url"], ent)] = []
    conn.close()
    return results

def save_entity_sentiment_cache(model_hash, mentions_by_pair):
    if not mentions_by_pair:
        return
    conn = get_connection()
    c = conn.cursor()
    rows = []
    for (url, entity_name), mentions in mentions_by_pair.items():
        if url and entity_name:
            ent_hash = compute_entity_sentiment_hash(model_hash, entity_name)
            rows.append((url, "ENTITY_SENTIMENT", ent_hash, _json.dumps(mentions, ensure_ascii=False)))
    if rows:
        c.executemany(
            "INSERT OR REPLACE INTO model_cache (url, task_type, model_hash, outputs, last_accessed) VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)",
            rows
        )
    conn.commit()
    conn.close()
    prune_model_cache()

def compute_insights_hash(model_name, level="sub"):
    key = f"{model_name}:{level}"
    return hashlib.md5(key.encode("utf-8")).hexdigest()

def get_insights_cache(model_name, level="sub"):
    if not model_name:
        return None
    m_hash = compute_insights_hash(model_name, level)
    conn = get_connection()
    c = conn.cursor()
    c.execute(
        "SELECT outputs FROM model_cache WHERE task_type = 'INSIGHTS' AND model_hash = ? AND url = ?",
        (m_hash, model_name)
    )
    row = c.fetchone()
    conn.close()
    if not row:
        return None
    try:
        return _json.loads(row["outputs"])
    except Exception:
        return None

def save_insights_cache(model_name, level, stored_n, raw_topics):
    if not model_name:
        return
    m_hash = compute_insights_hash(model_name, level)
    payload = {
        "model_name": model_name,
        "level": level,
        "stored_n": stored_n,
        "raw_topics": raw_topics
    }
    conn = get_connection()
    c = conn.cursor()
    c.execute(
        "INSERT OR REPLACE INTO model_cache (url, task_type, model_hash, outputs, last_accessed) VALUES (?, 'INSIGHTS', ?, ?, CURRENT_TIMESTAMP)",
        (model_name, m_hash, _json.dumps(payload, ensure_ascii=False))
    )
    conn.commit()
    conn.close()
    prune_model_cache()

def clear_insights_cache():
    clear_model_cache("INSIGHTS")
    cache_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "DATA", "topicinsight")
    if os.path.exists(cache_dir):
        for fname in os.listdir(cache_dir):
            if fname.endswith(".json"):
                try:
                    os.remove(os.path.join(cache_dir, fname))
                except Exception:
                    pass

def clear_topic_cache():
    conn = get_connection()
    c = conn.cursor()
    c.execute("DELETE FROM model_cache WHERE task_type = 'TOPIC'")
    conn.commit()
    conn.close()
    prune_model_cache()

def get_ner_cleaner_rules():
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT url, outputs FROM model_cache WHERE task_type = 'NER_RULES'")
    rows = c.fetchall()
    conn.close()
    rules = {}
    for r in rows:
        try:
            rules[r["url"]] = _json.loads(r["outputs"])
        except Exception:
            pass
    return rules

def save_ner_cleaner_rules(rules_dict):
    if not rules_dict:
        return
    conn = get_connection()
    c = conn.cursor()
    for main_ent, data in rules_dict.items():
        if isinstance(data, list):
            data = {"variants": data, "ignore": False, "override": "Original", "auto_run": False}
        m_hash = hashlib.md5(main_ent.encode("utf-8")).hexdigest()
        c.execute("SELECT outputs FROM model_cache WHERE task_type = 'NER_RULES' AND url = ?", (main_ent,))
        row = c.fetchone()
        existing = {}
        if row and row["outputs"]:
            try:
                existing = _json.loads(row["outputs"])
            except Exception:
                existing = {}
        merged_variants = list(dict.fromkeys(existing.get("variants", []) + data.get("variants", [])))
        merged_data = {
            "variants": merged_variants,
            "ignore": data.get("ignore", existing.get("ignore", False)),
            "override": data.get("override", existing.get("override", "Original")),
            "auto_run": data.get("auto_run", existing.get("auto_run", True))
        }
        c.execute("""
            INSERT OR REPLACE INTO model_cache (url, task_type, model_hash, outputs, last_accessed)
            VALUES (?, 'NER_RULES', ?, ?, CURRENT_TIMESTAMP)
        """, (main_ent, m_hash, _json.dumps(merged_data, ensure_ascii=False)))
    conn.commit()
    conn.close()
    prune_model_cache()

def clear_ner_cleaner_rules():
    conn = get_connection()
    c = conn.cursor()
    c.execute("DELETE FROM model_cache WHERE task_type = 'NER_RULES'")
    conn.commit()
    conn.close()
    prune_model_cache()

def get_baseline_cache(profile_hash):
    if not profile_hash:
        return None
    conn = get_connection()
    c = conn.cursor()
    c.execute(
        "SELECT outputs FROM model_cache WHERE task_type = 'THEMES' AND model_hash = ?",
        (profile_hash,)
    )
    row = c.fetchone()
    conn.close()
    if not row or not row["outputs"]:
        return None
    try:
        return _json.loads(row["outputs"])
    except Exception:
        return None

def save_baseline_cache(profile_hash, start_date, end_date, profile_data):
    if not profile_hash or not profile_data:
        return
    url_key = f"baseline:{start_date}:{end_date}"
    conn = get_connection()
    c = conn.cursor()
    c.execute(
        "INSERT OR REPLACE INTO model_cache (url, task_type, model_hash, outputs, last_accessed) VALUES (?, 'THEMES', ?, ?, CURRENT_TIMESTAMP)",
        (url_key, profile_hash, _json.dumps(profile_data, ensure_ascii=False))
    )
    conn.commit()
    conn.close()
    prune_model_cache()

def clear_theme_cache():
    conn = get_connection()
    c = conn.cursor()
    c.execute("DELETE FROM model_cache WHERE task_type = 'THEMES'")
    conn.commit()
    conn.close()
    prune_model_cache()

