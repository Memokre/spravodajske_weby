from .core import get_connection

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
    
def clear_model_cache(task_type):
    conn = get_connection()
    c = conn.cursor()
    c.execute("DELETE FROM model_cache WHERE task_type = ?", (task_type,))
    conn.commit()
    conn.close()
