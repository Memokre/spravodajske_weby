import datetime
import calendar
from Addons.Czech_journals.utils import database
import pandas as pd


def execute_startup_action(widget):
    if not widget.startup_action:
        return

    widget.log_activity(f"Executing saved startup action: {widget.startup_action}")
    widget.tabs_widget.setCurrentIndex(2)

    if widget.startup_action == "scrape":
        sources = widget.startup_settings.get("sources", [])
        limit = widget.startup_settings.get("limit", 10)
        limit_mode = widget.startup_settings.get("limit_mode", getattr(widget, "scraper_articles_limit_mode", 1))
        if sources:
            widget.scraper_tab.is_scraping = True
            widget.scraper_tab.update_button_style(scraping=True)
            widget.start_scraping(sources, limit, limit_mode=limit_mode)
    elif widget.startup_action == "export":
        timeframe_mode = widget.startup_settings.get("timeframe_mode")
        start = None
        end = None
        if timeframe_mode == 5 or widget.startup_settings.get("last_n_days"):
            days = widget.startup_settings.get("last_n_days", 7)
            start_dt = datetime.datetime.now() - datetime.timedelta(days=days)
            start = datetime.datetime(start_dt.year, start_dt.month, start_dt.day)
            end = None
        elif timeframe_mode == 1:
            y = widget.startup_settings.get("year", datetime.datetime.now().year)
            m = widget.startup_settings.get("month", 1)
            start = datetime.datetime(y, m, 1)
            end = datetime.datetime(y, m, calendar.monthrange(y, m)[1], 23, 59, 59)
        elif timeframe_mode == 2:
            d_str = widget.startup_settings.get("date_newer")
            if d_str:
                dt = datetime.date.fromisoformat(d_str)
                start = datetime.datetime(dt.year, dt.month, dt.day)
        elif timeframe_mode == 3:
            d_str = widget.startup_settings.get("date_older")
            if d_str:
                dt = datetime.date.fromisoformat(d_str)
                end = datetime.datetime(dt.year, dt.month, dt.day, 23, 59, 59)
        elif timeframe_mode == 4:
            df_str = widget.startup_settings.get("date_from")
            dt_str = widget.startup_settings.get("date_to")
            if df_str:
                df = datetime.date.fromisoformat(df_str)
                start = datetime.datetime(df.year, df.month, df.day)
            if dt_str:
                dt = datetime.date.fromisoformat(dt_str)
                end = datetime.datetime(dt.year, dt.month, dt.day, 23, 59, 59)
        else:
            start = widget.startup_settings.get("start")
            end = widget.startup_settings.get("end")

        limit = widget.startup_settings.get("limit", 100)
        sort_newest = widget.startup_settings.get("sort_newest", True)
        domains = widget.startup_settings.get("domains", [])
        cache_filter = widget.startup_settings.get("cache_filter", 2)
        all_domains = widget.startup_settings.get("all_domains", False)
        if all_domains:
            domains = None

        if not domains and not all_domains:
            return

        limit_mode = widget.startup_settings.get("limit_mode", getattr(widget, "db_articles_limit_mode", 1))
        rows = database.fetch_articles_filtered(
            start, end, limit=limit, sort_newest=sort_newest, domains=domains, cache_filter=cache_filter, limit_mode=limit_mode
        )
        if rows:
            for r in rows:
                r['source'] = r.get('domain', r.get('source'))
            widget.log_activity(f"Startup: Exported {len(rows)} articles from DB.")
            widget.process_output(pd.DataFrame(rows))
