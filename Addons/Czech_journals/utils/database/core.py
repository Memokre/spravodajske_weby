import sqlite3
import os
from urllib.parse import urlparse

# --- CONFIGURATION & PATH RESOLUTION ---
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
# Core is now in utils/database, so PROJECT_ROOT is 4 levels up
PROJECT_ROOT = os.path.abspath(os.path.join(CURRENT_DIR, "..", "..", "..", ".."))

# Moved DB to specific DATA directory
DB_NAME = "czech_news_1.sqlite"
DB_DIR = os.path.join(PROJECT_ROOT, "Addons", "Czech_journals", "DATA", "DATABASE")
os.makedirs(DB_DIR, exist_ok=True)
DB_PATH = os.path.join(DB_DIR, DB_NAME)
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
    conn = sqlite3.connect(path, timeout=30.0)
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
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
    conn.commit()

_DB_INITIALIZED = False

def init_db():
    global _DB_INITIALIZED
    if _DB_INITIALIZED:
        return
    conn = get_connection()
    ensure_schema(conn)
    conn.close()
    
    if os.path.exists(PREV_DB_PATH):
        migrate_to_1_2()
    elif os.path.exists(OLD_DB_PATH):
        migrate_from_old_db()
        
    conn = get_connection()
    try:
        check = conn.execute("SELECT 1 FROM articles WHERE domain IS NULL OR domain = 'unknown' LIMIT 1").fetchone()
        if check:
            fix_unknown_entries()
    except:
        pass
    finally:
        conn.close()
    _DB_INITIALIZED = True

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
