import time
import threading
from AnyQt.QtCore import QThread, pyqtSignal
from Addons.Czech_journals.widgets.news_scraper.event_bus import EventBus, ScraperEvents
from Addons.Czech_journals.widgets.news_scraper.orchestrator import run_scraper as run_hardcoded


class MergedWorker(QThread):
    sig_log = pyqtSignal(str)
    sig_progress = pyqtSignal(float)
    sig_status = pyqtSignal(str, str)
    sig_partial_data = pyqtSignal(object)
    sig_finished = pyqtSignal(object)
    sig_error = pyqtSignal(str)

    def __init__(self, sources_tuples, limit, only_new_articles, fill_from_db=False, limit_mode=1, max_workers=4):
        super().__init__()
        self.sources_tuples = sources_tuples
        self.limit = limit
        self.only_new_articles = bool(only_new_articles)
        self.fill_from_db = fill_from_db
        self.limit_mode = limit_mode
        self.max_workers = max(1, int(max_workers))
        self._is_stopped = False
        self._timed_out = False
        self.last_activity_time = time.time()

        def timeout_monitor():
            while not self._is_stopped:
                time.sleep(2)
                if time.time() - self.last_activity_time > 60:
                    self._timed_out = True
                    self.sig_log.emit("<b><font color='red'>[TIMEOUT] Scraper Anti-Freeze: No activity for 60 seconds. Aborting scraper...</font></b>")
                    self.stop()
                    break

        self.monitor_thread = threading.Thread(target=timeout_monitor, daemon=True)

    def update_activity(self):
        self.last_activity_time = time.time()

    def stop(self):
        self._is_stopped = True

    def run(self):
        self.monitor_thread.start()
        hardcoded_sources = [src for t, src in self.sources_tuples if t == "hardcoded"]

        all_results = []
        all_statuses = {}

        try:
            if hardcoded_sources and not self._is_stopped:
                self.sig_log.emit(f"--- Starting Scrapers: {len(hardcoded_sources)} sources ---")
                news_bus = EventBus()

                def on_log(msg):
                    self.update_activity()
                    self.sig_log.emit(msg)

                def on_progress(p):
                    self.update_activity()
                    self.sig_progress.emit(p)

                def on_status(src, col):
                    self.update_activity()
                    self.sig_status.emit(src, col)

                def on_data(data):
                    self.update_activity()
                    self.sig_partial_data.emit(data)

                news_bus.subscribe(ScraperEvents.LOG, on_log)
                news_bus.subscribe(ScraperEvents.PROGRESS, on_progress)
                news_bus.subscribe(ScraperEvents.STATUS_CHANGE, on_status)
                news_bus.subscribe(ScraperEvents.DATA_READY, on_data)

                res, stats = run_hardcoded(
                    source_names=hardcoded_sources,
                    stop_check_callback=lambda: self._is_stopped,
                    max_articles=self.limit,
                    only_new_articles=self.only_new_articles,
                    event_bus=news_bus,
                    max_workers=self.max_workers,
                    limit_mode=self.limit_mode
                )
                if res:
                    all_results.extend(res)

                if self._timed_out:
                    if getattr(self, 'fill_from_db', False):
                        self.sig_log.emit("[PARTIAL] Timeout reached; filling remaining quota from database...")
                    else:
                        self.sig_log.emit("[PARTIAL] Timeout reached; outputting partial data collected prior to timeout...")
                elif self._is_stopped:
                    self.sig_log.emit("[PARTIAL] Scraper stopped; outputting partial data collected so far...")

                if getattr(self, 'fill_from_db', False):
                    from Addons.Czech_journals.utils import database
                    from Addons.Czech_journals.widgets.news_scraper.orchestrator import SCRAPERS
                    hardcoded_domains = []
                    for src in hardcoded_sources:
                        mod = SCRAPERS.get(src)
                        base_url = getattr(mod, "SCRAPER_CONFIG", {}).get("base_url", "") if mod else ""
                        dom = database.get_root_domain(base_url) if base_url else ""
                        if dom and dom not in hardcoded_domains:
                            hardcoded_domains.append(dom)

                    counts = {}
                    for r in all_results:
                        d = r.get("domain", "") or database.get_root_domain(r.get("url", ""))
                        if d:
                            counts[d] = counts.get(d, 0) + 1

                    db_results = []
                    if self.limit_mode == 0:
                        missing = self.limit - len(all_results)
                        if missing > 0 and hardcoded_domains:
                            db_rows = database.fetch_articles_filtered(
                                domains=hardcoded_domains,
                                limit=missing,
                                sort_newest=True,
                                limit_mode=0
                            )
                            existing_urls = {r.get("url") for r in all_results}
                            for r in db_rows:
                                r_dict = dict(r)
                                if r_dict.get("url") not in existing_urls:
                                    db_results.append(r_dict)
                                    existing_urls.add(r_dict.get("url"))
                    else:
                        existing_urls = {r.get("url") for r in all_results}
                        for dom in hardcoded_domains:
                            c = counts.get(dom, 0)
                            missing = self.limit - c
                            if missing > 0:
                                db_rows = database.fetch_articles_filtered(domains=[dom], limit=missing, sort_newest=True)
                                for r in db_rows:
                                    r_dict = dict(r)
                                    if r_dict.get("url") not in existing_urls:
                                        db_results.append(r_dict)
                                        existing_urls.add(r_dict.get("url"))

                    if db_results:
                        self.sig_log.emit(f"Filled {len(db_results)} missing articles from database to reach limits.")
                        all_results.extend(db_results)

                if self.limit_mode == 0 and len(all_results) > self.limit:
                    all_results = all_results[:self.limit]

                if stats:
                    all_statuses.update(stats)

            self.sig_finished.emit((all_results, all_statuses))
        except Exception as e:
            self.sig_log.emit(f"<b><font color='red'>Scraper Worker Error: {e}</font></b>")
            self.sig_error.emit(str(e))
            self.sig_finished.emit((all_results, all_statuses))
        finally:
            self._is_stopped = True
