from AnyQt.QtWidgets import QWidget, QVBoxLayout, QLabel, QLineEdit, QPushButton
from Orange.widgets import gui

class StepDiscovery(QWidget):
    def __init__(self, parent):
        super().__init__()
        self.parent = parent
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("<h2>STEP 1: Discovery</h2>"))
        box = gui.widgetBox(self, "Target URL")
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("e.g. idnes.cz")
        box.layout().addWidget(self.url_input)
        
        self.btn_discover = QPushButton("· Start Discovery ·", clicked=self.on_start)
        self.btn_discover.setEnabled(False)
        self.btn_discover.setStyleSheet("padding: 10px; background-color: #f0f0f0; color: #999; border: 1px solid #ccc;")
        box.layout().addWidget(self.btn_discover)
        layout.addStretch()
        
        self.url_input.textChanged.connect(self.update_button_state)
        self.url_input.returnPressed.connect(self.on_start)

    def update_button_state(self):
        has_text = bool(self.url_input.text().strip())
        self.btn_discover.setEnabled(has_text)
        if not has_text:
            self.btn_discover.setStyleSheet("padding: 10px; background-color: #f0f0f0; color: #999; border: 1px solid #ccc;")
        else:
            self.btn_discover.setStyleSheet("padding: 10px; background-color: #2196F3; color: white; font-weight: bold; border: none;")

    def on_start(self):
        url = self.url_input.text().strip()
        if not url: return
        if not url.startswith("http"):
            url = "https://" + url
        self.btn_discover.setEnabled(False)
        self.btn_discover.setText("· Exploring... ·")
        self.parent.on_start_discovery(url)
