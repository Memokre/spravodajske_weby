from AnyQt.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea, QButtonGroup
from AnyQt.QtCore import Qt

class StepMetadata(QWidget):
    def __init__(self, parent, category):
        super().__init__()
        self.parent = parent
        self.category = category
        self.main_layout = QVBoxLayout(self)
        self.setLayout(self.main_layout)
        
        self.header_label = QLabel(f"<h2>STEP: Identify {category.upper()}</h2>")
        self.main_layout.addWidget(self.header_label)
        self.main_layout.addWidget(QLabel("Select the correct element from the auto-detected list, or search manually."))
        
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.container = QWidget()
        self.vbox = QVBoxLayout(self.container)
        self.scroll.setWidget(self.container)
        self.main_layout.addWidget(self.scroll, 1)
        
        # Tools
        tools = QHBoxLayout()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText(f"Search for {category} text in HTML...")
        tools.addWidget(self.search_edit)
        
        btn_search = QPushButton("Manual Search")
        btn_search.clicked.connect(lambda: self.parent.on_manual_search(self.category))
        tools.addWidget(btn_search)
        
        btn_view = QPushButton("View Original Page")
        btn_view.clicked.connect(self.parent.on_view_page)
        tools.addWidget(btn_view)
        
        btn_refine = QPushButton("Refine Text...")
        btn_refine.clicked.connect(lambda: self.parent.on_refine_click(self.category))
        tools.addWidget(btn_refine)
        
        self.main_layout.addLayout(tools)
        
        self.btn_next = QPushButton(f"· Next ({category.capitalize()} Confirmed) ·")
        self.btn_next.setStyleSheet("padding: 10px; background-color: #2196F3; color: white; font-weight: bold; border: none;")
        self.btn_next.clicked.connect(lambda: self.parent.on_metadata_next(self.category))
        self.main_layout.addWidget(self.btn_next)
        
        self.group = QButtonGroup(self)

    def clear(self):
        for i in reversed(range(self.vbox.count())):
            w = self.vbox.itemAt(i).widget()
            if w: w.setParent(None)
        
        # Reset ButtonGroup
        for b in self.group.buttons():
            self.group.removeButton(b)
            b.deleteLater()
