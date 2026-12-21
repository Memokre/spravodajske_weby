import sqlite3
import os
import json
from urllib.parse import urlparse

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PACKAGE_DATA_DIR = os.path.abspath(os.path.join(CURRENT_DIR, "..", "..", "DATA"))
PROJECT_ROOT = os.path.abspath(os.path.join(CURRENT_DIR, "..", "..", "..", ".."))

DB_NAME = "czech_news.sqlite"
LEGACY_DB_PATH = os.path.join(PACKAGE_DATA_DIR, "DATABASE", DB_NAME)


def _resolve_db_dir():
    env_dir = os.environ.get("CZECH_JOURNALS_DATA_DIR")
    if env_dir:
        return os.path.join(env_dir, "database")
    try:
        from Orange.misc.environ import data_dir
        return os.path.join(data_dir(), "czech_journals", "database")
    except Exception:
        return os.path.join(os.path.expanduser("~"), ".orange-czech-journals", "database")


DB_DIR = _resolve_db_dir()
os.makedirs(DB_DIR, exist_ok=True)
DB_PATH = os.path.join(DB_DIR, DB_NAME)

_KNOWN_BIGRAMS_CACHE = None

def get_all_known_bigrams():
    global _KNOWN_BIGRAMS_CACHE
    if _KNOWN_BIGRAMS_CACHE is not None:
        return _KNOWN_BIGRAMS_CACHE
    bigrams_path = os.path.join(PACKAGE_DATA_DIR, "known_bigrams.json")
    if not os.path.exists(bigrams_path):
        alt_path = os.path.join(PROJECT_ROOT, "Addons", "Czech_journals", "DATA", "known_bigrams.json")
        if os.path.exists(alt_path):
            bigrams_path = alt_path
    if os.path.exists(bigrams_path):
        try:
            with open(bigrams_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    _KNOWN_BIGRAMS_CACHE = set(data)
                elif isinstance(data, dict):
                    _KNOWN_BIGRAMS_CACHE = set(data.keys())
                else:
                    _KNOWN_BIGRAMS_CACHE = set()
        except Exception:
            _KNOWN_BIGRAMS_CACHE = set()
    else:
        _KNOWN_BIGRAMS_CACHE = set()
    return _KNOWN_BIGRAMS_CACHE

def get_root_domain(url: str) -> str:
    """Extracts root domain (e.g., seznam.cz) from URL."""
    try:
        netloc = urlparse(url).netloc.lower()
        parts = netloc.split('.')
        if len(parts) >= 2:
            # Handle cases like .co.uk if necessary, but for CZ news last two is usually fine
            return ".".join(parts[-2:])
        return netloc
    except:
        return "unknown"

SCHEMA_VERSION = 1

def get_connection(path=DB_PATH, timeout=5.0):
    conn = sqlite3.connect(path, timeout=timeout)
    conn.execute("PRAGMA synchronous = NORMAL")
    conn.row_factory = sqlite3.Row
    return conn

def fix_unknown_entries():
    print("Running database cleanup: Fixing unknown domains/sources...")
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute("SELECT id, url FROM articles WHERE domain IS NULL OR TRIM(domain) = '' OR domain = 'unknown'")
        rows = c.fetchall()
        if not rows:
            return
        updates = []
        for r in rows:
            root = get_root_domain(r['url'])
            updates.append((root, root, r['id']))
        c.executemany("UPDATE articles SET domain = ?, source = ? WHERE id = ?", updates)
        conn.commit()
        print(f"Cleanup complete. Updated {len(updates)} entries.")
    except Exception as e:
        print(f"Cleanup error: {e}")
    finally:
        conn.close()

class SchemaMigrationError(Exception):
    pass

def ensure_schema(conn):
    c = conn.cursor()
    cur_ver = c.execute("PRAGMA user_version").fetchone()[0]
    if cur_ver >= SCHEMA_VERSION:
        return
    c.execute('''
        CREATE TABLE IF NOT EXISTS articles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            url TEXT UNIQUE
        )
    ''')
    
    c.execute('''
        CREATE TABLE IF NOT EXISTS model_cache (
            url TEXT,
            task_type TEXT,
            model_hash TEXT,
            outputs TEXT,
            last_accessed TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (url, task_type, model_hash)
        )
    ''')
    c.execute('''
        CREATE TABLE IF NOT EXISTS stanza_cache (
            raw_text TEXT PRIMARY KEY,
            lemma_text TEXT,
            pos_tag TEXT,
            last_accessed DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    c.execute('''
        CREATE TABLE IF NOT EXISTS ner_cleaner_rules (
            main_entity TEXT PRIMARY KEY,
            rules_json TEXT,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    c.execute("SELECT url, outputs FROM model_cache WHERE task_type = 'NER_RULES'")
    legacy_rules = c.fetchall()
    if legacy_rules:
        for lr in legacy_rules:
            c.execute(
                "INSERT OR IGNORE INTO ner_cleaner_rules (main_entity, rules_json) VALUES (?, ?)",
                (lr["url"], lr["outputs"]),
            )
        c.execute("DELETE FROM model_cache WHERE task_type = 'NER_RULES'")
    c.execute("DROP TABLE IF EXISTS entity_sentiment_cache")
    c.execute("DROP INDEX IF EXISTS idx_esc_url_model")
    c.execute("CREATE INDEX IF NOT EXISTS idx_model_cache_lookup ON model_cache(task_type, model_hash, url)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_stanza_cache_last_accessed ON stanza_cache(last_accessed)")
    
    expected_columns = {
        "domain": "TEXT",
        "title": "TEXT",
        "date_published": "TEXT",
        "author": "TEXT",
        "source": "TEXT",
        "full_content": "TEXT",
        "scraped_at": "DATETIME DEFAULT CURRENT_TIMESTAMP",
        "tagged_content": "TEXT",
    }
    
    c.execute("PRAGMA table_info(articles)")
    existing_columns = {row['name'] for row in c.fetchall()}
    
    for col_name, col_type in expected_columns.items():
        if col_name not in existing_columns:
            try:
                c.execute(f"ALTER TABLE articles ADD COLUMN {col_name} {col_type}")
                print(f"Schema migrated: Added column '{col_name}'")
            except Exception as e:
                print(f"Error adding column {col_name}: {e}")
                raise SchemaMigrationError(f"Failed to migrate database schema. Error: {e}")
    c.execute("CREATE INDEX IF NOT EXISTS idx_articles_domain ON articles(domain)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_articles_date_domain ON articles(date_published, domain)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_articles_domain_date ON articles(domain, date_published DESC)")
    c.execute(
        """
        INSERT OR IGNORE INTO model_cache (url, task_type, model_hash, outputs)
        SELECT url, 'STANZA', 'fast', tagged_content
        FROM articles
        WHERE url IS NOT NULL
          AND tagged_content IS NOT NULL
          AND LENGTH(TRIM(tagged_content)) > 10
        """
    )
    c.execute("UPDATE articles SET tagged_content = NULL WHERE tagged_content IS NOT NULL")
    c.execute(
        """
        UPDATE articles
        SET date_published = scraped_at
        WHERE (date_published IS NULL OR TRIM(date_published) = '' OR UPPER(TRIM(date_published)) = 'N/A')
          AND scraped_at IS NOT NULL
          AND TRIM(scraped_at) != ''
        """
    )
    c.execute(
        """
        UPDATE articles
        SET date_published = CURRENT_TIMESTAMP,
            scraped_at = CURRENT_TIMESTAMP
        WHERE (date_published IS NULL OR TRIM(date_published) = '' OR UPPER(TRIM(date_published)) = 'N/A')
          AND (scraped_at IS NULL OR TRIM(scraped_at) = '')
        """
    )
    c.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    conn.commit()

_DB_INITIALIZED = False

def rename_db_to_old(path):
    if not path or not os.path.exists(path):
        return None
    root, ext = os.path.splitext(path)
    candidate = f"{root}_old{ext}"
    counter = 2
    while os.path.exists(candidate):
        candidate = f"{root}_old_{counter}{ext}"
        counter += 1
    os.replace(path, candidate)
    return candidate


def migrate_db_selective(
    src_path,
    dst_path=DB_PATH,
    include_articles=True,
    include_ner_rules=True,
    include_stanza_cache=False,
    include_model_cache=False,
    progress_cb=None,
):
    def _emit(msg):
        if progress_cb is not None:
            progress_cb(msg)

    if not src_path or not os.path.exists(src_path):
        return False, {}, f"Source database not found: {src_path}"
    if os.path.abspath(src_path) == os.path.abspath(dst_path):
        return False, {}, "Source and destination database paths are identical."
    src_conn = None
    dst_conn = None
    try:
        _emit(f"Opening source DB: {os.path.basename(src_path)}")
        src_conn = sqlite3.connect(src_path, timeout=30.0)
        src_conn.row_factory = sqlite3.Row
        _emit("Running integrity check on source DB...")
        check = src_conn.execute("PRAGMA integrity_check").fetchone()
        if not check or check[0] != "ok":
            raise sqlite3.DatabaseError(f"Integrity check failed: {check}")

        _emit(f"Ensuring schema on target DB: {os.path.basename(dst_path)}")
        os.makedirs(os.path.dirname(dst_path), exist_ok=True)
        dst_conn = sqlite3.connect(dst_path, timeout=30.0)
        dst_conn.row_factory = sqlite3.Row
        ensure_schema(dst_conn)

        src_tables = {
            r[0] for r in src_conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }

        def _copy_table(tbl_name, where_sql=""):
            if tbl_name not in src_tables:
                _emit(f"Skipping '{tbl_name}' (not present in source DB).")
                return 0
            src_cols = [r[1] for r in src_conn.execute(f"PRAGMA table_info({tbl_name})").fetchall()]
            dst_cols = {r[1] for r in dst_conn.execute(f"PRAGMA table_info({tbl_name})").fetchall()}
            common_cols = [c for c in src_cols if c in dst_cols]
            if not common_cols:
                _emit(f"Skipping '{tbl_name}' (no matching columns).")
                return 0
            cols_sql = ", ".join(common_cols)
            ph_sql = ", ".join(["?"] * len(common_cols))
            rows = src_conn.execute(f"SELECT {cols_sql} FROM {tbl_name} {where_sql}").fetchall()
            _emit(f"Copying {len(rows)} row(s) from '{tbl_name}'...")
            before = dst_conn.execute(f"SELECT COUNT(*) FROM {tbl_name}").fetchone()[0]
            if rows:
                dst_conn.executemany(
                    f"INSERT OR IGNORE INTO {tbl_name} ({cols_sql}) VALUES ({ph_sql})",
                    [tuple(r[c] for c in common_cols) for r in rows],
                )
            after = dst_conn.execute(f"SELECT COUNT(*) FROM {tbl_name}").fetchone()[0]
            added = max(0, after - before)
            _emit(f"Finished '{tbl_name}': {added} new row(s) inserted.")
            return added

        migrated_articles = _copy_table("articles") if include_articles else 0

        migrated_rules = 0
        if include_ner_rules:
            _emit("Migrating NER cleaner rules...")
            before_rules = dst_conn.execute("SELECT COUNT(*) FROM ner_cleaner_rules").fetchone()[0]
            _copy_table("ner_cleaner_rules")
            if "model_cache" in src_tables:
                legacy_rows = src_conn.execute(
                    "SELECT url, outputs FROM model_cache WHERE task_type = 'NER_RULES'"
                ).fetchall()
                if legacy_rows:
                    _emit(f"Copying {len(legacy_rows)} legacy NER_RULES row(s) from 'model_cache'...")
                    dst_conn.executemany(
                        "INSERT OR IGNORE INTO ner_cleaner_rules (main_entity, rules_json) VALUES (?, ?)",
                        [(r["url"], r["outputs"]) for r in legacy_rows],
                    )
            after_rules = dst_conn.execute("SELECT COUNT(*) FROM ner_cleaner_rules").fetchone()[0]
            migrated_rules = max(0, after_rules - before_rules)
            _emit(f"Finished NER rules: {migrated_rules} new rule(s) inserted.")

        migrated_stanza = _copy_table("stanza_cache") if include_stanza_cache else 0
        migrated_model = _copy_table("model_cache", "WHERE task_type != 'NER_RULES'") if include_model_cache else 0

        _emit("Committing changes to target DB...")
        dst_conn.commit()
        _emit("Migration completed successfully.")
        return True, {
            "articles": migrated_articles,
            "rules": migrated_rules,
            "stanza_cache": migrated_stanza,
            "model_cache": migrated_model,
        }, ""
    except Exception as exc:
        if dst_conn is not None:
            try:
                dst_conn.close()
            except Exception:
                pass
            dst_conn = None
        if src_conn is not None:
            try:
                src_conn.close()
            except Exception:
                pass
            src_conn = None
        renamed_to = None
        try:
            renamed_to = rename_db_to_old(src_path)
        except Exception:
            pass
        return False, {"renamed_to": renamed_to}, str(exc)
    finally:
        if dst_conn is not None:
            dst_conn.close()
        if src_conn is not None:
            src_conn.close()


def _migrate_legacy_package_db():
    if os.path.exists(DB_PATH):
        return
    if not os.path.exists(LEGACY_DB_PATH):
        return
    if os.path.abspath(LEGACY_DB_PATH) == os.path.abspath(DB_PATH):
        return
    tmp_path = f"{DB_PATH}.migrating.tmp"
    if os.path.exists(tmp_path):
        try:
            os.remove(tmp_path)
        except Exception:
            pass
    src_conn = None
    dst_conn = None
    try:
        src_conn = sqlite3.connect(LEGACY_DB_PATH, timeout=30.0)
        dst_conn = sqlite3.connect(tmp_path, timeout=30.0)
        src_conn.backup(dst_conn)
        check = dst_conn.execute("PRAGMA integrity_check").fetchone()
        if not check or check[0] != "ok":
            raise sqlite3.DatabaseError(f"Integrity check failed: {check}")
        has_articles = dst_conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='articles'"
        ).fetchone()
        if has_articles:
            dst_conn.execute("SELECT COUNT(*) FROM articles").fetchone()
        dst_conn.close()
        dst_conn = None
        src_conn.close()
        src_conn = None
        os.replace(tmp_path, DB_PATH)
    except Exception as e:
        print(f"Legacy DB migration warning: {e}")
        if dst_conn is not None:
            try:
                dst_conn.close()
            except Exception:
                pass
            dst_conn = None
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except Exception:
                pass
    finally:
        if dst_conn is not None:
            dst_conn.close()
        if src_conn is not None:
            src_conn.close()


import threading
_INIT_LOCK = threading.RLock()


def init_db():
    global _DB_INITIALIZED
    if _DB_INITIALIZED:
        return
    with _INIT_LOCK:
        if _DB_INITIALIZED:
            return
        _migrate_legacy_package_db()
        conn = get_connection()
        try:
            conn.execute("PRAGMA journal_mode = WAL")
            ensure_schema(conn)
            check = conn.execute("SELECT 1 FROM articles WHERE domain IS NULL OR TRIM(domain) = '' OR domain = 'unknown' LIMIT 1").fetchone()
        finally:
            conn.close()

        if check:
            try:
                fix_unknown_entries()
            except Exception as e:
                print(f"DB startup unknown-domain cleanup warning: {e}")
        _DB_INITIALIZED = True

def get_database_file_size(path=DB_PATH):
    if os.path.exists(path):
        return os.path.getsize(path)
    return 0

def vacuum_database(path=DB_PATH):
    conn = get_connection(path)
    try:
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("VACUUM")
        conn.execute("PRAGMA optimize")
    finally:
        conn.close()

def clear_stanza_cache():
    init_db()
    conn = get_connection()
    try:
        conn.execute("DELETE FROM stanza_cache")
        conn.commit()
    finally:
        conn.close()

def clear_lemmatized_articles():
    init_db()
    conn = get_connection()
    try:
        conn.execute("DELETE FROM model_cache WHERE task_type = 'STANZA'")
        conn.execute("UPDATE articles SET tagged_content = NULL WHERE tagged_content IS NOT NULL")
        conn.commit()
    finally:
        conn.close()

def clear_model_cache_task(task_type=None):
    init_db()
    conn = get_connection()
    try:
        if isinstance(task_type, (list, tuple, set)):
            items = list(task_type)
            if items:
                ph = ",".join("?" for _ in items)
                conn.execute(f"DELETE FROM model_cache WHERE task_type IN ({ph})", items)
        elif task_type:
            conn.execute("DELETE FROM model_cache WHERE task_type = ?", (task_type,))
        else:
            conn.execute("DELETE FROM model_cache")
        conn.commit()
    finally:
        conn.close()


def _is_db_corrupt(path: str) -> bool:
    conn = None
    try:
        conn = sqlite3.connect(path, timeout=5.0)
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        res = conn.execute("PRAGMA quick_check(1)").fetchone()
        return not res or res[0] != "ok"
    except sqlite3.DatabaseError:
        return True
    except Exception:
        return False
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def reset_db():
    global _DB_INITIALIZED, _DB_INIT_ERROR
    import time
    if os.path.exists(DB_PATH):
        corrupt = _is_db_corrupt(DB_PATH)
        if corrupt:
            ts = time.strftime("%Y%m%d-%H%M%S")
            os.replace(DB_PATH, f"{DB_PATH}.corrupt-{ts}")
        else:
            os.remove(DB_PATH)
    for suffix in ("-wal", "-shm"):
        sidecar = f"{DB_PATH}{suffix}"
        if os.path.exists(sidecar):
            os.remove(sidecar)
    _DB_INITIALIZED = False
    _DB_INIT_ERROR = None
    init_db()

def count_stanza_cache_older_than(days):
    init_db()
    conn = get_connection()
    try:
        cutoff = f"-{days} days"
        return conn.execute(
            "SELECT COUNT(*) FROM stanza_cache WHERE last_accessed < datetime('now', ?)",
            (cutoff,)
        ).fetchone()[0]
    finally:
        conn.close()

def clear_stanza_cache_older_than(days):
    init_db()
    conn = get_connection()
    try:
        cutoff = f"-{days} days"
        conn.execute(
            "DELETE FROM stanza_cache WHERE last_accessed < datetime('now', ?)",
            (cutoff,)
        )
        deleted = conn.execute("SELECT changes()").fetchone()[0]
        conn.commit()
        return deleted
    finally:
        conn.close()

def count_model_cache_only_older_than(days):
    init_db()
    conn = get_connection()
    try:
        cutoff = f"-{days} days"
        return conn.execute(
            "SELECT COUNT(*) FROM model_cache WHERE last_accessed < datetime('now', ?)",
            (cutoff,)
        ).fetchone()[0]
    finally:
        conn.close()

def clear_model_cache_only_older_than(days):
    init_db()
    conn = get_connection()
    try:
        cutoff = f"-{days} days"
        conn.execute(
            "DELETE FROM model_cache WHERE last_accessed < datetime('now', ?)",
            (cutoff,)
        )
        deleted = conn.execute("SELECT changes()").fetchone()[0]
        conn.commit()
        return deleted
    finally:
        conn.close()

def count_cache_older_than(days):
    init_db()
    conn = get_connection()
    try:
        cutoff = f"-{days} days"
        model_count = conn.execute(
            "SELECT COUNT(*) FROM model_cache WHERE last_accessed < datetime('now', ?)",
            (cutoff,)
        ).fetchone()[0]
        stanza_count = conn.execute(
            "SELECT COUNT(*) FROM stanza_cache WHERE last_accessed < datetime('now', ?)",
            (cutoff,)
        ).fetchone()[0]
        return model_count, stanza_count
    finally:
        conn.close()

def clear_model_cache_older_than(days):
    init_db()
    conn = get_connection()
    try:
        cutoff = f"-{days} days"
        conn.execute(
            "DELETE FROM model_cache WHERE last_accessed < datetime('now', ?)",
            (cutoff,)
        )
        model_deleted = conn.execute("SELECT changes()").fetchone()[0]
        conn.execute(
            "DELETE FROM stanza_cache WHERE last_accessed < datetime('now', ?)",
            (cutoff,)
        )
        stanza_deleted = conn.execute("SELECT changes()").fetchone()[0]
        conn.commit()
        return model_deleted, stanza_deleted
    finally:
        conn.close()

def clear_entity_sentiment_cache():
    clear_model_cache_task("ENTITY_SENTIMENT")

def export_table_rows(table_name, columns_sql, where_sql, params, order_sql, limit, partition_col=None):
    allowed_tables = {"articles", "stanza_cache", "model_cache"}
    if table_name not in allowed_tables:
        raise ValueError(f"Unsupported export table: {table_name}")
    init_db()
    conn = get_connection()
    try:
        c = conn.cursor()
        if partition_col:
            query = f"""
                WITH ranked AS (
                    SELECT {columns_sql},
                           ROW_NUMBER() OVER (PARTITION BY {partition_col} {order_sql}) AS rn
                    FROM {table_name}
                    {where_sql}
                )
                SELECT {columns_sql}
                FROM ranked
                WHERE rn <= ?
                {order_sql}
            """
        else:
            query = f"""
                SELECT {columns_sql}
                FROM {table_name}
                {where_sql}
                {order_sql}
                LIMIT ?
            """
        c.execute(query, list(params) + [limit])
        rows = [dict(r) for r in c.fetchall()]
        for d in rows:
            for k, v in d.items():
                if v is None and k in ("title", "author", "source", "url", "domain", "full_content", "tagged_content", "raw_text", "lemma_text", "pos_tag"):
                    d[k] = ""
        return rows
    finally:
        conn.close()

def clear_all_caches():
    clear_stanza_cache()
    clear_lemmatized_articles()
    clear_model_cache_task()


_DEFAULT_CACHE_LIMITS = {
    "stanza_enabled": True,
    "stanza_limit": 500000,
    "model_enabled": False,
    "model_limit": 100000,
}


def get_cache_limits():
    path = os.path.join(DB_DIR, "cache_limits.json")
    result = dict(_DEFAULT_CACHE_LIMITS)
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                result["stanza_enabled"] = bool(data.get("stanza_enabled", True))
                result["stanza_limit"] = max(1000, int(data.get("stanza_limit", 500000)))
                result["model_enabled"] = bool(data.get("model_enabled", False))
                result["model_limit"] = max(1000, int(data.get("model_limit", 100000)))
        except Exception as e:
            print(f"Warning: corrupt cache_limits.json ({e}), falling back to defaults.")
    return result


def save_cache_limits(cfg):
    import tempfile
    os.makedirs(DB_DIR, exist_ok=True)
    path = os.path.join(DB_DIR, "cache_limits.json")
    payload = {
        "stanza_enabled": bool(cfg.get("stanza_enabled", True)),
        "stanza_limit": max(1000, int(cfg.get("stanza_limit", 500000))),
        "model_enabled": bool(cfg.get("model_enabled", False)),
        "model_limit": max(1000, int(cfg.get("model_limit", 100000))),
    }
    tmp_path = ""
    try:
        fd, tmp_path = tempfile.mkstemp(prefix=".cache_limits_", suffix=".tmp", dir=DB_DIR)
        os.close(fd)
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
        os.replace(tmp_path, path)
    except Exception:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except Exception:
                pass
        raise
    return payload


def get_cache_table_counts():
    init_db()
    conn = get_connection()
    try:
        model_cnt = conn.execute("SELECT COUNT(*) FROM model_cache").fetchone()[0]
        stanza_cnt = conn.execute("SELECT COUNT(*) FROM stanza_cache").fetchone()[0]
        return model_cnt, stanza_cnt
    finally:
        conn.close()


def prune_model_cache(limit=None):
    if limit is None:
        cfg = get_cache_limits()
        if not cfg.get("model_enabled", False):
            return 0
        limit = cfg.get("model_limit", 100000)
    limit = max(1, int(limit))
    init_db()
    conn = get_connection()
    try:
        count = conn.execute("SELECT COUNT(*) FROM model_cache").fetchone()[0]
        if count <= limit:
            return 0
        conn.execute(
            "DELETE FROM model_cache WHERE rowid NOT IN ("
            "SELECT rowid FROM model_cache ORDER BY last_accessed DESC LIMIT ?"
            ")",
            (limit,),
        )
        deleted = conn.execute("SELECT changes()").fetchone()[0]
        conn.commit()
        return deleted
    except Exception:
        return 0
    finally:
        conn.close()

