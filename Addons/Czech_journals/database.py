import sqlite3
import os
import json
from datetime import datetime
from typing import Dict, Any, List, Optional

# --- CONFIGURATION ---
# 1. Get the directory where this file (database.py) is located: .../Addons/Czech_journals
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))

# 2. Go up two levels to reach the Project Root (where setup.py is)
# .../Addons/Czech_journals -> .../Addons -> .../ProjectRoot
PROJECT_ROOT = os.path.abspath(os.path.join(CURRENT_DIR, "..", ".."))

# 3. Define DB Path
DB_PATH = os.path.join(PROJECT_ROOT, "czech_journals.sqlite")

def get_connection():
    """Establishes a connection to the SQLite database."""
    # We don't need to create directories anymore since we are in the project root
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row # Allows accessing columns by name
    return conn

def init_db():
    """Creates the necessary tables if they don't exist."""
    conn = get_connection()
    c = conn.cursor()
    
    # Create table for articles
    # We use URL as a UNIQUE constraint to prevent duplicates automatically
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
    """
    Saves an article to the DB. 
    Returns True if saved, False if it was a duplicate.
    """
    init_db() # Ensure table exists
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
            article_data.get('tags') # This is already a string representation of list
        ))
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        # This error is thrown if the URL already exists (UNIQUE constraint)
        return False
    finally:
        conn.close()

def fetch_articles_by_date(start_date: datetime, end_date: datetime) -> List[Dict[str, Any]]:
    """
    Fetches articles published between start_date and end_date.
    Input dates should be datetime objects.
    """
    init_db()
    conn = get_connection()
    c = conn.cursor()
    
    # SQLite string comparison works for ISO dates (YYYY-MM-DD)
    start_str = start_date.strftime("%Y-%m-%d")
    end_str = end_date.strftime("%Y-%m-%d")
    
    query = '''
        SELECT * FROM articles 
        WHERE date_published >= ? AND date_published <= ?
        ORDER BY date_published DESC
    '''
    
    c.execute(query, (start_str, end_str + "T23:59:59"))
    rows = c.fetchall()
    
    results = []
    for row in rows:
        results.append(dict(row))
    
    conn.close()
    return results

def get_all_articles() -> List[Dict[str, Any]]:
    """Debug function to get everything."""
    init_db()
    conn = get_connection()
    c = conn.cursor()
    c.execute('SELECT * FROM articles ORDER BY date_published DESC')
    rows = c.fetchall()
    conn.close()
    return [dict(row) for row in rows]