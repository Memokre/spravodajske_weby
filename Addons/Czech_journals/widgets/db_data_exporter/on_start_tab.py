from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QLabel, QPushButton, QMessageBox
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
        layout.setSpacing(12)
        self.setLayout(layout)

        self.box = gui.widgetBox(self, "Startup Action Summary")
        self.lbl_start_action = QLabel("<b>Action:</b> None")
        self.lbl_start_action.setStyleSheet("font-size: 13px;")
        self.lbl_start_timeframe = QLabel("")
        self.lbl_start_timeframe.setWordWrap(True)
        self.lbl_start_details = QLabel("<b>Configuration:</b> No startup action saved.")
        self.lbl_start_details.setWordWrap(True)
        self.lbl_start_domains = QLabel("")
        self.lbl_start_domains.setWordWrap(True)

        self.box.layout().addWidget(self.lbl_start_action)
        self.box.layout().addWidget(self.lbl_start_timeframe)
        self.box.layout().addWidget(self.lbl_start_details)
        self.box.layout().addWidget(self.lbl_start_domains)
        self.box.layout().addSpacing(20)

        self.btn_delete_startup = QPushButton("DELETE STARTUP ACTION")
        self.btn_delete_startup.setFixedHeight(40)
        self.btn_delete_startup.setStyleSheet("QPushButton { font-weight: bold; background-color: #f44336; color: white; border-radius: 4px; } QPushButton:hover { background-color: #d32f2f; }")
        self.btn_delete_startup.clicked.connect(self.delete_startup_action)
        self.box.layout().addWidget(self.btn_delete_startup)

        layout.addWidget(self.box)
        self.refresh_ui()

    def refresh_ui(self):
        enabled = getattr(self.main, 'startup_export', False)
        settings = getattr(self.main, 'startup_settings', {})

        if not enabled or not settings:
            self.lbl_start_action.setText("<b>Action:</b> None")
            self.lbl_start_timeframe.setVisible(False)
            self.lbl_start_details.setText("<b>Configuration:</b> No startup action saved. Widget will wait for manual input.")
            self.lbl_start_domains.setVisible(False)
            self.btn_delete_startup.setEnabled(False)
            return

        self.lbl_start_action.setText("<b>Action:</b> 💾 Auto-Export from Database")

        timeframe = settings.get("timeframe_desc", "")
        if not timeframe:
            if settings.get("last_n_days"):
                timeframe = f"Last {settings.get('last_n_days')} Days"
            elif settings.get("start") or settings.get("end"):
                s = settings.get("start")
                e = settings.get("end")
                s_str = s.strftime("%Y-%m-%d") if hasattr(s, 'strftime') else str(s) if s else "Beginning"
                e_str = e.strftime("%Y-%m-%d") if hasattr(e, 'strftime') else str(e) if e else "Now"
                timeframe = f"{s_str} to {e_str}"
            else:
                timeframe = "All Data"
        self.lbl_start_timeframe.setText(f"<b>Timeframe:</b> <span style='font-size: 13px; font-weight: bold; color: #1565C0;'>📅 {timeframe}</span>")
        self.lbl_start_timeframe.setVisible(True)

        limit = settings.get("limit", 100)
        sort_str = "Newest First" if settings.get("sort_newest", True) else "Oldest First"
        cache_mode = settings.get("cache_filter", 2)
        cache_str = "All" if cache_mode == 2 else ("Cached Only" if cache_mode == 0 else "Uncached Only")
        self.lbl_start_details.setText(f"<b>Configuration:</b> {limit} articles limit per domain | Sort: {sort_str} | Cache: {cache_str}")

        all_doms = settings.get("all_domains", False)
        doms_list = settings.get("domains", [])
        if all_doms:
            self.lbl_start_domains.setText(f"<b>Domains:</b> <b>All Sources</b> ({len(doms_list)} selected)")
        else:
            self.lbl_start_domains.setText(f"<b>Domains:</b> {', '.join(doms_list)}")
        self.lbl_start_domains.setVisible(True)
        self.btn_delete_startup.setEnabled(True)

    def delete_startup_action(self):
        confirm = QMessageBox.question(
            self, "Confirm Delete",
            "Do you want to proceed?\n\nAre you sure you want to delete the saved startup action?",
            QMessageBox.Yes | QMessageBox.No
        )
        if confirm == QMessageBox.Yes:
            self.main.startup_export = False
            self.main.startup_settings = {}
            self.refresh_ui()
            self.main.log_activity("Startup action deleted.")
