import sqlite3
import os
import json

db_path = r'C:\Users\tomas\Desktop\Orange_datamining\db1.2.sqlite'
if not os.path.exists(db_path):
    print(f'Database not found at {db_path}')
    exit()

conn = sqlite3.connect(db_path)
conn.row_factory = sqlite3.Row
c = conn.cursor()

c.execute('SELECT DISTINCT domain FROM articles WHERE domain IS NOT NULL')
domains = [r[0] for r in c.fetchall()]

for domain in domains:
    print(f'\n=== TOP 20 ARTICLES FOR SOURCE: {domain} ===')
    c.execute('''
        SELECT id, url, date_published, length(full_content) as content_len, tagged_content 
        FROM articles 
        WHERE domain = ? 
        ORDER BY date_published DESC 
        LIMIT 20
    ''', (domain,))
    
    rows = c.fetchall()
    for row in rows:
        tagged = row['tagged_content']
        state = 'None/Empty'
        
        if tagged and tagged != 'None' and tagged.strip():
            try:
                parsed = json.loads(tagged)
                if isinstance(parsed, list):
                    if len(parsed) == 0:
                        state = 'VALID JSON, BUT EMPTY LIST []'
                    else:
                        first_tok = parsed[0]
                        if isinstance(first_tok, dict):
                            state = f'VALID JSON (list of dicts, {len(parsed)} tokens)'
                        else:
                            state = f'CORRUPTED JSON (list of {type(first_tok)}, e.g. {str(first_tok)[:20]})'
                else:
                    state = f'CORRUPTED JSON (Not a list, is {type(parsed)})'
            except Exception as e:
                state = f'CORRUPTED JSON (Parse Error: {e})'
        else:
            state = f'UNCACHED ({tagged})'
            
        print(f'ID: {row["id"]:>4} | Len: {row["content_len"]:>5} | Tag Cache State: {state} | URL: {row["url"][:60]}')
