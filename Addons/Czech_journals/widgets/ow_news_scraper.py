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
from Addons.Czech_journals.widgets.news_scraper.log_tab import LogTab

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

    def __init__(self, sources_tuples, limit, match_urls_from_db):
        super().__init__()
        self.sources_tuples = sources_tuples
        self.limit = limit
        self.match_urls_from_db = match_urls_from_db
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
            if stats: all_statuses.update(stats)

        if not self._is_stopped:
            self.sig_finished.emit((all_results, all_statuses))


class OWNewsScraper(OWWidget):
    name = "Czech News Scraper"
    description = "Combines hardcoded and smart news scraping. Outputs Table and Corpus."
    icon = "icons/news_scraper.svg"
    priority = 10
    category = "Czech Journals"
    keywords = ["scraper", "news", "smart", "czech"]

    want_main_area = False
    resizing_enabled = True
    help = "widgets/news_scraper"

    # --- PERSISTENT SETTINGS ---
    selected_source_index = Setting(0)
    show_debug = Setting(True)
    match_urls_from_db = Setting(True)
    log_sidebar_visible = Setting(True)
    
    # --- THREAD SIGNALS ---
    sig_log = pyqtSignal(str)
    sig_progress = pyqtSignal(float)
    sig_finished = pyqtSignal(object)
    sig_partial_data = pyqtSignal(object)
    sig_status = pyqtSignal(str, str)

    class Outputs:
        data = Output("Data", Table)
        corpus = Output("Corpus", Corpus) if TRY_CORPUS else None

    def __init__(self):
        super().__init__()
        self.should_stop = False

        self.sig_log.connect(self.log)
        self.sig_progress.connect(self.progressBarSet)
        self.sig_finished.connect(self.on_scraping_finished)
        self.sig_partial_data.connect(self.process_output)
        self.sig_status.connect(self.on_status_updated)
        
        self.controlArea.layout().setContentsMargins(5, 5, 5, 5)
        
        self.splitter = QSplitter(Qt.Horizontal)
        self.controlArea.layout().addWidget(self.splitter)
        
        self.tabs_container = QWidget()
        tabs_vbox = QVBoxLayout(self.tabs_container)
        tabs_vbox.setContentsMargins(0, 0, 0, 0)
        
        tab_header = QHBoxLayout()
        tab_header.addStretch()
        self.btn_show_logs = QPushButton("Show Logs >")
        self.btn_show_logs.setFixedSize(80, 22)
        self.btn_show_logs.setStyleSheet("background: #f5f5f5; border: 1px solid #ddd; font-size: 8pt; color: #666; border-radius: 3px;")
        self.btn_show_logs.clicked.connect(self.toggle_logs)
        tab_header.addWidget(self.btn_show_logs)
        tabs_vbox.addLayout(tab_header)
        
        self.tabs_widget = gui.tabWidget(self.tabs_container)
        tabs_vbox.addWidget(self.tabs_widget)
        
        # Tab 1: Scraper
        t1 = gui.createTabPage(self.tabs_widget, "Scraper")
        self.scraper_tab = ScraperTab(t1, self)
        t1.layout().addWidget(self.scraper_tab)
        
        # Tab 2: Database
        t2 = gui.createTabPage(self.tabs_widget, "Database")
        self.db_tab = DatabaseTab(t2, self)
        t2.layout().addWidget(self.db_tab)
        
        self.splitter.addWidget(self.tabs_container)
        
        self.log_container = QWidget()
        log_vbox = QVBoxLayout(self.log_container)
        log_vbox.setContentsMargins(5, 0, 0, 0)
        
        log_header = QHBoxLayout()
        header_lbl = QLabel("<b>ACTIVITY LOG</b>")
        header_lbl.setStyleSheet("color: #666; font-size: 9pt;")
        log_header.addWidget(header_lbl)
        log_header.addStretch()
        
        btn_close_logs = QPushButton("×")
        btn_close_logs.setFixedSize(20, 20)
        btn_close_logs.setToolTip("Hide Logs")
        btn_close_logs.setStyleSheet("border: none; color: #999; font-weight: bold; font-size: 12pt;")
        btn_close_logs.clicked.connect(self.toggle_logs)
        log_header.addWidget(btn_close_logs)
        log_vbox.addLayout(log_header)
        
        self.log_tab = LogTab(self)
        log_vbox.addWidget(self.log_tab)
        
        self.splitter.addWidget(self.log_container)

        self.splitter.setSizes([800, 200])
        self.log_container.setVisible(self.log_sidebar_visible)
        self.btn_show_logs.setVisible(not self.log_sidebar_visible)
        
        self._worker_thread = None
        self._worker = None

    def toggle_logs(self):
        self.log_sidebar_visible = not self.log_sidebar_visible
        self.log_container.setVisible(self.log_sidebar_visible)
        self.btn_show_logs.setVisible(not self.log_sidebar_visible)

    def log(self, message):
        self.log_tab.log(message)

    def on_status_updated(self, source_name, color):
        self.scraper_tab.update_status(source_name, color)
        
    def refresh_all_tabs(self):
        self.scraper_tab.refresh_sources()
        self.db_tab.refresh_ui()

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
        self._worker = MergedWorker(sources_tuples, limit, self.match_urls_from_db)
        self._worker.moveToThread(self._worker_thread)
        self._worker_thread.started.connect(self._worker.run)
        
        self._worker.sig_log.connect(self.log)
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
            self.log(f"Scraping finished. Collected {len(all_results)} articles total.")
            self.process_output(all_results)
        else:
            self.log("Scraping finished. No new articles.")
        self.db_tab.refresh_ui()

    def process_output(self, rows_or_df):
        if rows_or_df is None: return
        data_list = rows_or_df.to_dict('records') if hasattr(rows_or_df, "to_dict") else rows_or_df
        
        for row in data_list:
            if 'date' in row and 'date_published' not in row:
                row['date_published'] = row['date']
            if 'full_content' in row and 'body' not in row:
                row['body'] = row['full_content']
            
            for key in list(row.keys()):
                value = row[key]
                if isinstance(value, (datetime.datetime, datetime.date)):
                    if isinstance(value, datetime.datetime):
                        row[key] = value.timestamp()
                    else:
                        row[key] = datetime.datetime.combine(value, datetime.time.min).timestamp()

        try:
            from Addons.Czech_journals import funcs
            corpus = funcs.transform_to_corpus(data_list)
            if corpus is not None:
                if TRY_CORPUS and isinstance(corpus, Corpus):
                    self.Outputs.corpus.send(corpus)
                self.Outputs.data.send(corpus)
        except Exception as e:
            self.log(f"Orange Output Error: {e}")
            traceback.print_exc()

    def onDeleteWidget(self):
        self._cleanup_thread()
        super().onDeleteWidget()

if __name__ == "__main__":
    from Orange.widgets.utils.widgetpreview import WidgetPreview
    WidgetPreview(OWNewsScraper).run()
