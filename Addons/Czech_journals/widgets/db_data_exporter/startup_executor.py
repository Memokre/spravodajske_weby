import pandas as pd
from Addons.Czech_journals.utils import database


def execute_startup_export(widget):
    if not getattr(widget, "startup_export", False) or not getattr(widget, "startup_settings", {}):
        return

    widget.log_activity("Executing saved startup export...")
    try:
        settings = widget.startup_settings
        start = settings.get("start")
        end = settings.get("end")
        limit = settings.get("limit", 100)
        sort_newest = settings.get("sort_newest", True)
        domains = settings.get("domains", [])
        cache_filter = settings.get("cache_filter", 2)
        limit_mode = settings.get("limit_mode", 0)
        if settings.get("all_domains", False):
            domains = None

        rows = database.fetch_articles_filtered(
            start, end, limit=limit, sort_newest=sort_newest,
            domains=domains, cache_filter=cache_filter, limit_mode=limit_mode
        )
        if rows:
            for r in rows:
                r['source'] = r.get('domain', r.get('source'))
            widget.log_activity(f"Startup: Exported {len(rows)} articles from database.")
            widget.process_output(pd.DataFrame(rows))
    except Exception as e:
        widget.log_activity(f"Startup export error: {e}")
