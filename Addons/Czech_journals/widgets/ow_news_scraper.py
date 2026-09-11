import sys
import os
import datetime
import threading
import asyncio
import warnings
import traceback
from AnyQt.QtCore import pyqtSignal, Qt, QObject, QThread
from AnyQt.QtWidgets import QMessageBox, QSplitter, QVBoxLayout, QWidget, QPushButton, QHBoxLayout, QLabel
from Orange.widgets import gui
from Orange.widgets.widget import OWWidget, Output
from Orange.widgets.settings import Setting
from Orange.data import Table

TRY_CORPUS = False
try:
    from orangecontrib.text.corpus import Corpus
    TRY_CORPUS = True
except ImportError:
    pass

from Addons.Czech_journals.widgets.news_scraper.scraper_tab import ScraperTab
from Addons.Czech_journals.widgets.news_scraper.db_tab import DatabaseTab
from Addons.Czech_journals.widgets.core_ui import CzechJournalsBaseWidget
from Addons.Czech_journals.widgets.news_scraper.on_start_tab import OnStartTab
from Addons.Czech_journals.widgets.news_scraper.stats_tab import StatsTab

from Addons.Czech_journals.widgets.news_scraper.orchestrator import run_scraper as run_hardcoded

from Addons.Czech_journals.widgets.news_scraper.event_bus import EventBus, ScraperEvents

if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

warnings.filterwarnings("ignore", category=ResourceWarning)

class MergedWorker(QThread):
    sig_log = pyqtSignal(str)
    sig_progress = pyqtSignal(float)
    sig_status = pyqtSignal(str, str)
    sig_partial_data = pyqtSignal(object)
    sig_finished = pyqtSignal(object)

    def __init__(self, sources_tuples, limit, match_urls_from_db, fill_from_db=False):
        super().__init__()
        self.sources_tuples = sources_tuples
        self.limit = limit
        self.match_urls_from_db = match_urls_from_db
        self.fill_from_db = fill_from_db
        self._is_stopped = False

        import time
        import threading
        self.last_activity_time = time.time()
        
        def timeout_monitor():
            while not self._is_stopped:
                time.sleep(5)
                if time.time() - self.last_activity_time > 60:
                    self.sig_log.emit("<b><font color='red'>[TIMEOUT] Scraper Anti-Freeze: No activity for 60 seconds. Aborting scraper...</font></b>")
                    self.stop()
                    break
                    
        self.monitor_thread = threading.Thread(target=timeout_monitor, daemon=True)

    def update_activity(self):
        import time
        self.last_activity_time = time.time()

    def stop(self):
        self._is_stopped = True

    def run(self):
        self.monitor_thread.start()
        hardcoded_sources = [src for t, src in self.sources_tuples if t == "hardcoded"]

        all_results = []
        all_statuses = {}

        if hardcoded_sources and not self._is_stopped:
            self.sig_log.emit(f"--- Starting Scrapers: {len(hardcoded_sources)} sources ---")
            news_bus = EventBus()
            
            def on_log(msg):
                self.update_activity()
                self.sig_log.emit(msg)
                
            def on_progress(p):
                self.update_activity()
                self.sig_progress.emit(p)
                
            news_bus.subscribe(ScraperEvents.LOG, on_log)
            news_bus.subscribe(ScraperEvents.PROGRESS, on_progress)
            news_bus.subscribe(ScraperEvents.STATUS_CHANGE, self.sig_status.emit)
            news_bus.subscribe(ScraperEvents.DATA_READY, self.sig_partial_data.emit)

            res, stats = run_hardcoded(
                source_names=hardcoded_sources,
                stop_check_callback=lambda: self._is_stopped,
                max_articles=self.limit,
                only_new_articles=not self.match_urls_from_db,
                event_bus=news_bus
            )
            if res: all_results.extend(res)
            
            if getattr(self, 'fill_from_db', False):
                from Addons.Czech_journals.utils import database
                counts = {}
                for r in all_results:
                    d = r.get("domain", "")
                    counts[d] = counts.get(d, 0) + 1
                
                db_results = []
                for src in hardcoded_sources:
                    c = counts.get(src, 0)
                    missing = self.limit - c
                    if missing > 0:
                        db_rows = database.fetch_articles_filtered(domains=[src], limit=missing, sort_newest=True)
                        # Avoid duplicates if match_urls_from_db is true and it returned some
                        existing_urls = {r.get("url") for r in all_results}
                        for r in db_rows:
                            r_dict = dict(r)
                            if r_dict.get("url") not in existing_urls:
                                db_results.append(r_dict)
                                existing_urls.add(r_dict.get("url"))
                
                if db_results:
                    self.sig_log.emit(f"Filled {len(db_results)} missing articles from database to reach limits.")
                    all_results.extend(db_results)

            if stats: all_statuses.update(stats)

        if not self._is_stopped:
            self.sig_finished.emit((all_results, all_statuses))


class OWNewsScraper(CzechJournalsBaseWidget):
    name = "News Scraper"
    description = "Combines hardcoded and smart news scraping. Outputs Table and Corpus."
    icon = "icons/news_scraper.svg"
    priority = 10
    category = "Czech Journals"
    keywords = ["scraper", "news", "smart", "czech"]

    want_main_area = False
    resizing_enabled = True
    help = "widgets/news_scraper"

    # --- PERSISTENT SETTINGS ---
    selected_source_index = Setting(0, schema_only=True)
    show_debug = Setting(True, schema_only=True)
    match_urls_from_db = Setting(True, schema_only=True)
    fill_from_db = Setting(False, schema_only=True)
    startup_action = Setting("", schema_only=True)
    startup_settings = Setting({}, schema_only=True)
    
    # Scraper Tab Settings
    scraper_article_limit = Setting(10, schema_only=True)
    scraper_selected_sources = Setting([], schema_only=True)

    # DB Tab Settings
    db_timeframe_mode = Setting(0, schema_only=True)
    db_spin_year = Setting(datetime.datetime.now().year, schema_only=True)
    db_combo_month = Setting(datetime.datetime.now().month - 1, schema_only=True)
    db_date_newer = Setting("", schema_only=True)
    db_date_older = Setting("", schema_only=True)
    db_date_from = Setting("", schema_only=True)
    db_date_to = Setting("", schema_only=True)
    db_limit = Setting(10, schema_only=True)
    db_sort_newest = Setting(True, schema_only=True)
    db_cache_filter = Setting(2, schema_only=True)
    db_selected_domains = Setting([], schema_only=True)
    db_last_n_days = Setting(7, schema_only=True)
    
    # --- THREAD SIGNALS ---
    sig_log = pyqtSignal(str)
    sig_progress = pyqtSignal(float)
    sig_finished = pyqtSignal(object)
    sig_partial_data = pyqtSignal(object)
    sig_status = pyqtSignal(str, str)

    class Outputs:
        data = Output("Data", Table)
        corpus = Output("Corpus", Corpus) if TRY_CORPUS else None

    width = 750
    height = 400

    def __init__(self):
        super().__init__()
        
        # Set 3:1 ratio for controls vs log panel
        self.main_h_layout.setStretchFactor(self.controls_panel, 3)
        self.main_h_layout.setStretchFactor(self.log_panel, 1)
        
        self.should_stop = False

        self.sig_log.connect(self.log_activity)
        self.sig_progress.connect(self.progressBarSet)
        self.sig_finished.connect(self.on_scraping_finished)
        self.sig_partial_data.connect(self.process_output)
        self.sig_status.connect(self.on_status_updated)
        
        self.tabs_widget = gui.tabWidget(self.controls_panel)
        self.controls_layout.addWidget(self.tabs_widget)
        
        # Tab 1: Scraper
        t1 = gui.createTabPage(self.tabs_widget, "Scraper")
        self.scraper_tab = ScraperTab(t1, self)
        t1.layout().addWidget(self.scraper_tab)
        
        # Tab 2: Database
        t2 = gui.createTabPage(self.tabs_widget, "Database")
        self.db_tab = DatabaseTab(t2, self)
        t2.layout().addWidget(self.db_tab)
        
        # Tab 3: On Start
        t3 = gui.createTabPage(self.tabs_widget, "On Start")
        self.on_start_tab = OnStartTab(t3, self)
        t3.layout().addWidget(self.on_start_tab)
        
        # Tab 4: Stats
        t4 = gui.createTabPage(self.tabs_widget, "Stats")
        self.stats_tab = StatsTab(t4, self)
        t4.layout().addWidget(self.stats_tab)
        
        self.tabs_widget.currentChanged.connect(self.on_tab_changed)

        try:
            from Addons.Czech_journals.utils import database
            database.init_db()
        except Exception as e:
            if "SchemaMigrationError" in str(e.__class__) or "Failed to migrate" in str(e):
                self.scraper_tab.show_db_error()
                self.log_activity(f"<b><font color='red'>CRITICAL DB ERROR: {e}</font></b>")
        
        self._worker_thread = None
        self._worker = None

        # Execute startup action if configured
        from AnyQt.QtCore import QTimer
        QTimer.singleShot(1000, self.execute_startup_action)

    def on_tab_changed(self, index):
        if index == 3:
            if not self.stats_tab.loaded:
                self.stats_tab.refresh_stats()

    def switch_to_startup_tab(self):
        self.on_start_tab.refresh_ui()
        self.tabs_widget.setCurrentIndex(2)

    def execute_startup_action(self):
        if not self.startup_action:
            return
            
        self.log_activity(f"Executing saved startup action: {self.startup_action}")
        self.tabs_widget.setCurrentIndex(2)
        
        if self.startup_action == "scrape":
            sources = self.startup_settings.get("sources", [])
            limit = self.startup_settings.get("limit", 10)
            if sources:
                self.scraper_tab.is_scraping = True
                self.scraper_tab.update_button_style(scraping=True)
                self.start_scraping(sources, limit)
        elif self.startup_action == "export":
            timeframe_mode = self.startup_settings.get("timeframe_mode")
            start = None
            end = None
            if timeframe_mode == 5 or self.startup_settings.get("last_n_days"):
                days = self.startup_settings.get("last_n_days", 7)
                start_dt = datetime.datetime.now() - datetime.timedelta(days=days)
                start = datetime.datetime(start_dt.year, start_dt.month, start_dt.day)
                end = None
            elif timeframe_mode == 1:
                y = self.startup_settings.get("year", datetime.datetime.now().year)
                m = self.startup_settings.get("month", 1)
                import calendar
                start = datetime.datetime(y, m, 1)
                end = datetime.datetime(y, m, calendar.monthrange(y, m)[1], 23, 59, 59)
            elif timeframe_mode == 2:
                d_str = self.startup_settings.get("date_newer")
                if d_str:
                    dt = datetime.date.fromisoformat(d_str)
                    start = datetime.datetime(dt.year, dt.month, dt.day)
            elif timeframe_mode == 3:
                d_str = self.startup_settings.get("date_older")
                if d_str:
                    dt = datetime.date.fromisoformat(d_str)
                    end = datetime.datetime(dt.year, dt.month, dt.day, 23, 59, 59)
            elif timeframe_mode == 4:
                df_str = self.startup_settings.get("date_from")
                dt_str = self.startup_settings.get("date_to")
                if df_str:
                    df = datetime.date.fromisoformat(df_str)
                    start = datetime.datetime(df.year, df.month, df.day)
                if dt_str:
                    dt = datetime.date.fromisoformat(dt_str)
                    end = datetime.datetime(dt.year, dt.month, dt.day, 23, 59, 59)
            else:
                start = self.startup_settings.get("start")
                end = self.startup_settings.get("end")

            limit = self.startup_settings.get("limit", 100)
            sort_newest = self.startup_settings.get("sort_newest", True)
            domains = self.startup_settings.get("domains", [])
            cache_filter = self.startup_settings.get("cache_filter", 2)
            all_domains = self.startup_settings.get("all_domains", False)
            if all_domains:
                domains = None
            
            if not domains and not all_domains:
                return
            from Addons.Czech_journals.utils import database
            import pandas as pd
            rows = database.fetch_articles_filtered(
                start, end, limit=limit, sort_newest=sort_newest, domains=domains, cache_filter=cache_filter
            )
            if rows:
                for r in rows:
                    r['source'] = r.get('domain', r.get('source'))
                self.log_activity(f"Startup: Exported {len(rows)} articles from DB.")
                self.process_output(pd.DataFrame(rows))

    def on_status_updated(self, source_name, color):
        self.scraper_tab.update_status(source_name, color)
        
    def refresh_all_tabs(self):
        self.scraper_tab.refresh_sources()
        self.db_tab.refresh_ui()
        if hasattr(self, 'stats_tab'):
            self.stats_tab.refresh_stats()

    def _cleanup_thread(self):
        if self._worker:
            self._worker.stop()
        if self._worker_thread and self._worker_thread.isRunning():
            self._worker_thread.quit()
            self._worker_thread.wait(2000)

    def start_scraping(self, sources_tuples, limit):
        self._cleanup_thread()
        self.progressBarInit()
        self._worker_thread = QThread()
        self._worker = MergedWorker(sources_tuples, limit, self.match_urls_from_db, getattr(self, 'fill_from_db', False))
        self._worker.moveToThread(self._worker_thread)
        self._worker_thread.started.connect(self._worker.run)
        
        self._worker.sig_log.connect(self.log_activity)
        self._worker.sig_progress.connect(self.progressBarSet)
        self._worker.sig_status.connect(self.on_status_updated)
        self._worker.sig_finished.connect(self.on_scraping_finished)
        self._worker.sig_partial_data.connect(self.process_output)
        
        self._worker_thread.start()

    def on_scraping_finished(self, finished_payload):
        if isinstance(finished_payload, tuple) and len(finished_payload) == 2:
            all_results, statuses = finished_payload
        else:
            all_results, statuses = [], finished_payload
            
        self.progressBarFinished()
        self._cleanup_thread()
        self.scraper_tab.on_finished(statuses)
        if all_results:
            self.log_activity(f"Scraping finished. Collected {len(all_results)} articles total.")
            self.process_output(all_results)
        else:
            self.log_activity("Scraping finished. No new articles.")
        self.db_tab.refresh_ui()

    def process_output(self, rows_or_df):
        if rows_or_df is None: return
        data_list = rows_or_df.to_dict('records') if hasattr(rows_or_df, "to_dict") else rows_or_df
        
        for row in data_list:
            if 'date' in row and 'date_published' not in row:
                row['date_published'] = row['date']
            if 'full_content' in row and 'body' not in row:
                row['body'] = row['full_content']
            
            from Addons.Czech_journals.utils.funcs import to_unix_timestamp
            for key in list(row.keys()):
                if key in ('date', 'date_published', 'scraped_at'):
                    row[key] = to_unix_timestamp(row[key])

        try:
            from Addons.Czech_journals.utils import funcs
            corpus = funcs.transform_to_corpus(data_list)
            if corpus is not None:
                if TRY_CORPUS and isinstance(corpus, Corpus):
                    self.Outputs.corpus.send(corpus)
                self.Outputs.data.send(corpus)
        except Exception as e:
            self.log_activity(f"Orange Output Error: {e}")
            traceback.print_exc()

    def onDeleteWidget(self):
        self._cleanup_thread()
        super().onDeleteWidget()

if __name__ == "__main__":
    from Orange.widgets.utils.widgetpreview import WidgetPreview
    WidgetPreview(OWNewsScraper).run()
