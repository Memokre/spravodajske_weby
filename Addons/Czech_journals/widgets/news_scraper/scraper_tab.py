import threading
from AnyQt.QtWidgets import QWidget, QListWidget, QCheckBox, QListWidgetItem, QSpinBox, QLabel, QHBoxLayout
from AnyQt.QtCore import Qt
from Orange.widgets import gui
from Addons.Czech_journals.widgets.news_scraper import orchestrator

class ScraperTab(QWidget):
    def __init__(self, parent_tab, main_widget):
        super().__init__()
        self.main = main_widget
        self.is_scraping = False
        
        # --- 1. Source Selection ---
        box_source = gui.vBox(parent_tab, "Select Sources")
        
        self.chk_all = QCheckBox("SELECT ALL")
        self.chk_all.setStyleSheet("font-weight: bold; margin-bottom: 5px;")
        self.chk_all.stateChanged.connect(self.on_all_changed)
        box_source.layout().addWidget(self.chk_all)

        self.source_list = QListWidget()
        self.source_list.itemChanged.connect(self.on_item_changed)
        
        sources = orchestrator.get_available_sources()
        for src in sources:
            item = QListWidgetItem(src)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Unchecked)
            self.source_list.addItem(item)
        
        box_source.layout().addWidget(self.source_list)

        # --- 2. Settings ---
        box_settings = gui.vBox(parent_tab, "Scraping Settings")
        
        # Limit Controls
        limit_layout = QHBoxLayout()
        limit_layout.setContentsMargins(0, 0, 0, 0)
        
        self.chk_use_limit = QCheckBox("Max Articles per Source:")
        self.chk_use_limit.setChecked(True) # Default: Limit is ON
        self.chk_use_limit.toggled.connect(self.on_limit_toggled)
        
        self.spin_limit = QSpinBox()
        self.spin_limit.setRange(1, 1000) # Reduced max range as we are sync now
        self.spin_limit.setValue(10)
        
        limit_layout.addWidget(self.chk_use_limit)
        limit_layout.addWidget(self.spin_limit)
        
        box_settings.layout().addLayout(limit_layout)
        
        # Scrape ONLY new checkbox
        self.chk_only_new = QCheckBox("Scrape ONLY new (Ignore existing in DB)")
        self.chk_only_new.setToolTip("If checked: Articles already in DB are ignored.\nIf unchecked (Default): We use DB articles first, then scrape new ones to fill the quota.")
        self.chk_only_new.setChecked(False) 
        box_settings.layout().addWidget(self.chk_only_new)
        
        # --- 3. Execution ---
        box_run = gui.vBox(parent_tab, "Execution")
        
        self.btn_toggle = gui.button(
            box_run, self, "FETCH ARTICLES", callback=self.on_toggle_click
        )
        self.update_button_style(scraping=False)
        
        self._updating = False

    def on_limit_toggled(self, checked):
        self.spin_limit.setEnabled(checked)

    def update_button_style(self, scraping):
        if scraping:
            self.btn_toggle.setText("STOP SCRAPING")
            self.btn_toggle.setStyleSheet(
                "font-weight: bold; padding: 8px; background-color: #ffcdd2; color: red;"
            )
        else:
            self.btn_toggle.setText("FETCH ARTICLES")
            self.btn_toggle.setStyleSheet(
                "font-weight: bold; padding: 8px; background-color: #e1f5fe; color: black;"
            )

    def on_toggle_click(self):
        if self.is_scraping:
            self.stop_scraping()
        else:
            self.start_scraping()

    def start_scraping(self):
        selected_sources = self.get_selected_sources()
        if not selected_sources:
            self.main.log("Error: No sources selected.")
            return
        
        # Clear previous outputs immediately
        self.main.clear_outputs()
            
        # Determine Limit
        if self.chk_use_limit.isChecked():
            limit = self.spin_limit.value()
        else:
            limit = 9999 # Effective "All" within reason
            
        only_new = self.chk_only_new.isChecked() 
            
        self.main.log(f"--- STARTING SCRAPE (Limit: {limit}, OnlyNew: {only_new}) ---")
        self.main.log(f"Sources: {', '.join(selected_sources)}")
        
        self.is_scraping = True
        self.update_button_style(scraping=True)
        
        self.main.progressBarInit()
        self.main.should_stop = False
        
        t = threading.Thread(
            target=self.main._scraping_worker, 
            args=(selected_sources, limit, only_new), 
            daemon=True
        )
        t.start()

    def stop_scraping(self):
        self.main.should_stop = True
        self.main.log("Stopping requested...")
        self.btn_toggle.setText("Stopping...")
        self.btn_toggle.setEnabled(False)

    def on_finished(self):
        self.is_scraping = False
        self.update_button_style(scraping=False)
        self.btn_toggle.setEnabled(True)

    def on_all_changed(self, state):
        if self._updating: return
        self._updating = True
        new_state = Qt.Checked if state == Qt.Checked else Qt.Unchecked
        for i in range(self.source_list.count()):
            self.source_list.item(i).setCheckState(new_state)
        self._updating = False

    def on_item_changed(self, item):
        if self._updating: return
        self._updating = True
        all_checked = True
        for i in range(self.source_list.count()):
            if self.source_list.item(i).checkState() == Qt.Unchecked:
                all_checked = False
                break
        self.chk_all.setChecked(all_checked)
        self._updating = False

    def get_selected_sources(self):
        selected = []
        for i in range(self.source_list.count()):
            item = self.source_list.item(i)
            if item.checkState() == Qt.Checked:
                selected.append(item.text())
        return selected