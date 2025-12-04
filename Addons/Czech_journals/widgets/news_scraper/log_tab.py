from datetime import datetime
from AnyQt.QtWidgets import QWidget, QVBoxLayout, QTextEdit
from AnyQt.QtCore import Qt
from Orange.widgets import gui

class LogTab(QWidget):
    def __init__(self, main_widget):
        """
        main_widget: Reference to the main OWNewsScraper instance (to access settings).
        """
        super().__init__()
        self.main = main_widget
        
        # LogTab is now self-managing: set its own layout
        layout = QVBoxLayout()
        self.setLayout(layout)
        
        # UI Setup
        # Attach elements to LogTab (self)
        self.chk_show_debug = gui.checkBox(
            self, self.main, "show_debug", # Parent is now self
            "Enable Live Logging", callback=self.toggle_debug_view
        )
        layout.addWidget(self.chk_show_debug)

        self.debug_text = QTextEdit()
        self.debug_text.setReadOnly(True)
        self.debug_text.setStyleSheet(
            "font-family: Consolas; font-size: 10px; background-color: #f5f5f5;"
        )
        
        # Create a container for the text box and add it to the main layout
        box_log = gui.vBox(self)
        box_log.layout().addWidget(self.debug_text)
        layout.addWidget(box_log)
        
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