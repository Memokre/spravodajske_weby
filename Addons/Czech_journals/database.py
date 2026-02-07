import sqlite3
import os
from datetime import datetime
import calendar
from typing import Dict, Any, List, Tuple

# --- CONFIGURATION & PATH RESOLUTION ---
# Resolves to project root (same level as setup.py)
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(CURRENT_DIR, "..", ".."))

# Incremented to db1.1 to reflect the removal of content_snippet
DB_NAME = "db1.1.sqlite"
DB_PATH = os.path.join(PROJECT_ROOT, DB_NAME)
OLD_DB_PATH = os.path.join(PROJECT_ROOT, "db1.0.sqlite")

def get_connection(path=DB_PATH):
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Initializes the new schema and runs migration if an old DB is found."""
    conn = get_connection()
    c = conn.cursor()
    # Removed content_snippet from the table definition
    c.execute('''
        CREATE TABLE IF NOT EXISTS articles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            url TEXT UNIQUE,
            title TEXT,
            date_published TEXT,
            author TEXT,
            source TEXT,
            full_content TEXT,
            scraped_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    conn.close()
    
    # Run the transition if the old database exists
    if os.path.exists(OLD_DB_PATH):
        migrate_from_old_db()

def migrate_from_old_db():
    """Transitions data from db1.0 to db1.1 while dropping the snippet column."""
    if not os.path.exists(OLD_DB_PATH):
        return

    print(f"Migrating articles from {OLD_DB_PATH} to {DB_PATH}...")
    
    old_conn = get_connection(OLD_DB_PATH)
    new_conn = get_connection(DB_PATH)
    
    old_c = old_conn.cursor()
    new_c = new_conn.cursor()
    
    try:
        # Select existing data (skipping content_snippet)
        old_c.execute("SELECT url, title, date_published, author, source, full_content, scraped_at FROM articles")
        rows = old_c.fetchall()
        
        # Batch insert into the new database
        new_c.executemany('''
            INSERT OR IGNORE INTO articles (url, title, date_published, author, source, full_content, scraped_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', rows)
        
        new_conn.commit()
        print(f"Successfully migrated {len(rows)} articles.")
        
        # Optional: Rename old DB so this doesn't run every time
        old_conn.close()
        os.rename(OLD_DB_PATH, OLD_DB_PATH + ".migrated")
        
    except Exception as e:
        print(f"Migration error: {e}")
    finally:
        old_conn.close()
        new_conn.close()

# --- SCRAPER & ORCHESTRATOR SUPPORT FUNCTIONS ---

def save_article(article_data: Dict[str, Any]) -> bool:
    init_db()
    conn = get_connection()
    c = conn.cursor()
    try:
        # Removed content_snippet from the INSERT statement
        c.execute('''
            INSERT OR REPLACE INTO articles (url, title, date_published, author, source, full_content)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (
            article_data['url'],
            article_data.get('title'),
            article_data.get('date'),
            article_data.get('author'),
            article_data.get('source'),
            article_data.get('full_content')
        ))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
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

def get_source_counts_filtered(start_date: datetime = None, end_date: datetime = None) -> Dict[str, int]:
    init_db()
    conn = get_connection()
    c = conn.cursor()
    where_sql, params = _build_query_parts(start_date, end_date)
    try:
        c.execute(f"SELECT source, COUNT(*) FROM articles {where_sql} GROUP BY source", params)
        return {row[0]: row[1] for row in c.fetchall() if row[0]}
    except: return {}
    finally: conn.close()

def _build_query_parts(start_date=None, end_date=None, sources=None):
    where_clauses = []
    params = []
    if start_date:
        where_clauses.append("date_published >= ?")
        params.append(start_date.strftime("%Y-%m-%d"))
    if end_date:
        where_clauses.append("date_published <= ?")
        params.append(end_date.strftime("%Y-%m-%d") + "T23:59:59")
    if sources:
        placeholders = ','.join(['?'] * len(sources))
        where_clauses.append(f"source IN ({placeholders})")
        params.extend(sources)
    where_sql = "WHERE " + " AND ".join(where_clauses) if where_clauses else ""
    return where_sql, params

def fetch_articles_filtered(start_date=None, end_date=None, sources=None, limit=None, sort_newest=True):
    init_db()
    conn = get_connection()
    c = conn.cursor()
    where_sql, params = _build_query_parts(start_date, end_date, sources)
    order = "DESC" if sort_newest else "ASC"
    if limit:
        query = f"SELECT * FROM (SELECT *, ROW_NUMBER() OVER (PARTITION BY source ORDER BY date_published {order}) as rn FROM articles {where_sql}) WHERE rn <= ?"
        params.append(limit)
    else:
        query = f"SELECT * FROM articles {where_sql} ORDER BY date_published {order}"
    try:
        c.execute(query, params)
        return [dict(row) for row in c.fetchall()]
    except: return []
    finally: conn.close()