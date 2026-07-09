from AnyQt.QtWidgets import QWidget, QVBoxLayout, QLabel, QTreeWidget, QPushButton
from AnyQt.QtCore import Qt

class StepTree(QWidget):
    def __init__(self, parent):
        super().__init__()
        self.parent = parent
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("<h2>STEP 2: Select Article Target Sections</h2>"))
        layout.addWidget(QLabel("Select which sections contain your target articles. We'll identify the best rules based on this."))
        
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Count", "Structure"])
        self.tree.setColumnWidth(0, 50)
        self.tree.setSortingEnabled(True)
        self.tree.setSelectionMode(QTreeWidget.ExtendedSelection)
        self.tree.setStyleSheet("""
            QTreeWidget::item { padding: 5px; }
            QTreeWidget::item:selected { background-color: #e3f2fd; color: #1976d2; font-weight: bold; }
        """)
        self.tree.itemSelectionChanged.connect(self.update_button)
        layout.addWidget(self.tree)
        
        self.btn_confirm = QPushButton("· Confirm Targets ·", clicked=self.on_confirm)
        self.btn_confirm.setEnabled(False)
        self.btn_confirm.setStyleSheet("padding: 10px; background-color: #f0f0f0; color: #999; border: 1px solid #ccc;")
        layout.addWidget(self.btn_confirm)

    def update_button(self):
        items = self.tree.selectedItems()
        valid = [i for i in items if i.data(1, Qt.UserRole) and i.data(1, Qt.UserRole) != "article_node" and i.data(1, Qt.UserRole) != "pattern_group"]
        
        # Determine blocked paths (anything in blue that is NOT selected, BUT only at the top level or if parent is selected... wait, simpler: block any unselected folder)
        # We will handle blocks in the backend. For now just enable if valid selected.
        
        if valid:
            self.btn_confirm.setEnabled(True)
            self.btn_confirm.setStyleSheet("padding: 10px; background-color: #2196F3; color: white; font-weight: bold; border: none;")
        else:
            self.btn_confirm.setEnabled(False)
            self.btn_confirm.setStyleSheet("padding: 10px; background-color: #f0f0f0; color: #999; border: 1px solid #ccc;")

    def on_confirm(self):
        items = self.tree.selectedItems()
        target_paths = []
        for i in items:
            path = i.data(1, Qt.UserRole)
            if path and path != "article_node" and path != "pattern_group":
                target_paths.append(path)
                
        # Calculate blocks: any folder NOT selected that shares a root with a selected folder
        # We'll just pass targets to the parent to handle.
        self.parent.pending_rules["allowed_path_prefixes"] = target_paths
        
        # Traversal is everything from root to targets
        traversal = set()
        for t in target_paths:
            parts = [p for p in t.split('/') if p]
            curr = "/"
            traversal.add(curr)
            for p in parts[:-1]:
                curr += p + "/"
                traversal.add(curr)
        self.parent.pending_rules["traversal_path_prefixes"] = list(traversal)
        
        self.parent.on_confirm_links()
