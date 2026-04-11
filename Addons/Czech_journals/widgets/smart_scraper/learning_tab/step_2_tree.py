from AnyQt.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QTreeWidget, QPushButton, QMenu, QTreeWidgetItem, QLineEdit, QMessageBox
from AnyQt.QtCore import Qt, QPoint
from AnyQt.QtGui import QColor, QFont
from Orange.widgets import gui
from urllib.parse import urlparse

class StepTree(QWidget):
    def __init__(self, parent):
        super().__init__(); self.parent = parent; layout = QVBoxLayout(self)
        layout.addWidget(QLabel("<h2>STEP 2: Path Selection</h2>"))
        layout.addWidget(QLabel("<small>Click to Cycle: 🔴 <b>Blocked</b> -> ⚫ <b>Traversal</b> -> 🟢 <b>Contains Articles</b></small>"))
        
        # Quick actions row
        quick_row = QHBoxLayout()
        btn_block_all = QPushButton("Block All")
        btn_block_all.clicked.connect(self.on_block_all)
        btn_allow_all = QPushButton("Allow All (Traversal)")
        btn_allow_all.clicked.connect(self.on_allow_all)
        quick_row.addWidget(btn_block_all)
        quick_row.addWidget(btn_allow_all)
        quick_row.addStretch()
        layout.addLayout(quick_row)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Count", "Path"])
        self.tree.setColumnWidth(0, 80)
        self.tree.setSortingEnabled(True)
        self.tree.setSelectionMode(QTreeWidget.ExtendedSelection)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.on_context_menu)
        self.tree.itemClicked.connect(self.on_item_clicked)
        layout.addWidget(self.tree)
        
        btns = QHBoxLayout(); btns.addWidget(QPushButton("< Back", clicked=lambda: self.parent.go_to(0)))
        self.btn_next = QPushButton("· Confirm Paths ·", clicked=self.on_confirm)
        self.btn_next.setStyleSheet("background-color: #4CAF50; color: white; font-weight: bold;"); btns.addWidget(self.btn_next); layout.addLayout(btns)

    def on_item_clicked(self, item, col):
        if col == 0: return
        if item.data(1, Qt.UserRole) == "article_node": return # Don't cycle articles themselves
        
        # Cycle: Blocked (0) -> Traversal (1) -> Contains Articles (2)
        state = item.data(0, Qt.UserRole) or 0
        new_state = (state + 1) % 3
        self._apply_state(item, new_state)

    def _apply_state(self, item, state):
        """state: 0=Blocked, 1=Traversal, 2=Contains Articles"""
        item.setData(0, Qt.UserRole, state)
        self._style_item(item)
        
        # DOWNWARD propagation for articles in this folder
        # If folder is 🟢, its direct articles become 🟠
        for i in range(item.childCount()):
            child = item.child(i)
            if child.data(1, Qt.UserRole) == "article_node":
                if state == 2: child.setData(0, Qt.UserRole, 3) # Mark as Article (3)
                else: child.setData(0, Qt.UserRole, 0) # Block article
                self._style_item(child)

    def _style_item(self, item):
        state = item.data(0, Qt.UserRole) or 0
        font = item.font(1)
        base_text = item.text(1).split(" [")[0]
        
        if state == 0: # Blocked
            item.setForeground(1, QColor("#f44336"))
            font.setStrikeOut(True); font.setBold(False)
            item.setText(1, base_text)
        elif state == 1: # Traversal
            item.setForeground(1, QColor("#000000"))
            font.setStrikeOut(False); font.setBold(False)
            item.setText(1, base_text + " [Traversal]")
        elif state == 2: # Contains Articles
            item.setForeground(1, QColor("#4CAF50")) # Green
            font.setStrikeOut(False); font.setBold(True)
            item.setText(1, base_text + " [CONTAINS ARTICLES]")
        elif state == 3: # Article (The 🟠 state)
            item.setForeground(1, QColor("#EF6C00")) # Orange
            font.setStrikeOut(False); font.setBold(True)
            item.setText(1, base_text + " [TO BE SCRAPED]")
            
        item.setFont(1, font)

    def on_block_all(self):
        root = self.tree.invisibleRootItem()
        for i in range(root.childCount()): self._apply_state(root.child(i), 0)

    def on_allow_all(self):
        root = self.tree.invisibleRootItem()
        for i in range(root.childCount()): self._apply_state(root.child(i), 1)

    def on_context_menu(self, pos: QPoint):
        items = self.tree.selectedItems()
        if not items:
            item = self.tree.itemAt(pos)
            if item: items = [item]
            else: return
        menu = QMenu()
        menu.addAction("Mark as CONTAINS ARTICLES (🟢)", lambda: [self._apply_state(i, 2) for i in items])
        menu.addAction("Mark as Traversal Only (⚫)", lambda: [self._apply_state(i, 1) for i in items])
        menu.addAction("Mark as BLOCKED (🔴)", lambda: [self._apply_state(i, 0) for i in items])
        menu.exec_(self.tree.mapToGlobal(pos))

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter): self.on_confirm()
        else: super().keyPressEvent(event)

    def on_confirm(self):
        allowed_articles = []
        traversal_paths = []
        blocked_paths = []
        
        # Mapping of folder path -> list of sample URLs for induction
        samples_for_induction = {}
        
        # We explicitly collect the ORANGE articles as the training pool
        training_urls = []
        
        def traverse(item, current_folder_samples=None):
            state = item.data(0, Qt.UserRole)
            role = item.data(1, Qt.UserRole)
            
            if role == "article_node":
                if state == 3:
                    url = item.toolTip(1)
                    if url: 
                        training_urls.append(url)
                        if current_folder_samples is not None:
                            current_folder_samples.append(url)
            else:
                p = role # Path
                node_samples = []
                if state == 2:
                    allowed_articles.append(p)
                    samples_for_induction[p] = node_samples
                elif state == 1:
                    traversal_paths.append(p)
                else:
                    blocked_paths.append(p)
                
                # Articles are children of folders
                for i in range(item.childCount()):
                    traverse(item.child(i), node_samples if state == 2 else None)
            
        root = self.tree.invisibleRootItem()
        for i in range(root.childCount()): traverse(root.child(i))
        
        # DYNAMIC REGEX INDUCTION
        from Addons.Czech_journals.widgets.smart_scraper.orchestrator import induce_path_pattern
        new_patterns = {}
        for path, urls in samples_for_induction.items():
            if urls:
                regex = induce_path_pattern(urls)
                if regex:
                    new_patterns[path] = regex
                    self.parent.main.log(f"Induced pattern for {path}: {regex}")
        
        self.parent.pending_rules["allowed_path_prefixes"] = allowed_articles
        self.parent.pending_rules["traversal_path_prefixes"] = traversal_paths
        self.parent.pending_rules["blocked_path_prefixes"] = blocked_paths
        self.parent.pending_rules["path_patterns"] = new_patterns
        
        # Override the Step 3 article pool with specifically selected orange articles
        self.parent.filtered_articles = training_urls
        self.parent.step_samples.populate_tree(training_urls, allowed_articles)
        self.parent.go_to(2)
