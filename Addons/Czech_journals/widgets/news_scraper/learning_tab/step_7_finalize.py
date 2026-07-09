from AnyQt.QtWidgets import QWidget, QVBoxLayout, QLabel, QTextEdit, QHBoxLayout, QPushButton

class StepFinalize(QWidget):
    def __init__(self, parent):
        super().__init__()
        self.parent = parent
        layout = QVBoxLayout(self)
        
        layout.addWidget(QLabel("<h2>STEP 7: Review & Test</h2>"))
        layout.addWidget(QLabel("Review the learned rules. We will now dispatch a quick test to 1 article per selected folder to verify."))
        
        self.recap_label = QLabel()
        self.recap_label.setWordWrap(True)
        self.recap_label.setStyleSheet("background-color: #f9f9f9; padding: 15px; border: 1px solid #ccc; border-radius: 5px;")
        layout.addWidget(self.recap_label)
        
        layout.addWidget(QLabel("<b>Generated Technical Rules:</b>"))
        self.recap_tech = QTextEdit()
        self.recap_tech.setReadOnly(True)
        self.recap_tech.setStyleSheet("font-family: monospace; background-color: #333; color: #eee;")
        layout.addWidget(self.recap_tech)
        
        btns = QHBoxLayout()
        self.btn_t = QPushButton("· Test Now ·", clicked=self.parent.on_test_setup)
        self.btn_t.setStyleSheet("padding: 15px; background-color: #FF9800; color: white; font-weight: bold; font-size: 14px;")
        btns.addWidget(self.btn_t)
        layout.addLayout(btns)
