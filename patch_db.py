import os

with open(r'Addons\Czech_journals\utils\database.py', 'r', encoding='utf-8') as f:
    code = f.read()

old_config = '''# Incremented to db1.2 to include 'domain' column for easier filtering
DB_NAME = "db1.2.sqlite"
DB_PATH = os.path.join(PROJECT_ROOT, DB_NAME)
PREV_DB_PATH = os.path.join(PROJECT_ROOT, "db1.1.sqlite")
OLD_DB_PATH = os.path.join(PROJECT_ROOT, "db1.0.sqlite")'''

new_config = '''# Moved DB to specific DATA directory
DB_NAME = "czech_news_1.sqlite"
DB_DIR = os.path.join(PROJECT_ROOT, "Addons", "Czech_journals", "DATA", "DATABASE")
os.makedirs(DB_DIR, exist_ok=True)
DB_PATH = os.path.join(DB_DIR, DB_NAME)
PREV_DB_PATH = os.path.join(PROJECT_ROOT, "db1.1.sqlite")
OLD_DB_PATH = os.path.join(PROJECT_ROOT, "db1.0.sqlite")'''

if old_config in code:
    code = code.replace(old_config, new_config)
    with open(r'Addons\Czech_journals\utils\database.py', 'w', encoding='utf-8') as f:
        f.write(code)
    print('Patched database.py!')
else:
    print('Could not find config in database.py')
