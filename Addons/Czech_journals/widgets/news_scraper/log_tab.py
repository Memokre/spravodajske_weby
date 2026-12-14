from datetime import datetime
import html
from AnyQt.QtWidgets import QWidget, QVBoxLayout, QTextEdit
from AnyQt.QtCore import Qt
from Orange.widgets import gui
from Addons.Czech_journals.widgets.common.style import P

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
        self.debug_text = QTextEdit()
        self.debug_text.setReadOnly(True)
        self.debug_text.document().setMaximumBlockCount(2000)
        self.debug_text.setStyleSheet(
            f"background-color: {P.SLATE_100}; color: {P.SLATE_800}; font-family: monospace;"
        )
        
        box_log = gui.vBox(self)
        box_log.layout().addWidget(self.debug_text)
        self.main_layout.addWidget(box_log)

    def log(self, message):
        """Appends message to the log window with timestamp."""

        timestamp = datetime.now().strftime("%H:%M:%S")
        self.debug_text.append(f"<b>[{timestamp}]</b> {html.escape(str(message))}")
        
        # Auto-scroll and force refresh
        self.debug_text.ensureCursorVisible()
        scrollbar = self.debug_text.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())
        self.debug_text.viewport().update()