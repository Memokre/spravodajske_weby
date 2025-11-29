import pandas as pd
import threading
from datetime import datetime

from AnyQt.QtWidgets import (
    QApplication, QGridLayout, QVBoxLayout, 
    QGroupBox, QPushButton, QTextEdit, QLabel, QDateEdit, 
    QCheckBox, QListWidget, QWidget
)
from AnyQt.QtCore import QDate, Qt, pyqtSignal, QObject

from Orange.widgets.widget import OWWidget, Output
from Orange.data import Table
from Orange.data.pandas_compat import table_from_frame

from Addons.Czech_journals import orchestrator

class OWNewsScraper(OWWidget):
    name = "Czech News Scraper"
    description = "Scrapes news sources and saves to DB"
    icon = "icons/scraper.svg"
    priority = 10
    
    # --- SIGNALS ---
    # Signals must be defined at the class level
    sig_log = pyqtSignal(str)
    sig_progress = pyqtSignal(float)
    sig_finished = pyqtSignal(object) # Carries the result list
    
    class Outputs:
        data = Output("Data", Table)

    def __init__(self):
        super().__init__()
        
        self.should_stop = False
        
        # Connect Signals to GUI methods
        self.sig_log.connect(self.log)
        self.sig_progress.connect(self.update_progress)
        self.sig_finished.connect(self.on_scraping_finished)

        # --- UI LAYOUT ---
        self.main_container = QWidget()
        self.controlArea.layout().addWidget(self.main_container)

        layout = QGridLayout()
        layout.setSpacing(10)
        self.main_container.setLayout(layout)

        # 1. TOP LEFT: Web Sources
        source_box = QGroupBox("Web Sources")
        source_layout = QVBoxLayout()
        self.source_list = QListWidget()
        
        sources = orchestrator.get_available_sources()
        for src in sources:
            self.source_list.addItem(src)
        
        if sources:
            self.source_list.setCurrentRow(0)

        source_layout.addWidget(self.source_list)
        source_box.setLayout(source_layout)
        layout.addWidget(source_box, 0, 0)

        # 2. TOP RIGHT: Debug
        debug_box = QGroupBox("Debug Log")
        debug_layout = QVBoxLayout()
        
        self.chk_show_debug = QCheckBox("Show Live Log")
        self.chk_show_debug.setChecked(True)
        self.chk_show_debug.stateChanged.connect(self.toggle_debug_view)
        
        self.debug_text = QTextEdit()
        self.debug_text.setReadOnly(True)
        self.debug_text.setStyleSheet("font-family: Consolas, Monospace; font-size: 10px; background-color: #f0f0f0;")
        
        debug_layout.addWidget(self.chk_show_debug)
        debug_layout.addWidget(self.debug_text)
        debug_box.setLayout(debug_layout)
        layout.addWidget(debug_box, 0, 1)

        # 3. BOTTOM LEFT: Filter / Database
        filter_box = QGroupBox("Database Export")
        filter_layout = QGridLayout()
        
        self.date_from = QDateEdit()
        self.date_from.setDisplayFormat("yyyy-MM-dd")
        self.date_from.setDate(QDate.currentDate().addMonths(-1)) 
        
        self.date_to = QDateEdit()
        self.date_to.setDisplayFormat("yyyy-MM-dd")
        self.date_to.setDate(QDate.currentDate())
        
        filter_layout.addWidget(QLabel("FROM:"), 0, 0)
        filter_layout.addWidget(self.date_from, 0, 1)
        filter_layout.addWidget(QLabel("TO:"), 0, 2)
        filter_layout.addWidget(self.date_to, 0, 3)
        
        filter_box.setLayout(filter_layout)
        layout.addWidget(filter_box, 1, 0)

        # 4. BOTTOM RIGHT: Actions
        actions_box = QGroupBox("Actions")
        actions_layout = QVBoxLayout()
        
        self.btn_fetch = QPushButton("FETCH NEW ARTICLES")
        self.btn_fetch.setStyleSheet("font-weight: bold; padding: 5px;")
        self.btn_fetch.clicked.connect(self.start_scraping)
        
        self.btn_load = QPushButton("LOAD DB & OUTPUT")
        self.btn_load.clicked.connect(self.load_from_db)
        
        actions_layout.addWidget(self.btn_fetch)
        actions_layout.addWidget(self.btn_load)
        actions_box.setLayout(actions_layout)
        layout.addWidget(actions_box, 1, 1)
        
        layout.setColumnStretch(1, 2)
        layout.setRowStretch(0, 2)

    # --- HELPERS ---
    def toggle_debug_view(self, state):
        self.debug_text.setVisible(state == Qt.Checked)

    def log(self, message):
        """Called via signal from background thread."""
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.debug_text.append(f"[{timestamp}] {message}")
        scrollbar = self.debug_text.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def update_progress(self, value):
        """Called via signal from background thread."""
        self.progressBarSet(value)

    def check_stop(self):
        """Thread-safe check for stop flag."""
        return self.should_stop

    # --- ACTIONS ---
    def start_scraping(self):
        current_item = self.source_list.currentItem()
        if not current_item:
            self.log("Error: No source selected.")
            return

        source_name = current_item.text()
        self.log(f"--- STARTING (Threaded): {source_name} ---")
        
        self.btn_fetch.setEnabled(False)
        self.progressBarInit()
        self.should_stop = False
        
        # Launch the Worker Thread
        # We pass the SIGNAL emitters, not the functions themselves
        t = threading.Thread(
            target=self._scraping_worker, 
            args=(source_name,), 
            daemon=True
        )
        t.start()

    def _scraping_worker(self, source_name):
        """Runs in background thread. No GUI access allowed here except via signals."""
        try:
            results = orchestrator.run_scraper(
                source_name=source_name,
                log_callback=self.sig_log.emit,         # Send signal instead of direct call
                progress_callback=self.sig_progress.emit,
                stop_check_callback=self.check_stop
            )
            self.sig_finished.emit(results)
        except Exception as e:
            self.sig_log.emit(f"THREAD ERROR: {e}")
            self.sig_finished.emit(None)

    def on_scraping_finished(self, results):
        """Called back on Main Thread when scraper finishes."""
        self.progressBarFinished()
        self.btn_fetch.setEnabled(True)
        
        if results:
            self.log(f"Thread finished. Sending {len(results)} items to output.")
            df = pd.DataFrame(results)
            if 'id' in df.columns:
                df = df.drop(columns=['id'])
            orange_table = table_from_frame(df)
            self.Outputs.data.send(orange_table)
        else:
            self.log("Thread finished. No data.")
            self.Outputs.data.send(None)

    def load_from_db(self):
        """Fetches data from SQLite based on date filters."""
        q_start = self.date_from.date()
        q_end = self.date_to.date()
        dt_start = datetime(q_start.year(), q_start.month(), q_start.day())
        dt_end = datetime(q_end.year(), q_end.month(), q_end.day())
        
        self.log(f"Fetching from DB: {q_start.toString()} to {q_end.toString()}")
        try:
            rows = orchestrator.fetch_stored_data(dt_start, dt_end)
            if rows:
                self.log(f"Loaded {len(rows)} articles from DB.")
                df = pd.DataFrame(rows)
                if 'id' in df.columns:
                    df = df.drop(columns=['id'])
                orange_table = table_from_frame(df)
                self.Outputs.data.send(orange_table)
            else:
                self.log("No articles found in that date range.")
                self.Outputs.data.send(None)
        except Exception as e:
            self.log(f"DB Error: {e}")

if __name__ == "__main__":
    from Orange.widgets.utils.widgetpreview import WidgetPreview
    WidgetPreview(OWNewsScraper).run()