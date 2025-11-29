import sqlite3
import os
from datetime import datetime
from typing import Dict, Any, List, Tuple

# --- CONFIGURATION ---
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(CURRENT_DIR, "..", ".."))
DB_PATH = os.path.join(PROJECT_ROOT, "czech_journals.sqlite")

def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_connection()
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS articles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            url TEXT UNIQUE,
            title TEXT,
            date_published TEXT,
            author TEXT,
            source TEXT,
            content_snippet TEXT,
            full_content TEXT,
            tags TEXT, 
            scraped_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    conn.close()

def save_article(article_data: Dict[str, Any]) -> bool:
    init_db()
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute('''
            INSERT INTO articles (url, title, date_published, author, source, content_snippet, full_content, tags)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            article_data['url'],
            article_data.get('title'),
            article_data.get('date'),
            article_data.get('author'),
            article_data.get('source'),
            article_data.get('content_snippet'),
            article_data.get('full_content'),
            article_data.get('tags')
        ))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()

def get_unique_sources() -> List[str]:
    init_db()
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute("SELECT DISTINCT source FROM articles ORDER BY source ASC")
        rows = c.fetchall()
        return [row[0] for row in rows if row[0]]
    except Exception:
        return []
    finally:
        conn.close()

# [NEW] Get Min/Max dates for the UI label
def get_data_range() -> Tuple[Any, Any]:
    init_db()
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute("SELECT MIN(date_published), MAX(date_published) FROM articles")
        return c.fetchone() # Returns tuple (min_date, max_date)
    except Exception:
        return (None, None)
    finally:
        conn.close()

# [NEW] Helper to build query parts (avoids code duplication)
def _build_query_parts(start_date: datetime, end_date: datetime, sources: List[str] = None):
    start_str = start_date.strftime("%Y-%m-%d")
    end_str = end_date.strftime("%Y-%m-%d")
    
    # Range includes the full end day
    params = [start_str, end_str + "T23:59:59"]
    where_sql = "WHERE date_published >= ? AND date_published <= ?"
    
    if sources:
        placeholders = ','.join(['?'] * len(sources))
        where_sql += f" AND source IN ({placeholders})"
        params.extend(sources)
        
    return where_sql, params

# [NEW] Fast count for the button label
def count_articles_filtered(start_date: datetime, end_date: datetime, sources: List[str] = None) -> int:
    init_db()
    conn = get_connection()
    c = conn.cursor()
    where_sql, params = _build_query_parts(start_date, end_date, sources)
    
    try:
        c.execute(f"SELECT COUNT(*) FROM articles {where_sql}", params)
        return c.fetchone()[0]
    except Exception:
        return 0
    finally:
        conn.close()

def fetch_articles_filtered(start_date: datetime, end_date: datetime, sources: List[str] = None) -> List[Dict[str, Any]]:
    init_db()
    conn = get_connection()
    c = conn.cursor()
    where_sql, params = _build_query_parts(start_date, end_date, sources)
    
    try:
        c.execute(f"SELECT * FROM articles {where_sql} ORDER BY date_published DESC", params)
        rows = c.fetchall()
        return [dict(row) for row in rows]
    except Exception as e:
        print(f"SQL Error: {e}")
        return []
    finally:
        conn.close()

def fetch_stored_data(start_date: datetime, end_date: datetime) -> List[Dict[str, Any]]:
    return fetch_articles_filtered(start_date, end_date, sources=None)