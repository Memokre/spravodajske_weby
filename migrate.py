import os
import shutil
import glob

base_dir = r"C:\Users\tomas\Desktop\Orange_datamining\Addons\Czech_journals\widgets"
news_dir = os.path.join(base_dir, "news_scraper")
smart_dir = os.path.join(base_dir, "smart_scraper")
merged_dir = os.path.join(base_dir, "merged_scraper")

def safe_move(src, dst):
    if os.path.exists(src):
        try:
            shutil.copy2(src, dst)
            os.remove(src)
        except Exception as e:
            print(f"Error moving {src}: {e}")

safe_move(os.path.join(smart_dir, "learning_tab.py"), os.path.join(news_dir, "learning_tab.py"))
safe_move(os.path.join(smart_dir, "log_tab.py"), os.path.join(news_dir, "log_tab.py"))
safe_move(os.path.join(smart_dir, "edit_tab.py"), os.path.join(news_dir, "edit_tab.py"))
safe_move(os.path.join(smart_dir, "site_knowledge.json"), os.path.join(news_dir, "site_knowledge.json"))
safe_move(os.path.join(merged_dir, "scraper_tab.py"), os.path.join(news_dir, "scraper_tab.py"))
safe_move(os.path.join(merged_dir, "db_tab.py"), os.path.join(news_dir, "db_tab.py"))
safe_move(os.path.join(smart_dir, "orchestrator.py"), os.path.join(news_dir, "smart_orchestrator.py"))

for py_file in glob.glob(os.path.join(news_dir, "*.py")):
    try:
        with open(py_file, "r", encoding="utf-8") as f:
            content = f.read()
        content = content.replace("Addons.Czech_journals.widgets.smart_scraper", "Addons.Czech_journals.widgets.news_scraper")
        content = content.replace("Addons.Czech_journals.widgets.merged_scraper", "Addons.Czech_journals.widgets.news_scraper")
        with open(py_file, "w", encoding="utf-8") as f:
            f.write(content)
    except Exception as e:
        print(f"Error processing {py_file}: {e}")

ow_merged = os.path.join(base_dir, "ow_merged_scraper.py")
ow_news = os.path.join(base_dir, "ow_news_scraper.py")
if os.path.exists(ow_merged):
    try:
        with open(ow_merged, "r", encoding="utf-8") as f:
            content = f.read()
        content = content.replace("OWMergedScraper", "OWNewsScraper")
        content = content.replace('"Merged News Scraper"', '"Czech News Scraper"')
        content = content.replace("Addons.Czech_journals.widgets.smart_scraper", "Addons.Czech_journals.widgets.news_scraper")
        content = content.replace("Addons.Czech_journals.widgets.merged_scraper", "Addons.Czech_journals.widgets.news_scraper")
        with open(ow_news, "w", encoding="utf-8") as f:
            f.write(content)
    except Exception as e:
        print(f"Error processing ow_merged_scraper.py: {e}")

# Delete obsolete .py files
def safe_remove(path):
    try:
        if os.path.exists(path):
            if os.path.isdir(path):
                shutil.rmtree(path, ignore_errors=True)
            else:
                os.remove(path)
    except Exception as e:
        print(f"Could not remove {path}: {e}")

for f in glob.glob(os.path.join(smart_dir, "*.py")) + glob.glob(os.path.join(merged_dir, "*.py")):
    safe_remove(f)
safe_remove(os.path.join(base_dir, "ow_smart_scraper.py"))
safe_remove(os.path.join(base_dir, "ow_merged_scraper.py"))

# Attempt to remove dirs (might fail due to __pycache__ locks)
safe_remove(smart_dir)
safe_remove(merged_dir)

# Scheduled scripts
sched_dir = r"C:\Users\tomas\Desktop\Orange_datamining\Scheduled_scripts"
def rename_and_replace(old_name, new_name):
    old_p = os.path.join(sched_dir, old_name)
    new_p = os.path.join(sched_dir, new_name)
    if os.path.exists(old_p):
        try:
            with open(old_p, "r", encoding="utf-8") as f:
                content = f.read()
            content = content.replace("run_merged_automation.py", "run_news_automation.py")
            content = content.replace("merged_scraper", "news_scraper")
            content = content.replace("Merged", "News")
            with open(new_p, "w", encoding="utf-8") as f:
                f.write(content)
            if old_name != new_name:
                os.remove(old_p)
        except Exception as e:
            print(f"Error with {old_name}: {e}")

rename_and_replace("run_merged_automation.py", "run_news_automation.py")
rename_and_replace("merged_scraper_bg.bat", "news_scraper_bg.bat")
rename_and_replace("merged_scraper_bg.sh", "news_scraper_bg.sh")

print("Migration completed.")
