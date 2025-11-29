import pandas as pd
from AnyQt.QtCore import pyqtSignal
from Orange.widgets import gui
from Orange.widgets.widget import OWWidget, Output
from Orange.widgets.settings import Setting
from Orange.data import Table

from Addons.Czech_journals import orchestrator
from Addons.Czech_journals import funcs

# Try importing Corpus for Text Mining
TRY_CORPUS = False
try:
    from orangecontrib.text.corpus import Corpus
    TRY_CORPUS = True
except ImportError:
    pass

class OWNewsScraper(OWWidget):
    name = "Czech News Scraper"
    description = "Scrapes news sources and saves to DB. Outputs Table and Corpus."
    icon = "icons/scraper.svg"
    priority = 10
    
    want_main_area = False
    resizing_enabled = True
    
    selected_source_index = Setting(0)
    show_debug = Setting(True)
    
    sig_log = pyqtSignal(str)
    sig_progress = pyqtSignal(float)
    sig_finished = pyqtSignal(object)
    
    class Outputs:
        data = Output("Data", Table)
        if TRY_CORPUS:
            corpus = Output("Corpus", Corpus)

    def __init__(self):
        super().__init__()
        
        self.should_stop = False
        
        # Import sub-modules
        from .scraper_tab import ScraperTab
        from .db_tab import DatabaseTab
        from .log_tab import LogTab
        
        self.sig_log.connect(self.log)
        self.sig_progress.connect(self.update_progress)
        self.sig_finished.connect(self.on_scraping_finished)

        self.tabs_widget = gui.tabWidget(self.controlArea)

        t1 = gui.createTabPage(self.tabs_widget, "Scraper")
        self.scraper_tab = ScraperTab(t1, self)
        
        t2 = gui.createTabPage(self.tabs_widget, "Database")
        self.db_tab = DatabaseTab(t2, self)
        t2.layout().addWidget(self.db_tab)
        
        t3 = gui.createTabPage(self.tabs_widget, "Logs")
        self.log_tab = LogTab(t3, self)

        self.log(f"[Info] Text Add-on detected: {TRY_CORPUS}")

    def log(self, message):
        self.log_tab.log(message)

    def update_progress(self, value):
        self.progressBarSet(value)

    def check_stop(self):
        return self.should_stop

    def _scraping_worker(self, source_name):
        try:
            results = orchestrator.run_scraper(
                source_name=source_name,
                log_callback=self.sig_log.emit,
                progress_callback=self.sig_progress.emit,
                stop_check_callback=self.check_stop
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
        """
        Takes raw list of dicts (from DB/Scraper) or DataFrame and sends to outputs.
        """
        # [FIX] Safer empty check that handles both Lists and DataFrames
        is_empty = False
        if rows_or_df is None:
            is_empty = True
        elif isinstance(rows_or_df, pd.DataFrame):
            if rows_or_df.empty:
                is_empty = True
        elif isinstance(rows_or_df, list):
            if not rows_or_df:
                is_empty = True

        if is_empty:
            self.log("No data to output.")
            self.Outputs.data.send(None)
            if TRY_CORPUS:
                self.Outputs.corpus.send(None)
            return

        # Ensure we have a list of dicts
        data_list = []
        if isinstance(rows_or_df, pd.DataFrame):
            data_list = rows_or_df.to_dict('records')
        else:
            data_list = rows_or_df

        self.log(f"Processing {len(data_list)} items...")

        try:
            # Use the new robust transformer in funcs.py
            corpus = funcs.transform_to_corpus(data_list)
            
            if corpus:
                if TRY_CORPUS:
                    self.Outputs.corpus.send(corpus)
                    self.log(f"Sent Corpus with {len(corpus)} docs.")
                
                # Send as Table (Corpus inherits from Table, so this works)
                self.Outputs.data.send(corpus)
                self.log("Sent Table data.")
            else:
                self.log("Error: Corpus creation failed.")
                
        except Exception as e:
            self.log(f"CRITICAL ERROR in process_output: {e}")
            import traceback
            traceback.print_exc()

if __name__ == "__main__":
    from Orange.widgets.utils.widgetpreview import WidgetPreview
    WidgetPreview(OWNewsScraper).run()