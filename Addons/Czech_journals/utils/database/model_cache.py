import contextlib
import os
import hashlib
import json as _json
from .core import get_connection, prune_model_cache

_INVALID_CACHE_URLS = {"", "nan", "none", "null", "?", "unknown", "n/a"}


def is_valid_cache_url(url):
    if url is None:
        return False
    s = str(url).strip()
    if s.lower() in _INVALID_CACHE_URLS:
        return False
    if s.isdigit() and len(s) < 6:
        return False
    return True


def make_cache_key(url, text="", extra=""):
    if not is_valid_cache_url(url):
        return None
    base = str(url).strip()
    if text or extra:
        digest = hashlib.md5(f"{text}|{extra}".encode("utf-8")).hexdigest()[:12]
        return f"{base}#{digest}"
    return base


def get_model_cache(urls, task_type, model_hash):
    valid_urls = [u for u in urls if is_valid_cache_url(u)]
    if not valid_urls:
        return {}
    results = {}
    with contextlib.closing(get_connection()) as conn:
        c = conn.cursor()
        for i in range(0, len(valid_urls), 500):
            chunk = valid_urls[i:i + 500]
            placeholders = ','.join(['?'] * len(chunk))
            params = [task_type, model_hash] + chunk
            c.execute(f"SELECT url, outputs FROM model_cache WHERE task_type = ? AND model_hash = ? AND url IN ({placeholders})", params)
            for row in c.fetchall():
                results[row['url']] = row['outputs']
    return results


def get_stanza_article_cache(urls, allow_fast=True):
    valid_urls = [u for u in urls if is_valid_cache_url(u)]
    if not valid_urls:
        return {}
    results = get_model_cache(valid_urls, "STANZA", "detailed")
    if allow_fast:
        missing = [u for u in valid_urls if u not in results]
        if missing:
            fast_hits = get_model_cache(missing, "STANZA", "fast")
            results.update(fast_hits)
    return results

def save_model_cache(task_type, model_hash, results_dict):
    if not results_dict:
        return
    saved = 0
    with contextlib.closing(get_connection()) as conn:
        c = conn.cursor()
        for url, outputs in results_dict.items():
            if is_valid_cache_url(url) and outputs is not None and str(outputs).strip() != "":
                c.execute("""
                    INSERT OR REPLACE INTO model_cache (url, task_type, model_hash, outputs)
                    VALUES (?, ?, ?, ?)
                """, (url, task_type, model_hash, outputs))
                saved += 1
        conn.commit()
    if saved:
        prune_model_cache()
    
def clear_model_cache(task_type):
    with contextlib.closing(get_connection()) as conn:
        c = conn.cursor()
        c.execute("DELETE FROM model_cache WHERE task_type = ?", (task_type,))
        conn.commit()
    prune_model_cache()

def compute_entity_sentiment_hash(base_model_hash, entity_name):
    return hashlib.md5(f"{base_model_hash}:{entity_name}".encode("utf-8")).hexdigest()

def get_entity_sentiment_cache(urls, entity_names, model_hash):
    if not urls or not entity_names:
        return {}
    results = {}
    hash_to_entity = {
        compute_entity_sentiment_hash(model_hash, ent): ent
        for ent in entity_names
    }
    target_hashes = list(hash_to_entity.keys())
    url_chunks = [urls[i:i + 400] for i in range(0, len(urls), 400)]
    hash_chunks = [target_hashes[i:i + 100] for i in range(0, len(target_hashes), 100)]
    with contextlib.closing(get_connection()) as conn:
        c = conn.cursor()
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
    return results

def save_entity_sentiment_cache(model_hash, mentions_by_pair):
    if not mentions_by_pair:
        return
    rows = []
    for (url, entity_name), mentions in mentions_by_pair.items():
        if url and entity_name:
            ent_hash = compute_entity_sentiment_hash(model_hash, entity_name)
            rows.append((url, "ENTITY_SENTIMENT", ent_hash, _json.dumps(mentions, ensure_ascii=False)))
    if rows:
        with contextlib.closing(get_connection()) as conn:
            c = conn.cursor()
            c.executemany(
                "INSERT OR REPLACE INTO model_cache (url, task_type, model_hash, outputs, last_accessed) VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)",
                rows
            )
            conn.commit()
    prune_model_cache()

def compute_insights_hash(model_name, level="sub"):
    key = f"{model_name}:{level}"
    return hashlib.md5(key.encode("utf-8")).hexdigest()

def get_insights_cache(model_name, level="sub"):
    if not model_name:
        return None
    m_hash = compute_insights_hash(model_name, level)
    with contextlib.closing(get_connection()) as conn:
        c = conn.cursor()
        c.execute(
            "SELECT outputs FROM model_cache WHERE task_type = 'INSIGHTS' AND model_hash = ? AND url = ?",
            (m_hash, model_name)
        )
        row = c.fetchone()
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
    with contextlib.closing(get_connection()) as conn:
        c = conn.cursor()
        c.execute(
            "INSERT OR REPLACE INTO model_cache (url, task_type, model_hash, outputs, last_accessed) VALUES (?, 'INSIGHTS', ?, ?, CURRENT_TIMESTAMP)",
            (model_name, m_hash, _json.dumps(payload, ensure_ascii=False))
        )
        conn.commit()
    prune_model_cache()

def clear_insights_cache():
    clear_model_cache("INSIGHTS")
    addon_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    cache_dir = os.path.join(addon_root, "DATA", "topicinsight")
    if os.path.exists(cache_dir):
        for fname in os.listdir(cache_dir):
            if fname.endswith(".json"):
                try:
                    os.remove(os.path.join(cache_dir, fname))
                except Exception:
                    pass

def clear_topic_cache():
    with contextlib.closing(get_connection()) as conn:
        c = conn.cursor()
        c.execute("DELETE FROM model_cache WHERE task_type = 'TOPIC'")
        conn.commit()
    prune_model_cache()

def get_ner_cleaner_rules():
    with contextlib.closing(get_connection()) as conn:
        c = conn.cursor()
        c.execute("SELECT main_entity, rules_json FROM ner_cleaner_rules")
        rows = c.fetchall()
    rules = {}
    for r in rows:
        try:
            rules[r["main_entity"]] = _json.loads(r["rules_json"])
        except Exception:
            pass
    return rules

def save_ner_cleaner_rules(rules_dict, replace=False):
    with contextlib.closing(get_connection()) as conn:
        c = conn.cursor()
        if replace:
            c.execute("DELETE FROM ner_cleaner_rules")
        if not rules_dict:
            conn.commit()
            return
        for main_ent, data in rules_dict.items():
            if isinstance(data, list):
                data = {"variants": data, "ignore": False, "override": "Original", "auto_run": False}
            if replace:
                final_data = {
                    "variants": list(dict.fromkeys(data.get("variants", []))),
                    "ignore": bool(data.get("ignore", False)),
                    "override": data.get("override", "Original"),
                    "auto_run": bool(data.get("auto_run", True)),
                }
            else:
                c.execute("SELECT rules_json FROM ner_cleaner_rules WHERE main_entity = ?", (main_ent,))
                row = c.fetchone()
                existing = {}
                if row and row["rules_json"]:
                    try:
                        existing = _json.loads(row["rules_json"])
                    except Exception:
                        existing = {}
                merged_variants = list(dict.fromkeys(existing.get("variants", []) + data.get("variants", [])))
                final_data = {
                    "variants": merged_variants,
                    "ignore": data.get("ignore", existing.get("ignore", False)),
                    "override": data.get("override", existing.get("override", "Original")),
                    "auto_run": data.get("auto_run", existing.get("auto_run", True)),
                }
            c.execute("""
                INSERT OR REPLACE INTO ner_cleaner_rules (main_entity, rules_json, updated_at)
                VALUES (?, ?, CURRENT_TIMESTAMP)
            """, (main_ent, _json.dumps(final_data, ensure_ascii=False)))
        conn.commit()

def clear_ner_cleaner_rules():
    with contextlib.closing(get_connection()) as conn:
        c = conn.cursor()
        c.execute("DELETE FROM ner_cleaner_rules")
        conn.commit()

def clear_theme_cache():
    with contextlib.closing(get_connection()) as conn:
        c = conn.cursor()
        c.execute("DELETE FROM model_cache WHERE task_type = 'THEMES'")
        conn.commit()
    prune_model_cache()

