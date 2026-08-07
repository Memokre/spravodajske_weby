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
        self.lbl_details = QLabel("<b>Configuration:</b> No startup action saved.")
        self.lbl_details.setWordWrap(True)
        
        self.box.layout().addWidget(self.lbl_action)
        self.box.layout().addWidget(self.lbl_details)
        
        self.box.layout().addSpacing(20)
        
        self.btn_delete = QPushButton("DELETE STARTUP ACTION")
        self.btn_delete.setFixedHeight(40)
        self.btn_delete.setStyleSheet("font-weight: bold; background-color: #f44336; color: white; border-radius: 4px;")
        self.btn_delete.clicked.connect(self.delete_startup_action)
        self.box.layout().addWidget(self.btn_delete)
        
        self.box.layout().addSpacing(10)
        note = QLabel("<i>Note: To modify this startup action, adjust your settings in the Scraper or Database tab and press the 💾 Save button again.</i>")
        note.setWordWrap(True)
        note.setStyleSheet("color: #666;")
        self.box.layout().addWidget(note)
        
        layout.addWidget(self.box)
        self.refresh_ui()

    def refresh_ui(self):
        action = getattr(self.main, 'startup_action', "")
        settings = getattr(self.main, 'startup_settings', {})
        
        if not action:
            self.lbl_action.setText("<b>Action:</b> None")
            self.lbl_details.setText("<b>Configuration:</b> No startup action saved. The widget will wait for manual input.")
            self.btn_delete.setEnabled(False)
        elif action == "scrape":
            self.lbl_action.setText("<b>Action:</b> 🚀 Run Scraper")
            sources = ", ".join([s[1] for s in settings.get("sources", [])])
            limit = settings.get("limit", 0)
            self.lbl_details.setText(f"<b>Configuration:</b> {limit} Articles limit per source.<br><b>Sources:</b> {sources}")
            self.btn_delete.setEnabled(True)
        elif action == "export":
            self.lbl_action.setText("<b>Action:</b> 💾 Export from Database")
            limit = settings.get("limit", 0)
            doms = ", ".join(settings.get("domains", []))
            self.lbl_details.setText(f"<b>Configuration:</b> {limit} Articles limit per domain.<br><b>Domains:</b> {doms}")
            self.btn_delete.setEnabled(True)

    def delete_startup_action(self):
        self.main.startup_action = ""
        self.main.startup_settings = {}
        self.refresh_ui()
        self.main.log("Startup action deleted.")
