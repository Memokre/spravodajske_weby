import sys
import os
import datetime
import threading
from AnyQt.QtCore import pyqtSignal
from Orange.widgets import gui
from Orange.widgets.widget import OWWidget, Output
from Orange.widgets.settings import Setting
from Orange.data import Table

from Addons.Czech_journals.widgets.news_scraper.scraper_tab import ScraperTab
from Addons.Czech_journals.widgets.news_scraper.db_tab import DatabaseTab
from Addons.Czech_journals.widgets.news_scraper.log_tab import LogTab
from Addons.Czech_journals.widgets.news_scraper import orchestrator
from Addons.Czech_journals import funcs

TRY_CORPUS = False
try:
    from orangecontrib.text.corpus import Corpus
    TRY_CORPUS = True
except ImportError:
    pass

class OWNewsScraper(OWWidget):
    name = "Czech News Scraper"
    description = "Scrapes news sources and saves to DB. Outputs Table and Corpus."
    icon = "icons/news_scraper.svg"
    priority = 10
    category = "Czech Journals"
    keywords = ["scraper", "news", "czech"]

    want_main_area = False
    resizing_enabled = True
    help = "widgets/news_scraper"

    # --- PERSISTENT SETTINGS ---
    selected_source_index = Setting(0)
    show_debug = Setting(True)
    match_urls_from_db = Setting(False)
    db_filter_mode = Setting(0)    
    db_export_limit = Setting(10)  
    db_sort_newest = Setting(True) 
    
    # --- THREAD SIGNALS ---
    sig_log = pyqtSignal(str)
    sig_progress = pyqtSignal(float)
    sig_finished = pyqtSignal(object)
    sig_partial_data = pyqtSignal(object)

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

        self.tabs_widget = gui.tabWidget(self.controlArea)

        # Tab 1: Scraper
        t1 = gui.createTabPage(self.tabs_widget, "Scraper")
        self.scraper_tab = ScraperTab(t1, self)
        t1.layout().addWidget(self.scraper_tab) # FIX: Add widget to the page layout
        
        # Tab 2: Database
        t2 = gui.createTabPage(self.tabs_widget, "Database")
        self.db_tab = DatabaseTab(t2, self)
        t2.layout().addWidget(self.db_tab)
        
        # Tab 3: Logs
        t3 = gui.createTabPage(self.tabs_widget, "Logs")
        self.log_tab = LogTab(self)
        t3.layout().addWidget(self.log_tab)

    def log(self, message):
        self.log_tab.log(message)

    def clear_outputs(self):
        self.Outputs.data.send(None)
        if TRY_CORPUS:
            self.Outputs.corpus.send(None)

    def start_scraping(self, selected_sources, limit):
        self.should_stop = False
        self.progressBarInit()
        self.clear_outputs()
        only_new = not self.match_urls_from_db
        self.log(f"--- STARTING SCRAPE (Limit: {limit}, MatchDB: {self.match_urls_from_db}) ---")
        
        t = threading.Thread(
            target=self._scraping_worker, 
            args=(selected_sources, limit, only_new), 
            daemon=True
        )
        t.start()

    def _scraping_worker(self, sources, max_articles, only_new):
        try:
            results = orchestrator.run_scraper(
                source_names=sources,
                log_callback=self.sig_log.emit,
                progress_callback=self.sig_progress.emit,
                stop_check_callback=lambda: self.should_stop,
                max_articles=max_articles,
                on_data_ready_callback=self.sig_partial_data.emit,
                only_new_articles=only_new
            )
            self.sig_finished.emit(results)
        except Exception as e:
            self.sig_log.emit(f"THREAD ERROR: {e}")
            self.sig_finished.emit(None)

    def on_scraping_finished(self, results):
        self.progressBarFinished()
        self.scraper_tab.on_finished()
        if results is not None:
            self.log(f"Scraping finished. Collected {len(results)} articles.")
            self.process_output(results)

    def process_output(self, rows_or_df):
        if rows_or_df is None: return
        data_list = rows_or_df.to_dict('records') if hasattr(rows_or_df, "to_dict") else rows_or_df
        for row in data_list:
            for key in list(row.keys()):
                value = row[key]
                if isinstance(value, (datetime.datetime, datetime.date)):
                    if isinstance(value, datetime.datetime):
                        row[key] = value.timestamp()
                    else:
                        row[key] = datetime.datetime.combine(value, datetime.time.min).timestamp()

        try:
            corpus = funcs.transform_to_corpus(data_list)
            if corpus:
                if TRY_CORPUS and isinstance(corpus, Corpus):
                    self.Outputs.corpus.send(corpus)
                self.Outputs.data.send(corpus)
        except Exception as e:
            self.log(f"Process Error: {e}")

if __name__ == "__main__":
    from Orange.widgets.utils.widgetpreview import WidgetPreview
    WidgetPreview(OWNewsScraper).run()