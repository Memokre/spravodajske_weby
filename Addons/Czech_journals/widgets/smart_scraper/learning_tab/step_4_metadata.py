from AnyQt.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea, QButtonGroup
from AnyQt.QtCore import Qt
from Orange.widgets import gui

class StepMetadata(QWidget):
    def __init__(self, parent, category):
        super().__init__()
        self.parent = parent
        self.category = category
        layout = QVBoxLayout(self)
        
        # Header (will be updated by parent to include STEP number)
        self.header_label = QLabel(f"<h2>Identify {category.upper()}</h2>")
        layout.addWidget(self.header_label)
        
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        self.vbox = QVBoxLayout(container)
        scroll.setWidget(container)
        layout.addWidget(scroll)
        self.group = QButtonGroup(self)
        
        # Action Bar Row: Refine, View Page, Search Input, Search Button
        action_box = gui.widgetBox(self, "Tools")
        row = QHBoxLayout()
        
        btn_refine = QPushButton("Refine", clicked=self.on_refine)
        btn_refine.setStyleSheet("background-color: #f0f0f0; padding: 5px;")
        row.addWidget(btn_refine)
        
        btn_view = QPushButton("View Page", clicked=self.parent.on_view_page)
        btn_view.setStyleSheet("background-color: #f0f0f0; padding: 5px;")
        row.addWidget(btn_view)
        
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText(f"Search {category} text...")
        row.addWidget(self.search_edit)
        
        btn_search = QPushButton("Search", clicked=self.on_search)
        btn_search.setStyleSheet("background-color: #2196F3; color: white; font-weight: bold;")
        row.addWidget(btn_search)
        
        action_box.layout().addLayout(row)
        layout.addWidget(action_box)
        
        self.search_edit.returnPressed.connect(self.on_search)
        
        btns = QHBoxLayout()
        btns.addWidget(QPushButton("< Back", clicked=self.on_back))
        
        btn_next = QPushButton("Next >", clicked=lambda: self.parent.on_metadata_next(category))
        btn_next.setStyleSheet("background-color: #4CAF50; color: white; font-weight: bold;")
        btns.addWidget(btn_next)
        layout.addLayout(btns)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            if not self.search_edit.hasFocus():
                self.parent.on_metadata_next(self.category)
        else:
            super().keyPressEvent(event)

    def on_back(self):
        prev_map = {"title": 2, "author": 3, "date": 4}
        self.parent.go_to(prev_map[self.category])

    def on_search(self): self.parent.on_manual_search(self.category)
    def on_refine(self): self.parent.on_refine_click(self.category)
