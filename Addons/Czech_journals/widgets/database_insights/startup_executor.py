from AnyQt.QtCore import QThread, pyqtSignal
from Addons.Czech_journals.utils import database, funcs


class StartupExportWorker(QThread):
    finished = pyqtSignal(object, int)
    error = pyqtSignal(str)

    def __init__(self, start, end, limit, sort_newest, domains, cache_filter, limit_mode):
        super().__init__()
        self.start_dt = start
        self.end_dt = end
        self.limit = limit
        self.sort_newest = sort_newest
        self.domains = domains
        self.cache_filter = cache_filter
        self.limit_mode = limit_mode
        self.is_stopped = False

    def stop(self):
        self.is_stopped = True

    def run(self):
        try:
            rows = database.fetch_articles_filtered(
                self.start_dt,
                self.end_dt,
                limit=self.limit,
                sort_newest=self.sort_newest,
                domains=self.domains,
                cache_filter=self.cache_filter,
                limit_mode=self.limit_mode,
            )
            if self.is_stopped:
                return
            if not rows:
                self.finished.emit(None, 0)
                return
            for row in rows:
                row["source"] = row.get("domain", row.get("source"))
                if "date" in row and "date_published" not in row:
                    row["date_published"] = row["date"]
                if "full_content" in row and "body" not in row:
                    row["body"] = row["full_content"]
                for key in list(row.keys()):
                    if key in ("date", "date_published", "scraped_at"):
                        row[key] = funcs.to_unix_timestamp(row[key])
            if self.is_stopped:
                return
            corpus = funcs.transform_to_corpus(rows)
            if not self.is_stopped:
                self.finished.emit(corpus, len(rows))
        except Exception as e:
            if not self.is_stopped:
                self.error.emit(str(e))


def execute_startup_export(widget):
    if getattr(widget, "freeze_outputs", False):
        widget.log_activity("Startup export skipped (outputs are frozen).")
        return
    settings = getattr(widget, "startup_settings", None)
    if not getattr(widget, "startup_export", False) or not isinstance(settings, dict) or not settings:
        return

    widget.log_activity("Executing saved startup export in background...")
    start = settings.get("start")
    end = settings.get("end")
    raw_limit = settings.get("limit", 100)
    if raw_limit is None:
        limit = None
    else:
        try:
            limit = max(1, int(raw_limit))
        except (TypeError, ValueError):
            limit = 100
    sort_newest = bool(settings.get("sort_newest", True))
    raw_domains = settings.get("domains", [])
    domains = list(raw_domains) if isinstance(raw_domains, (list, tuple)) else []
    try:
        cache_filter = int(settings.get("cache_filter", 2))
    except (TypeError, ValueError):
        cache_filter = 2
    try:
        limit_mode = int(settings.get("limit_mode", 0))
    except (TypeError, ValueError):
        limit_mode = 0
    if settings.get("all_domains", False):
        domains = None

    if hasattr(widget, "stop_worker"):
        widget.stop_worker("_startup_worker")

    worker = StartupExportWorker(start, end, limit, sort_newest, domains, cache_filter, limit_mode)

    def _on_done(corpus, count):
        if corpus is not None:
            if getattr(widget, "freeze_outputs", False):
                widget.log_activity("Startup export skipped (outputs are frozen).")
                return
            widget._last_emitted_corpus = corpus
            widget.log_activity(f"Startup: Exported {count} articles from database.")
            if getattr(widget, "TRY_CORPUS", False) and hasattr(widget.Outputs, "corpus") and widget.Outputs.corpus:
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
