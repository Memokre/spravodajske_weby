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

from Addons.Czech_journals.utils.signals import Corpus, HAS_CORPUS

from Addons.Czech_journals.widgets.news_scraper.scraper_tab import ScraperTab
from Addons.Czech_journals.widgets.news_scraper.db_tab import DatabaseTab
from Addons.Czech_journals.widgets.core_ui import CzechJournalsBaseWidget
from Addons.Czech_journals.widgets.news_scraper.on_start_tab import OnStartTab
from Addons.Czech_journals.widgets.news_scraper.stats_tab import StatsTab
from Addons.Czech_journals.widgets.news_scraper.worker import MergedWorker
from Addons.Czech_journals.widgets.news_scraper.startup_executor import execute_startup_action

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
    only_new_articles = Setting(False, schema_only=True)
    fill_from_db = Setting(False, schema_only=True)
    startup_action = Setting("", schema_only=True)
    startup_settings = Setting({}, schema_only=True)
    
    # Scraper Tab Settings
    scraper_article_limit = Setting(10, schema_only=True)
    scraper_articles_limit_mode = Setting(1, schema_only=True)
    scraper_selected_sources = Setting([], schema_only=True)
    is_multi = Setting(True, schema_only=True)
    num_threads = Setting(4, schema_only=True)

    # DB Tab Settings
    db_timeframe_mode = Setting(0, schema_only=True)
    db_spin_year = Setting(datetime.datetime.now().year, schema_only=True)
    db_combo_month = Setting(datetime.datetime.now().month - 1, schema_only=True)
    db_date_newer = Setting("", schema_only=True)
    db_date_older = Setting("", schema_only=True)
    db_date_from = Setting("", schema_only=True)
    db_date_to = Setting("", schema_only=True)
    db_limit = Setting(10, schema_only=True)
    db_articles_limit_mode = Setting(1, schema_only=True)
    db_sort_newest = Setting(True, schema_only=True)
    db_cache_filter = Setting(2, schema_only=True)
    db_selected_domains = Setting([], schema_only=True)
    db_last_n_days = Setting(7, schema_only=True)
    freeze_outputs = Setting(False, schema_only=True)
    frozen_snapshot_id = Setting("", schema_only=True)
    
    # --- THREAD SIGNALS ---
    sig_log = pyqtSignal(str)
    sig_progress = pyqtSignal(float)
    sig_finished = pyqtSignal(object)
    sig_partial_data = pyqtSignal(object)
    sig_status = pyqtSignal(str, str)

    class Outputs:
        corpus = Output("Corpus", Corpus, default=True)
        data = Output("Data", Table)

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
            self.scraper_tab.show_db_error()
            if "SchemaMigrationError" in str(e.__class__) or "Failed to migrate" in str(e):
                self.log_activity(f"<b><font color='red'>CRITICAL DB ERROR: {e}</font></b>")
            else:
                self.log_activity(f"<b><font color='red'>DB INIT ERROR: {e}</font></b>")
        
        self._worker_thread = None
        self._worker = None
        self._last_emitted_corpus = None

        from Addons.Czech_journals.utils import funcs
        funcs.style_freeze_button(
            self.db_tab.btn_freeze,
            self.freeze_outputs,
            export_btn=self.db_tab.btn_load,
        )

        # Execute startup action if configured
        from AnyQt.QtCore import QTimer
        if self.freeze_outputs and self.frozen_snapshot_id:
            QTimer.singleShot(300, self._restore_frozen_outputs)
        QTimer.singleShot(400, self._preload_db_tabs)
        QTimer.singleShot(1000, self.execute_startup_action)

    def _preload_db_tabs(self):
        if not getattr(self.db_tab, "loaded", False):
            self.db_tab.refresh_ui()
        if not getattr(self.stats_tab, "loaded", False):
            self.stats_tab.refresh_stats()

    def on_tab_changed(self, index):
        if index == 1:
            if not getattr(self.db_tab, "loaded", False):
                self.db_tab.refresh_ui()
        elif index == 3:
            if not self.stats_tab.loaded:
                self.stats_tab.refresh_stats()

    def switch_to_startup_tab(self):
        self.on_start_tab.refresh_ui()
        self.tabs_widget.setCurrentIndex(2)

    def on_freeze_toggled(self, checked):
        from Addons.Czech_journals.utils import funcs
        funcs.handle_freeze_toggle(
            self,
            checked,
            self.db_tab.btn_freeze,
            self.db_tab.btn_load,
        )

    def _restore_frozen_outputs(self):
        from Addons.Czech_journals.utils import funcs
        funcs.restore_frozen_outputs(self, Corpus if HAS_CORPUS else None)

    def execute_startup_action(self):
        execute_startup_action(self)

    def on_status_updated(self, source_name, color):
        self.scraper_tab.update_status(source_name, color)
        
    def refresh_all_tabs(self):
        self.scraper_tab.refresh_sources()
        self.db_tab.refresh_ui()
        if hasattr(self, 'stats_tab'):
            self.stats_tab.refresh_stats()

    def log(self, message):
        self.log_activity(message)

    def stop_scraping(self):
        self.should_stop = True
        if self._worker:
            self._worker.stop()

    def _cleanup_thread(self):
        if self._worker:
            self._worker.stop()
        if self._worker_thread and self._worker_thread.isRunning():
            self._worker_thread.quit()
            self._worker_thread.wait(2000)

    def start_scraping(self, sources_tuples, limit, limit_mode=None, only_new_articles=None, fill_from_db=None, max_workers=None):
        if limit_mode is None:
            limit_mode = getattr(self, 'scraper_articles_limit_mode', 1)
        if only_new_articles is None:
            only_new_articles = getattr(self, 'only_new_articles', False)
        if fill_from_db is None:
            fill_from_db = getattr(self, 'fill_from_db', False)
        if max_workers is None:
            max_workers = self.num_threads if self.is_multi else 1
        self._cleanup_thread()
        self.progressBarInit()
        self._worker_thread = QThread()
        self._worker = MergedWorker(
            sources_tuples,
            limit,
            only_new_articles,
            fill_from_db,
            limit_mode=limit_mode,
            max_workers=max_workers,
        )
        self._worker.moveToThread(self._worker_thread)
        self._worker_thread.started.connect(self._worker.run)
        
        self._worker.sig_log.connect(self.log_activity)
        self._worker.sig_progress.connect(self.progressBarSet)
        self._worker.sig_status.connect(self.on_status_updated)
        self._worker.sig_finished.connect(self.on_scraping_finished)
        self._worker.sig_partial_data.connect(self.process_output)
        self._worker.sig_error.connect(self.on_scraping_error)
        
        self._worker_thread.start()

    def on_scraping_error(self, err_msg):
        self.progressBarFinished()
        self.log_activity(f"<b><font color='red'>SCRAPING ERROR: {err_msg}</font></b>")
        if not getattr(self, "freeze_outputs", False):
            self._last_emitted_corpus = None
            self._clear_outputs()
        self.Error.worker_failed(f"Scraping failed: {err_msg}")

    def on_scraping_finished(self, finished_payload):
        if isinstance(finished_payload, tuple) and len(finished_payload) == 2:
            all_results, statuses = finished_payload
        else:
            all_results, statuses = [], finished_payload
            
        self.progressBarFinished()
        self._cleanup_thread()
        self.scraper_tab.on_finished(statuses)
        if all_results:
            self.Warning.empty_corpus.clear()
            self.log_activity(f"Scraping finished. Collected {len(all_results)} articles total.")
            self.process_output(all_results)
        else:
            self.log_activity("Scraping finished. No new articles.")
            if not getattr(self, "freeze_outputs", False):
                self.Warning.empty_corpus()
                self._last_emitted_corpus = None
                self._clear_outputs()
        self.db_tab.refresh_ui()

    def process_output(self, rows_or_df):
        if getattr(self, "freeze_outputs", False):
            self.Information.info("Outputs are frozen — skipping update.")
            self.log_activity("Outputs are frozen — skipping update.")
            return
        self.Information.info.clear()
        self.Error.worker_failed.clear()
        if rows_or_df is None:
            self._last_emitted_corpus = None
            self._clear_outputs()
            return
        data_list = rows_or_df.to_dict('records') if hasattr(rows_or_df, "to_dict") else rows_or_df
        if not data_list:
            self.Warning.empty_corpus()
            self._last_emitted_corpus = None
            self._clear_outputs()
            return
        self.Warning.empty_corpus.clear()
        
        for row in data_list:
            if not row.get('date_published'):
                row['date_published'] = row.get('date') or row.get('scraped_at') or row.get('created') or ''
            
            from Addons.Czech_journals.utils.funcs import to_unix_timestamp
            for key in list(row.keys()):
                if key in ('date', 'date_published', 'scraped_at'):
                    row[key] = to_unix_timestamp(row[key])

        try:
            from Addons.Czech_journals.utils import funcs
            corpus = funcs.transform_to_corpus(data_list)
            if corpus is not None:
                self._last_emitted_corpus = corpus
                if HAS_CORPUS and isinstance(corpus, Corpus):
                    self.Outputs.corpus.send(corpus)
                self.Outputs.data.send(corpus)
            else:
                self._last_emitted_corpus = None
                self._clear_outputs()
        except Exception as e:
            self._last_emitted_corpus = None
            self._clear_outputs()
            self.Error.worker_failed(f"Output transform failed: {e}")
            self.log_activity(f"Orange Output Error: {e}")
            traceback.print_exc()

    def onDeleteWidget(self):
        self._cleanup_thread()
        self.stop_worker("_startup_worker")
        if hasattr(self, "db_tab") and self.db_tab:
            if hasattr(self.db_tab, "stop_workers"):
                self.db_tab.stop_workers()
        super().onDeleteWidget()

if __name__ == "__main__":
    from Orange.widgets.utils.widgetpreview import WidgetPreview
    WidgetPreview(OWNewsScraper).run()
