import threading
from AnyQt.QtWidgets import QWidget, QListWidget
from Orange.widgets import gui
from Addons.Czech_journals import orchestrator

class ScraperTab(QWidget):
    def __init__(self, parent_tab, main_widget):
        super().__init__()
        self.main = main_widget
        
        # Source Selection
        box_source = gui.vBox(parent_tab, "Select Source")
        self.source_list = QListWidget()
        sources = orchestrator.get_available_sources()
        for src in sources:
            self.source_list.addItem(src)
        
        # Restore selection from settings
        if sources:
            if self.main.selected_source_index < len(sources):
                self.source_list.setCurrentRow(self.main.selected_source_index)
            else:
                self.source_list.setCurrentRow(0)
        
        box_source.layout().addWidget(self.source_list)
        
        # Actions
        box_run = gui.vBox(parent_tab, "Execution")
        self.btn_fetch = gui.button(
            box_run, self, "FETCH NEW ARTICLES", callback=self.start_scraping
        )
        self.btn_fetch.setStyleSheet(
            "font-weight: bold; padding: 8px; background-color: #e1f5fe;"
        )
        
        gui.separator(box_run)
        
        self.btn_stop = gui.button(
            box_run, self, "STOP", callback=self.stop_scraping
        )
        self.btn_stop.setStyleSheet("background-color: #ffcdd2; color: red;")
        self.btn_stop.setEnabled(False)

    def start_scraping(self):
        current_row = self.source_list.currentRow()
        if current_row < 0:
            self.main.log("Error: No source selected.")
            return
            
        self.main.selected_source_index = current_row
        source_name = self.source_list.item(current_row).text()
        
        self.main.log(f"--- STARTING: {source_name} ---")
        
        self.btn_fetch.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.main.progressBarInit()
        self.main.should_stop = False
        
        # Run worker thread
        t = threading.Thread(
            target=self.main._scraping_worker, 
            args=(source_name,), 
            daemon=True
        )
        t.start()

    def stop_scraping(self):
        self.main.should_stop = True
        self.main.log("Stopping requested...")
        self.btn_stop.setEnabled(False)

    def on_finished(self):
        """Called when scraping finishes to reset UI state."""
        self.btn_fetch.setEnabled(True)
        self.btn_stop.setEnabled(False)