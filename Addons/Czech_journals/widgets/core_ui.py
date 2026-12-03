import datetime
from AnyQt.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QTextEdit, QPushButton, QLabel
from AnyQt.QtCore import Qt, pyqtSignal
from Orange.widgets.widget import OWWidget

class CzechJournalsBaseWidget(OWWidget, openclass=True):
    """
    A unified base widget for Czech Journals addons.
    Automatically sets up a two-panel layout:
    - Left side: For control widgets (inputs, dropdowns, checkboxes).
    - Right side: A standardized Activity Log.
    """
    want_main_area = False
    
    # Signal to safely update UI from background threads
    _log_signal = pyqtSignal(str)

    def __init__(self):
        super().__init__()

        mb = self.menuBar()
        if mb is not None:
            mb.setVisible(False)

        self._log_signal.connect(self._append_log_text)

        # --- Base Layout Configuration ---
        # Clear default layout padding if any
        self.controlArea.layout().setContentsMargins(8, 8, 8, 8)
        
        # Create a horizontal splitter layout
        self.main_h_layout = QHBoxLayout()
        self.controlArea.layout().addLayout(self.main_h_layout)

        # 1. Left Panel (Controls)
        self.controls_panel = QWidget()
        self.controls_layout = QVBoxLayout()
        self.controls_layout.setContentsMargins(0, 0, 8, 0)
        self.controls_panel.setLayout(self.controls_layout)
        
        # 2. Right Panel (Activity Log)
        self.log_panel = QWidget()
        self.log_layout = QVBoxLayout()
        self.log_layout.setContentsMargins(8, 0, 0, 0)
        self.log_panel.setLayout(self.log_layout)

        self.main_h_layout.addWidget(self.controls_panel, stretch=1)
        self.main_h_layout.addWidget(self.log_panel, stretch=1)

        # --- Setup Activity Log ---
        log_title = QLabel("<b>ACTIVITY LOG</b>")
        self.log_layout.addWidget(log_title)

        self.activity_log_box = QTextEdit()
        self.activity_log_box.setReadOnly(True)
        self.activity_log_box.setStyleSheet("background-color: #f8f9fa; color: #333; font-family: monospace;")
        self.log_layout.addWidget(self.activity_log_box)

    def log_activity(self, message: str):
        """Safely append a timestamped message to the Activity Log from any thread."""
        timestamp = datetime.datetime.now().strftime("%H:%M:%S")
        formatted_message = f"[{timestamp}] {message}"
        self._log_signal.emit(formatted_message)

    def _append_log_text(self, text: str):
        """Internal slot to update the QTextEdit."""
        self.activity_log_box.append(text)
        # Scroll to bottom
        scrollbar = self.activity_log_box.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def build_action_button(self, text: str, color_hex: str = "#FF9800") -> QPushButton:
        """
        Creates a prominent, styled action button (like 'Start Scraping' or 'Apply Filter').
        Usage: btn = self.build_action_button("START")
               btn.clicked.connect(...)
               self.controls_layout.addWidget(btn)
        """
        btn = QPushButton(text)
        style = f"""
            QPushButton {{
                background-color: {color_hex};
                color: white;
                font-weight: bold;
                padding: 10px;
                border: none;
                border-radius: 4px;
            }}
            QPushButton:enabled:hover {{
                background-color: #4CAF50;
            }}
            QPushButton:disabled {{
                background-color: #e2e8f0;
                color: #94a3b8;
                border: 1px solid #cbd5e1;
            }}
        """
        btn.setStyleSheet(style)
        return btn

    def progressBarSet(self, value, *args, **kwargs):
        if getattr(self, "processingState", 0) == 1:
            super().progressBarSet(value, *args, **kwargs)
