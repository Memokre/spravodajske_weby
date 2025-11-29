from datetime import datetime
from AnyQt.QtWidgets import QWidget, QVBoxLayout, QTextEdit
from AnyQt.QtCore import Qt
from Orange.widgets import gui

class LogTab(QWidget):
    def __init__(self, parent_tab, main_widget):
        """
        parent_tab: The widget/layout to attach this UI to.
        main_widget: Reference to the main OWNewsScraper instance (to access settings).
        """
        super().__init__()
        self.main = main_widget
        
        # UI Setup
        self.chk_show_debug = gui.checkBox(
            parent_tab, self.main, "show_debug", 
            "Enable Live Logging", callback=self.toggle_debug_view
        )
        
        self.debug_text = QTextEdit()
        self.debug_text.setReadOnly(True)
        self.debug_text.setStyleSheet(
            "font-family: Consolas; font-size: 10px; background-color: #f5f5f5;"
        )
        
        box_log = gui.vBox(parent_tab)
        box_log.layout().addWidget(self.debug_text)
        
        self.toggle_debug_view()

    def toggle_debug_view(self):
        self.debug_text.setVisible(self.main.show_debug)

    def log(self, message):
        """Appends message to the log window with timestamp."""
        if not self.main.show_debug:
            return
            
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.debug_text.append(f"[{timestamp}] {message}")
        
        # Auto-scroll
        scrollbar = self.debug_text.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())