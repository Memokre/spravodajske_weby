from datetime import datetime
from AnyQt.QtWidgets import QWidget, QVBoxLayout, QTextEdit
from AnyQt.QtCore import Qt
from Orange.widgets import gui

class LogTab(QWidget):
    def __init__(self, main_widget):
        """
        main_widget: Reference to the main OWSmartScraper instance (to access settings).
        """
        super().__init__()
        self.main = main_widget
        
        # LogTab is now self-managing: set its own layout
        self.main_layout = QVBoxLayout()
        self.setLayout(self.main_layout)
        
        # UI Setup
        self.chk_show_debug = gui.checkBox(
            self, self.main, "show_debug", 
            "Enable Live Logging", callback=self.toggle_debug_view
        )
        self.main_layout.addWidget(self.chk_show_debug)

        self.debug_text = QTextEdit()
        self.debug_text.setReadOnly(True)
        self.debug_text.setStyleSheet(
            "font-family: Consolas; font-size: 10px; background-color: #f5f5f5;"
        )
        
        box_log = gui.vBox(self)
        box_log.layout().addWidget(self.debug_text)
        self.main_layout.addWidget(box_log)
        
        self.toggle_debug_view()

    def toggle_debug_view(self):
        self.debug_text.setVisible(self.main.show_debug)

    def log(self, message):
        """Appends message to the log window with timestamp."""
        if not self.main.show_debug:
            return
            
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.debug_text.append(f"<b>[{timestamp}]</b> {message}")
        
        # Auto-scroll and force refresh
        self.debug_text.ensureCursorVisible()
        scrollbar = self.debug_text.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())
        self.debug_text.viewport().update()
