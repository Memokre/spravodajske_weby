from AnyQt.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QButtonGroup, QScrollArea, QFrame
from AnyQt.QtCore import Qt
from Orange.widgets import gui

class StepMetadata(QWidget):
    def __init__(self, parent, category):
        super().__init__()
        self.parent = parent
        self.category = category
        layout = QVBoxLayout(self)
        
        self.header_label = QLabel(f"<h2>STEP: Identify {category.upper()}</h2>")
        layout.addWidget(self.header_label)
        
        # Search Box
        search_row = QHBoxLayout()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText(f"Search for {category} text in HTML...")
        self.search_edit.returnPressed.connect(lambda: self.parent.on_manual_search(self.category))
        btn_search = QPushButton("Search")
        btn_search.clicked.connect(lambda: self.parent.on_manual_search(self.category))
        search_row.addWidget(self.search_edit)
        search_row.addWidget(btn_search)
        layout.addLayout(search_row)
        
        # Candidates Area (Scrollable)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        self.container = QWidget()
        self.vbox = QVBoxLayout(self.container)
        self.vbox.setContentsMargins(0, 0, 0, 0)
        self.vbox.setSpacing(5)
        scroll.setWidget(self.container)
        layout.addWidget(scroll)
        
        self.group = QButtonGroup(self)
        
        # Navigation
        btns = QHBoxLayout()
        btns.addWidget(QPushButton("< Back", clicked=lambda: self.parent.go_to(self.parent.stack.currentIndex()-1)))
        
        # Special action buttons (Refine / View)
        self.btn_refine = QPushButton("Refine/Split", clicked=lambda: self.parent.on_refine_click(self.category))
        btns.addWidget(self.btn_refine)
        
        btn_view = QPushButton("View Page Source", clicked=self.parent.on_view_page)
        btns.addWidget(btn_view)
        
        btn_next = QPushButton("Next >", clicked=lambda: self.parent.on_metadata_next(self.category))
        btn_next.setStyleSheet("background-color: #2196F3; color: white; font-weight: bold;")
        btns.addWidget(btn_next)
        layout.addLayout(btns)

    def clear(self):
        """Clears both the UI and the internal button group."""
        # 1. Clear Button Group
        for btn in self.group.buttons():
            self.group.removeButton(btn)
        
        # 2. Clear Layout
        while self.vbox.count():
            item = self.vbox.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                # If there's a nested layout (unlikely here but safe)
                while item.layout().count():
                    child = item.layout().takeAt(0)
                    if child.widget(): child.widget().deleteLater()
        
        self.search_edit.clear()
