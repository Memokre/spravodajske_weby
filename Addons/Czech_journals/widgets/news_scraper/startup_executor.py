import datetime
import calendar
from Addons.Czech_journals.widgets.database_insights.startup_executor import StartupExportWorker


def _safe_int(val, default, lo=None, hi=None):
    try:
        v = int(val)
    except (TypeError, ValueError):
        return default
    if lo is not None and v < lo:
        return default
    if hi is not None and v > hi:
        return default
    return v


def _safe_iso_date(val):
    if not val or not isinstance(val, str):
        return None
    try:
        return datetime.date.fromisoformat(val.strip())
    except ValueError:
        return None


def execute_startup_action(widget):
    if not widget.startup_action:
        return
    if getattr(widget, "freeze_outputs", False) and widget.startup_action == "export":
        widget.log_activity("Startup export skipped (outputs are frozen).")
        return

    cfg = getattr(widget, "startup_settings", None)
    if not isinstance(cfg, dict):
        widget.log_activity("Warning: invalid startup_settings; skipping startup action.")
        return

    widget.log_activity(f"Executing saved startup action: {widget.startup_action}")
    widget.tabs_widget.setCurrentIndex(2)

    if widget.startup_action == "scrape":
        raw_sources = cfg.get("sources", [])
        sources = list(raw_sources) if isinstance(raw_sources, (list, tuple)) else []
        limit = _safe_int(cfg.get("limit", 10), 10, lo=1, hi=100000)
        limit_mode = _safe_int(cfg.get("limit_mode", getattr(widget, "scraper_articles_limit_mode", 1)), 1, lo=0, hi=2)
        only_new_articles = cfg.get("only_new_articles")
        if only_new_articles is None and "match_urls_from_db" in cfg:
            only_new_articles = not bool(cfg.get("match_urls_from_db", True))
        fill_from_db = bool(cfg.get("fill_from_db", False)) if cfg.get("fill_from_db") is not None else None
        max_workers = cfg.get("max_workers")
        if max_workers is None and "is_multi" in cfg:
            max_workers = _safe_int(cfg.get("num_threads", 4), 4, lo=1, hi=32) if cfg.get("is_multi") else 1
        elif max_workers is not None:
            max_workers = _safe_int(max_workers, 4, lo=1, hi=32)
        if sources:
            widget.scraper_tab.is_scraping = True
            widget.scraper_tab.update_button_style(scraping=True)
            widget.start_scraping(
                sources,
                limit,
                limit_mode=limit_mode,
                only_new_articles=only_new_articles,
                fill_from_db=fill_from_db,
                max_workers=max_workers,
            )
    elif widget.startup_action == "export":
        timeframe_mode = _safe_int(cfg.get("timeframe_mode"), None, lo=0, hi=5)
        start = None
        end = None
        if timeframe_mode == 5 or (timeframe_mode is None and cfg.get("last_n_days")):
            days = _safe_int(cfg.get("last_n_days", 7), 7, lo=1, hi=36500)
            start_dt = datetime.datetime.now() - datetime.timedelta(days=days)
            start = datetime.datetime(start_dt.year, start_dt.month, start_dt.day)
            end = None
        elif timeframe_mode == 1:
            y = _safe_int(cfg.get("year"), datetime.datetime.now().year, lo=1990, hi=2100)
            m = _safe_int(cfg.get("month"), 1, lo=1, hi=12)
            start = datetime.datetime(y, m, 1)
            end = datetime.datetime(y, m, calendar.monthrange(y, m)[1], 23, 59, 59)
        elif timeframe_mode == 2:
            dt = _safe_iso_date(cfg.get("date_newer"))
            if dt:
                start = datetime.datetime(dt.year, dt.month, dt.day)
        elif timeframe_mode == 3:
            dt = _safe_iso_date(cfg.get("date_older"))
            if dt:
                end = datetime.datetime(dt.year, dt.month, dt.day, 23, 59, 59)
        elif timeframe_mode == 4:
            df = _safe_iso_date(cfg.get("date_from"))
            dt = _safe_iso_date(cfg.get("date_to"))
            if df:
                start = datetime.datetime(df.year, df.month, df.day)
            if dt:
                end = datetime.datetime(dt.year, dt.month, dt.day, 23, 59, 59)
        else:
            start = cfg.get("start")
            end = cfg.get("end")

        raw_limit = cfg.get("limit", 100)
        limit = None if raw_limit is None else _safe_int(raw_limit, 100, lo=1, hi=1000000)
        sort_newest = bool(cfg.get("sort_newest", True))
        raw_domains = cfg.get("domains", [])
        domains = list(raw_domains) if isinstance(raw_domains, (list, tuple)) else []
        cache_filter = _safe_int(cfg.get("cache_filter", 2), 2, lo=0, hi=2)
        all_domains = bool(cfg.get("all_domains", False))
        if all_domains:
            domains = None

        if not domains and not all_domains:
            return

        limit_mode = _safe_int(cfg.get("limit_mode", getattr(widget, "db_articles_limit_mode", 1)), 1, lo=0, hi=2)
        if hasattr(widget, "stop_worker"):
            widget.stop_worker("_startup_worker")

        worker = StartupExportWorker(start, end, limit, sort_newest, domains, cache_filter, limit_mode)

        def _on_done(corpus, count):
            if corpus is not None:
                if getattr(widget, "freeze_outputs", False):
                    widget.log_activity("Startup export skipped (outputs are frozen).")
                    return
                widget._last_emitted_corpus = corpus
                widget.log_activity(f"Startup: Exported {count} articles from DB.")
                if hasattr(widget.Outputs, "corpus") and widget.Outputs.corpus:
                    widget.Outputs.corpus.send(corpus)
                widget.Outputs.data.send(corpus)
            else:
                widget.log_activity("Startup: No articles matched the saved export criteria.")

        def _on_err(err_msg):
            widget.log_activity(f"Startup export error: {err_msg}")

        worker.finished.connect(_on_done)
        worker.error.connect(_on_err)
        widget._startup_worker = worker
        worker.start()
