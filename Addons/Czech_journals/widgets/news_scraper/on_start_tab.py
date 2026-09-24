from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton
)
from AnyQt.QtCore import Qt
from Orange.widgets import gui

class OnStartTab(QWidget):
    def __init__(self, parent_tab, main_widget):
        super().__init__(parent_tab)
        self.main = main_widget
        
        layout = QVBoxLayout()
        layout.setAlignment(Qt.AlignTop)
        layout.setContentsMargins(15, 15, 15, 15)
        self.setLayout(layout)
        
        self.box = gui.widgetBox(self, "Startup Action Summary")
        self.lbl_action = QLabel("<b>Action:</b> None")
        self.lbl_action.setStyleSheet("font-size: 13px;")
        self.lbl_timeframe = QLabel("")
        self.lbl_timeframe.setWordWrap(True)
        self.lbl_details = QLabel("<b>Configuration:</b> No startup action saved.")
        self.lbl_details.setWordWrap(True)
        self.lbl_domains = QLabel("")
        self.lbl_domains.setWordWrap(True)
        
        self.box.layout().addWidget(self.lbl_action)
        self.box.layout().addWidget(self.lbl_timeframe)
        self.box.layout().addWidget(self.lbl_details)
        self.box.layout().addWidget(self.lbl_domains)
        
        self.box.layout().addSpacing(20)
        
        self.btn_delete = QPushButton("DELETE STARTUP ACTION")
        self.btn_delete.setFixedHeight(40)
        self.btn_delete.setStyleSheet("QPushButton { font-weight: bold; background-color: #f44336; color: white; border-radius: 4px; } QPushButton:hover { background-color: #d32f2f; }")
        self.btn_delete.clicked.connect(self.delete_startup_action)
        self.box.layout().addWidget(self.btn_delete)
        
        self.box.layout().addSpacing(10)
        
        layout.addWidget(self.box)
        self.refresh_ui()

    def refresh_ui(self):
        action = getattr(self.main, 'startup_action', "")
        settings = getattr(self.main, 'startup_settings', {})
        
        if not action:
            self.lbl_action.setText("<b>Action:</b> None")
            self.lbl_timeframe.setVisible(False)
            self.lbl_details.setText("<b>Configuration:</b> No startup action saved. The widget will wait for manual input.")
            self.lbl_domains.setVisible(False)
            self.btn_delete.setEnabled(False)
        elif action == "scrape":
            self.lbl_action.setText("<b>Action:</b> 🚀 Run Scraper")
            self.lbl_timeframe.setVisible(False)
            sources = ", ".join([s[1] for s in settings.get("sources", [])])
            limit = settings.get("limit", 0)
            limit_mode = settings.get("limit_mode", getattr(self.main, "scraper_articles_limit_mode", 1))
            limit_mode_str = "per category" if limit_mode == 1 else "total"
            self.lbl_details.setText(f"<b>Configuration:</b> {limit} articles limit ({limit_mode_str}).")
            self.lbl_domains.setText(f"<b>Sources:</b> {sources}")
            self.lbl_domains.setVisible(True)
            self.btn_delete.setEnabled(True)
        elif action == "export":
            self.lbl_action.setText("<b>Action:</b> 💾 Export from Database")
            timeframe = settings.get("timeframe_desc", "")
            if not timeframe:
                if settings.get("last_n_days"):
                    timeframe = f"Last {settings.get('last_n_days')} Days"
                elif settings.get("start") or settings.get("end"):
                    s = settings.get("start")
                    e = settings.get("end")
                    s_str = s.strftime("%Y-%m-%d") if s else "Beginning"
                    e_str = e.strftime("%Y-%m-%d") if e else "Now"
                    timeframe = f"{s_str} to {e_str}"
                else:
                    timeframe = "All Data"
            self.lbl_timeframe.setText(f"<b>Timeframe:</b> <span style='font-size: 13px; font-weight: bold; color: #1565C0;'>📅 {timeframe}</span>")
            self.lbl_timeframe.setVisible(True)

            limit = settings.get("limit", 100)
            sort_str = "Newest First" if settings.get("sort_newest", True) else "Oldest First"
            cache_mode = settings.get("cache_filter", 2)
            cache_str = "All" if cache_mode == 2 else ("Cached Only" if cache_mode == 0 else "Uncached Only")
            limit_mode_str = "per category" if settings.get("limit_mode", 1) == 1 else "total"
            self.lbl_details.setText(f"<b>Configuration:</b> {limit} articles limit ({limit_mode_str}) | Sort: {sort_str} | Cache: {cache_str}")
            
            all_doms = settings.get("all_domains", False)
            doms_list = settings.get("domains", [])
            if all_doms:
                self.lbl_domains.setText(f"<b>Domains:</b> <b>All Sources</b> ({len(doms_list)} selected)")
            else:
                doms_str = ", ".join(doms_list)
                self.lbl_domains.setText(f"<b>Domains:</b> {doms_str}")
            self.lbl_domains.setVisible(True)
            self.btn_delete.setEnabled(True)

    def delete_startup_action(self):
        self.main.startup_action = ""
        self.main.startup_settings = {}
        self.refresh_ui()
        self.main.log_activity("Startup action deleted.")
