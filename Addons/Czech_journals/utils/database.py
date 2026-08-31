import sqlite3
import os
from datetime import datetime
import calendar
from typing import Dict, Any, List, Tuple
from urllib.parse import urlparse

# --- CONFIGURATION & PATH RESOLUTION ---
# Resolves to project root (Orange_datamining)
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(CURRENT_DIR, "..", "..", ".."))

# Incremented to db1.2 to include 'domain' column for easier filtering
DB_NAME = "db1.2.sqlite"
DB_PATH = os.path.join(PROJECT_ROOT, DB_NAME)
PREV_DB_PATH = os.path.join(PROJECT_ROOT, "db1.1.sqlite")
OLD_DB_PATH = os.path.join(PROJECT_ROOT, "db1.0.sqlite")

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

def get_connection(path=DB_PATH):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn

def fix_unknown_entries():
    """One-time fix to re-parse domain/source from URL for all entries."""
    print("Running database cleanup: Fixing unknown domains/sources...")
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute("SELECT id, url FROM articles")
        rows = c.fetchall()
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
    """Ensures the articles table exists and has all required columns dynamically."""
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS articles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            url TEXT UNIQUE
        )
    ''')
    
    expected_columns = {
        "domain": "TEXT",
        "title": "TEXT",
        "date_published": "TEXT",
        "author": "TEXT",
        "source": "TEXT",
        "full_content": "TEXT",
        "scraped_at": "DATETIME DEFAULT CURRENT_TIMESTAMP",
        "tagged_content": "TEXT",
        "ner_per": "TEXT",
        "ner_org": "TEXT",
        "ner_loc": "TEXT",
        "ner_misc": "TEXT",
        "ner_config": "TEXT"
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
    conn.commit()

def init_db():
    """Initializes the new schema and runs migration if previous DBs are found."""
    conn = get_connection()
    ensure_schema(conn)
    conn.close()
    
    # Run migrations
    if os.path.exists(PREV_DB_PATH):
        migrate_to_1_2()
    elif os.path.exists(OLD_DB_PATH):
        migrate_from_old_db()
        
    # Check for 'unknown' entries
    conn = get_connection()
    try:
        check = conn.execute("SELECT COUNT(*) FROM articles WHERE domain IS NULL OR domain = 'unknown'").fetchone()[0]
        if check > 0:
            fix_unknown_entries()
    except: pass
    finally: conn.close()

def migrate_to_1_2():
    """Migrates from 1.1 to 1.2 adding the domain column."""
    print(f"Migrating articles from {PREV_DB_PATH} to {DB_PATH} (Adding domain column)...")
    old_conn = get_connection(PREV_DB_PATH)
    new_conn = get_connection(DB_PATH)
    old_c = old_conn.cursor()
    new_c = new_conn.cursor()
    
    try:
        old_c.execute("SELECT url, title, date_published, author, source, full_content, scraped_at FROM articles")
        rows = old_c.fetchall()
        
        to_insert = []
        for r in rows:
            data = dict(r)
            root = get_root_domain(data['url'])
            to_insert.append((
                data['url'], root, data['title'], 
                data['date_published'], data['author'], root, 
                data['full_content'], data['scraped_at']
            ))
            
        new_c.executemany('''
            INSERT OR IGNORE INTO articles (url, domain, title, date_published, author, source, full_content, scraped_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', to_insert)
        
        new_conn.commit()
        old_conn.close()
        os.rename(PREV_DB_PATH, PREV_DB_PATH + ".migrated")
        print(f"Successfully migrated {len(to_insert)} articles to v1.2.")
    except Exception as e:
        print(f"Migration error (1.1->1.2): {e}")
    finally:
        old_conn.close()
        new_conn.close()

def migrate_from_old_db():
    """Transitions data from db1.0 to db1.2 (skipping 1.1)."""
    if not os.path.exists(OLD_DB_PATH):
        return

    print(f"Migrating articles from {OLD_DB_PATH} to {DB_PATH}...")
    old_conn = get_connection(OLD_DB_PATH)
    new_conn = get_connection(DB_PATH)
    old_c = old_conn.cursor()
    new_c = new_conn.cursor()
    
    try:
        old_c.execute("SELECT url, title, date_published, author, source, full_content, scraped_at FROM articles")
        rows = old_c.fetchall()
        
        to_insert = []
        for r in rows:
            data = dict(r)
            root = get_root_domain(data['url'])
            to_insert.append((
                data['url'], root, data['title'], 
                data['date_published'], data['author'], root, 
                data['full_content'], data['scraped_at']
            ))
            
        new_c.executemany('''
            INSERT OR IGNORE INTO articles (url, domain, title, date_published, author, source, full_content, scraped_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', to_insert)
        
        new_conn.commit()
        old_conn.close()
        os.rename(OLD_DB_PATH, OLD_DB_PATH + ".migrated")
        print(f"Successfully migrated {len(to_insert)} articles from v1.0.")
    except Exception as e:
        print(f"Migration error (1.0->1.2): {e}")
    finally:
        old_conn.close()
        new_conn.close()

# --- SCRAPER & ORCHESTRATOR SUPPORT FUNCTIONS ---

def save_article(article_data: Dict[str, Any]) -> bool:
    init_db()
    
    title = (article_data.get('title') or "").strip()
    body = (article_data.get('full_content') or article_data.get('body') or "").strip()
    
    # VALIDATION: Reject incomplete or junk data
    if len(title) <= 20 or title.upper() == "N/A":
        return False
    if len(body) < 200:
        return False
        
    conn = get_connection()
    c = conn.cursor()
    try:
        domain = get_root_domain(article_data['url'])
        # If tagged_content is passed in during save_article, we can save it, else ignore
        has_tags = 'tagged_content' in article_data
        
        if has_tags:
            c.execute('''
                INSERT OR REPLACE INTO articles (url, domain, title, date_published, author, source, full_content, tagged_content)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                article_data['url'], domain, title,
                article_data.get('date') or article_data.get('date_published'),
                article_data.get('author'), domain, body,
                article_data['tagged_content']
            ))
        else:
            c.execute('''
                INSERT OR REPLACE INTO articles (url, domain, title, date_published, author, source, full_content)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (
                article_data['url'], domain, title,
                article_data.get('date') or article_data.get('date_published'),
                article_data.get('author'), domain, body
            ))
        conn.commit()
        return True
    except Exception:
        return False
    finally:
        conn.close()

def update_article_tags(url: str, tagged_content: str) -> bool:
    init_db()
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute('''
            UPDATE articles 
            SET tagged_content = ? 
            WHERE url = ?
        ''', (tagged_content, url))
        conn.commit()
        return c.rowcount > 0
    except Exception:
        return False
    finally:
        conn.close()

def update_article_ner(url: str, ner_per: str, ner_org: str, ner_loc: str, ner_misc: str, ner_config: str) -> bool:
    init_db()
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute('''
            UPDATE articles 
            SET ner_per = ?, ner_org = ?, ner_loc = ?, ner_misc = ?, ner_config = ?
            WHERE url = ?
        ''', (ner_per, ner_org, ner_loc, ner_misc, ner_config, url))
        conn.commit()
        return c.rowcount > 0
    except Exception:
        return False
    finally:
        conn.close()

def update_articles_ner_batch(records: list) -> bool:
    if not records:
        return True
    init_db()
    conn = get_connection()
    c = conn.cursor()
    try:
        c.executemany('''
            UPDATE articles 
            SET ner_per = ?, ner_org = ?, ner_loc = ?, ner_misc = ?, ner_config = ?
            WHERE url = ?
        ''', [(r.get("ner_per", ""), r.get("ner_org", ""), r.get("ner_loc", ""), r.get("ner_misc", ""), r.get("ner_config", ""), r.get("url", "")) for r in records])
        conn.commit()
        return True
    except Exception:
        return False
    finally:
        conn.close()



def filter_new_urls(urls: List[str]) -> List[str]:
    if not urls: return []
    unique_candidates = list(set(urls))
    init_db()
    conn = get_connection()
    c = conn.cursor()
    try:
        placeholders = ','.join(['?'] * len(unique_candidates))
        query = f"SELECT url FROM articles WHERE url IN ({placeholders})"
        c.execute(query, unique_candidates)
        existing_urls = {row[0] for row in c.fetchall()}
        return [u for u in unique_candidates if u not in existing_urls]
    except Exception:
        return unique_candidates
    finally:
        conn.close()

def classify_urls(urls: List[str]) -> Tuple[List[Dict[str, Any]], List[str]]:
    if not urls: return [], []
    unique_candidates = list(set(urls))
    init_db()
    conn = get_connection()
    c = conn.cursor()
    try:
        placeholders = ','.join(['?'] * len(unique_candidates))
        query = f"SELECT * FROM articles WHERE url IN ({placeholders})"
        c.execute(query, unique_candidates)
        found_articles = [dict(row) for row in c.fetchall()]
        found_urls = {a['url'] for a in found_articles}
        missing_urls = [u for u in unique_candidates if u not in found_urls]
        return found_articles, missing_urls
    except Exception:
        return [], unique_candidates
    finally:
        conn.close()

# --- DB TAB & UI SUPPORT FUNCTIONS ---

def get_unique_domains() -> List[str]:
    init_db()
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute("SELECT DISTINCT domain FROM articles WHERE domain IS NOT NULL")
        return [row[0] for row in c.fetchall()]
    except: return []
    finally: conn.close()

def get_domain_counts_filtered(start_date: datetime = None, end_date: datetime = None) -> Dict[str, int]:
    init_db()
    conn = get_connection()
    c = conn.cursor()
    where_sql, params = _build_query_parts(start_date, end_date)
    try:
        c.execute(f"SELECT domain, COUNT(*) FROM articles {where_sql} GROUP BY domain", params)
        return {row[0]: row[1] for row in c.fetchall() if row[0]}
    except: return {}
    finally: conn.close()

def get_source_counts_filtered(start_date: datetime = None, end_date: datetime = None) -> Dict[str, int]:
    """Compatibility function for news_scraper. Returns counts by source (now domain)."""
    return get_domain_counts_filtered(start_date, end_date)

def _build_query_parts(start_date=None, end_date=None, sources=None, domain=None, domains=None):
    where_clauses = []
    params = []
    if start_date:
        where_clauses.append("date_published >= ?")
        params.append(start_date.strftime("%Y-%m-%d"))
    if end_date:
        where_clauses.append("date_published <= ?")
        params.append(end_date.strftime("%Y-%m-%d") + "T23:59:59")
    if sources:
        # Compatibility: treat sources as domains
        placeholders = ','.join(['?'] * len(sources))
        where_clauses.append(f"domain IN ({placeholders})")
        params.extend(sources)
    if domain:
        where_clauses.append("domain = ?")
        params.append(domain)
    if domains:
        placeholders = ','.join(['?'] * len(domains))
        where_clauses.append(f"domain IN ({placeholders})")
        params.extend(domains)
    where_sql = "WHERE " + " AND ".join(where_clauses) if where_clauses else ""
    return where_sql, params

def fetch_articles_filtered(start_date=None, end_date=None, sources=None, limit=None, sort_newest=True, domain=None, domains=None):
    init_db()
    conn = get_connection()
    c = conn.cursor()
    where_sql, params = _build_query_parts(start_date, end_date, sources, domain=domain, domains=domains)
    order = "DESC" if sort_newest else "ASC"
    
    if limit:
        query = f"SELECT * FROM (SELECT *, ROW_NUMBER() OVER (PARTITION BY domain ORDER BY date_published {order}) as rn FROM articles {where_sql}) WHERE rn <= ?"
        params.append(limit)
    else:
        query = f"SELECT * FROM articles {where_sql} ORDER BY date_published {order}"
    try:
        c.execute(query, params)
        return [dict(row) for row in c.fetchall()]
    except: return []
    finally: conn.close()

def delete_articles_by_domain(domains: List[str], start_date: datetime = None, end_date: datetime = None):
    """Deletes articles belonging to the specified domains (optionally within a timeframe)."""
    if not domains: return
    init_db()
    conn = get_connection()
    c = conn.cursor()
    where_sql, params = _build_query_parts(start_date, end_date, domains=domains)
    try:
        c.execute(f"DELETE FROM articles {where_sql}", params)
        conn.commit()
    except Exception as e:
        print(f"Delete error: {e}")
    finally:
        conn.close()
