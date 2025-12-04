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
        # INSERT OR REPLACE keeps your DB clean and updates dates if you re-scrape
        c.execute('''
            INSERT OR REPLACE INTO articles (url, title, date_published, author, source, content_snippet, full_content)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (
            article_data['url'],
            article_data.get('title'),
            article_data.get('date'),
            article_data.get('author'),
            article_data.get('source'),
            article_data.get('content_snippet'),
            article_data.get('full_content')
        ))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False
    finally:
        conn.close()

# --- BATCH FUNCTIONS ---

def classify_urls(urls: List[str]) -> Tuple[List[Dict[str, Any]], List[str]]:
    """
    Takes a list of URLs.
    Returns:
        1. found_articles: List of full article dictionaries found in DB.
        2. missing_urls: List of URL strings NOT found (need scraping).
    """
    if not urls: 
        return [], []
    
    unique_candidates = list(set(urls))
    
    init_db()
    conn = get_connection()
    c = conn.cursor()
    
    found_articles = []
    missing_urls = []
    
    try:
        placeholders = ','.join(['?'] * len(unique_candidates))
        # Get everything we have for these URLs
        query = f"SELECT * FROM articles WHERE url IN ({placeholders})"
        c.execute(query, unique_candidates)
        rows = c.fetchall()
        
        # Convert to dicts
        found_articles = [dict(row) for row in rows]
        
        # Determine what is missing
        found_urls = {a['url'] for a in found_articles}
        missing_urls = [u for u in unique_candidates if u not in found_urls]
        
    except Exception as e:
        # print(f"DB Classify Error: {e}")
        # Fail safe: assume everything is missing
        missing_urls = unique_candidates
    finally:
        conn.close()
        
    return found_articles, missing_urls

def fetch_articles_by_urls(urls: List[str]) -> List[Dict[str, Any]]:
    if not urls: return []
    unique_urls = list(set(urls))
    init_db()
    conn = get_connection()
    c = conn.cursor()
    try:
        placeholders = ','.join(['?'] * len(unique_urls))
        query = f"SELECT * FROM articles WHERE url IN ({placeholders})"
        c.execute(query, unique_urls)
        rows = c.fetchall()
        return [dict(row) for row in rows]
    except Exception as e:
        # print(f"Batch DB Error: {e}")
        return []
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

def get_data_range() -> Tuple[Any, Any]:
    init_db()
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute("SELECT MIN(date_published), MAX(date_published) FROM articles")
        return c.fetchone() 
    except Exception:
        return (None, None)
    finally:
        conn.close()

def _build_query_parts(start_date: datetime, end_date: datetime, sources: List[str] = None):
    start_str = start_date.strftime("%Y-%m-%d")
    end_str = end_date.strftime("%Y-%m-%d")
    
    # Use 'T' for strict ISO comparison
    params = [start_str, end_str + "T23:59:59"]
    where_sql = "WHERE date_published >= ? AND date_published <= ?"
    
    if sources:
        placeholders = ','.join(['?'] * len(sources))
        where_sql += f" AND source IN ({placeholders})"
        params.extend(sources)
        
    return where_sql, params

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

def fetch_articles_filtered(start_date: datetime, end_date: datetime, sources: List[str] = None, limit: int = None) -> List[Dict[str, Any]]:
    init_db()
    conn = get_connection()
    c = conn.cursor()
    where_sql, params = _build_query_parts(start_date, end_date, sources)
    
    if limit is not None and limit > 0:
        # Use Window Function to limit per source (Requires SQLite 3.25+)
        # This partitions data by 'source', numbers rows by date, and then filters by that number.
        query = f"""
            SELECT * FROM (
                SELECT *, ROW_NUMBER() OVER (PARTITION BY source ORDER BY date_published DESC) as rn
                FROM articles
                {where_sql}
            ) 
            WHERE rn <= ?
        """
        params.append(limit)
    else:
        # Standard fetch without limit (or if limit is invalid)
        query = f"SELECT * FROM articles {where_sql} ORDER BY date_published DESC"
    
    try:
        c.execute(query, params)
        rows = c.fetchall()
        return [dict(row) for row in rows]
    except Exception as e:
        # print(f"SQL Error: {e}")
        return []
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
        existing_rows = c.fetchall()
        existing_urls = {row[0] for row in existing_rows}
        return [u for u in unique_candidates if u not in existing_urls]
    except Exception as e:
        # print(f"DB Filter Error: {e}")
        return unique_candidates
    finally:
        conn.close()

def fetch_stored_data(start_date: datetime, end_date: datetime) -> List[Dict[str, Any]]:
    return fetch_articles_filtered(start_date, end_date, sources=None)