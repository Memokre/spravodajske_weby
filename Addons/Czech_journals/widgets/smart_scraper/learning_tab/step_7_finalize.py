from AnyQt.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QStackedWidget, QTextEdit
from AnyQt.QtCore import Qt
from Orange.widgets import gui

class StepFinalize(QWidget):
    def __init__(self, parent):
        super().__init__()
        self.parent = parent
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("<h2>STEP 7: Summary</h2>"))
        
        box = gui.widgetBox(self, "Identification")
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("Friendly Name")
        box.layout().addWidget(self.name_input)
        layout.addWidget(box)
        
        self.recap_stack = QStackedWidget()
        layout.addWidget(self.recap_stack)
        
        self.recap_label = QLabel()
        page_sim = QWidget(); v1 = QVBoxLayout(page_sim); v1.addWidget(self.recap_label); v1.addStretch(); self.recap_stack.addWidget(page_sim)
        
        self.recap_tech = QTextEdit(); self.recap_tech.setReadOnly(True)
        page_det = QWidget(); v2 = QVBoxLayout(page_det); v2.addWidget(self.recap_tech); self.recap_stack.addWidget(page_det)
        
        toggle = QHBoxLayout()
        b1 = QPushButton("Simplified", clicked=lambda: self.recap_stack.setCurrentIndex(0))
        b2 = QPushButton("JSON", clicked=lambda: self.recap_stack.setCurrentIndex(1))
        toggle.addWidget(b1); toggle.addWidget(b2)
        layout.addLayout(toggle)
        
        # Action Row: Back, Test, Save
        btns = QHBoxLayout()
        
        self.btn_back = QPushButton("< Back", clicked=lambda: self.parent.go_to(5))
        self.btn_back.setStyleSheet("padding: 10px;")
        btns.addWidget(self.btn_back)
        
        self.btn_t = QPushButton("· Test Now ·", clicked=self.parent.on_test_setup)
        self.btn_t.setStyleSheet("background-color: #FF9800; color: white; font-weight: bold; padding: 10px;")
        btns.addWidget(self.btn_t)
        
        self.btn_s = QPushButton("Save Rules", clicked=self.parent.on_save_all)
        self.btn_s.setStyleSheet("background-color: #4CAF50; color: white; font-weight: bold; padding: 10px;")
        btns.addWidget(self.btn_s)
        
        layout.addLayout(btns)
        
        self.name_input.returnPressed.connect(self.parent.on_test_setup)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.parent.on_test_setup()
        else:
            super().keyPressEvent(event)
