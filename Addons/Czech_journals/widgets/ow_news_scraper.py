import sys
import os
from AnyQt.QtCore import pyqtSignal
from Orange.widgets import gui
from Orange.widgets.widget import OWWidget, Output
from Orange.widgets.settings import Setting
from Orange.data import Table
import datetime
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
    selected_source_index = Setting(0)
    show_debug = Setting(True)
    
    sig_log = pyqtSignal(str)
    sig_progress = pyqtSignal(float)
    sig_finished = pyqtSignal(object)
    sig_partial_data = pyqtSignal(object)
    
    class Outputs:
        data = Output("Data", Table)
        if TRY_CORPUS:
            corpus = Output("Corpus", Corpus)

    def __init__(self):
        super().__init__()
        self.should_stop = False
        
        self.sig_log.connect(self.log)
        self.sig_progress.connect(self.update_progress)
        self.sig_finished.connect(self.on_scraping_finished)
        self.sig_partial_data.connect(self.process_output)

        self.tabs_widget = gui.tabWidget(self.controlArea)

        t1 = gui.createTabPage(self.tabs_widget, "Scraper")
        self.scraper_tab = ScraperTab(t1, self)
        
        t2 = gui.createTabPage(self.tabs_widget, "Database")
        self.db_tab = DatabaseTab(t2, self)
        t2.layout().addWidget(self.db_tab)
        
        t3 = gui.createTabPage(self.tabs_widget, "Logs")
        self.log_tab = LogTab(self)
        t3.layout().addWidget(self.log_tab)

    def log(self, message):
        self.log_tab.log(message)

    def update_progress(self, value):
        self.progressBarSet(value)

    def check_stop(self):
        return self.should_stop

    def clear_outputs(self):
        self.Outputs.data.send(None)
        if TRY_CORPUS:
            self.Outputs.corpus.send(None)

    def _scraping_worker(self, selected_sources, max_articles, only_new):
        try:
            results = orchestrator.run_scraper(
                source_names=selected_sources,
                log_callback=self.sig_log.emit,
                progress_callback=self.sig_progress.emit,
                stop_check_callback=self.check_stop,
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
        try:
            self.scraper_tab.on_finished()
        except:
            pass
        self.process_output(results)

    def process_output(self, rows_or_df):
        if rows_or_df is None:
            return

        # Standardize input to list of dicts
        if hasattr(rows_or_df, "to_dict"):
            data_list = rows_or_df.to_dict('records')
        else:
            data_list = rows_or_df
        
        # Ensure all datetime objects are converted to numeric timestamps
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
            else:
                self.log("Scraper Error: Failed to generate data table.")
        except Exception as e:
            self.log(f"Process Error: {e}")

if __name__ == "__main__":
    from Orange.widgets.utils.widgetpreview import WidgetPreview
    WidgetPreview(OWNewsScraper).run()