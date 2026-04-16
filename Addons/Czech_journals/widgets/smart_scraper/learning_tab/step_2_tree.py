from AnyQt.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QTreeWidget, QPushButton, QMenu, QTreeWidgetItem, QLineEdit, QMessageBox
from AnyQt.QtCore import Qt, QPoint
from AnyQt.QtGui import QColor, QFont
from Orange.widgets import gui
from urllib.parse import urlparse

class StepTree(QWidget):
    def __init__(self, parent):
        super().__init__(); self.parent = parent; layout = QVBoxLayout(self)
        layout.addWidget(QLabel("<h2>STEP 2: Path Selection</h2>"))
        
        self.selection_mode = False # False = View/Cycle mode, True = Selection/Pattern mode
        
        # Action Row (Contextual)
        self.action_layout = QHBoxLayout()
        
        # VIEW MODE BUTTONS
        self.view_widget = QWidget()
        view_row = QHBoxLayout(self.view_widget); view_row.setContentsMargins(0,0,0,0)
        btn_block_all = QPushButton("Block All")
        btn_block_all.clicked.connect(self.on_block_all)
        btn_allow_all = QPushButton("Allow All (Traversal)")
        btn_allow_all.clicked.connect(self.on_allow_all)
        view_row.addWidget(btn_block_all); view_row.addWidget(btn_allow_all); view_row.addStretch()
        
        # SELECT MODE BUTTONS
        self.select_widget = QWidget()
        select_row = QHBoxLayout(self.select_widget); select_row.setContentsMargins(0,0,0,0)
        btn_detect = QPushButton("⚡ Detect Pattern from Selection")
        btn_detect.setStyleSheet("font-weight: bold; color: #1976D2;")
        btn_detect.clicked.connect(self.on_detect_manual)
        select_row.addWidget(btn_detect); select_row.addStretch()
        
        self.action_layout.addWidget(self.view_widget)
        self.action_layout.addWidget(self.select_widget)
        
        # MODE SWITCHER
        self.btn_mode = QPushButton("🔧 Switch to SELECT MODE")
        self.btn_mode.setCheckable(True)
        self.btn_mode.clicked.connect(self.toggle_mode)
        self.action_layout.addWidget(self.btn_mode)
        
        layout.addLayout(self.action_layout)
        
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
        
        self._update_ui_mode()

    def toggle_mode(self):
        self.selection_mode = self.btn_mode.isChecked()
        self._update_ui_mode()

    def _update_ui_mode(self):
        if self.selection_mode:
            self.btn_mode.setText("👁️ Switch to VIEW MODE")
            self.view_widget.setVisible(False)
            self.select_widget.setVisible(True)
            # Use MultiSelection to allow toggling items without holding Shift
            self.tree.setSelectionMode(QTreeWidget.MultiSelection)
        else:
            self.btn_mode.setText("🔧 Switch to SELECT MODE")
            self.view_widget.setVisible(True)
            self.select_widget.setVisible(False)
            self.tree.setSelectionMode(QTreeWidget.NoSelection)

    def on_item_clicked(self, item, col):
        if self.selection_mode: return # In selection mode, clicking handles selection, not state
        if col == 0: return
        if item.data(1, Qt.UserRole) == "article_node": return
        
        state = item.data(0, Qt.UserRole) or 0
        new_state = (state + 1) % 3
        self._apply_state(item, new_state)

    def _apply_state(self, item, state):
        item.setData(0, Qt.UserRole, state)
        self._style_item(item)
        for i in range(item.childCount()):
            child = item.child(i)
            role = child.data(1, Qt.UserRole)
            if role == "article_node":
                if state == 2: child.setData(0, Qt.UserRole, 3)
                else: child.setData(0, Qt.UserRole, 0)
                self._style_item(child)
            else:
                self._apply_state(child, state)

    def _style_item(self, item):
        state = item.data(0, Qt.UserRole) or 0
        font = item.font(1)
        base_text = item.text(1).split(" [")[0]
        if state == 0:
            item.setForeground(1, QColor("#f44336")); font.setStrikeOut(True); font.setBold(False); item.setText(1, base_text)
        elif state == 1:
            item.setForeground(1, QColor("#000000")); font.setStrikeOut(False); font.setBold(False); item.setText(1, base_text + " [Traversal]")
        elif state == 2:
            item.setForeground(1, QColor("#4CAF50")); font.setStrikeOut(False); font.setBold(True); item.setText(1, base_text + " [CONTAINS ARTICLES]")
        elif state == 3:
            item.setForeground(1, QColor("#EF6C00")); font.setStrikeOut(False); font.setBold(True); item.setText(1, base_text + " [TO BE SCRAPED]")
        item.setFont(1, font)

    def on_block_all(self):
        root = self.tree.invisibleRootItem()
        for i in range(root.childCount()): self._apply_state(root.child(i), 0)

    def on_allow_all(self):
        root = self.tree.invisibleRootItem()
        for i in range(root.childCount()): self._apply_state(root.child(i), 1)

    def on_detect_manual(self):
        items = self.tree.selectedItems()
        urls = [i.toolTip(1) for i in items if i.data(1, Qt.UserRole) == "article_node" and i.toolTip(1)]
        
        if len(urls) < 3:
            QMessageBox.warning(self, "Selection Required", "Please select at least 3 articles (📄) to induce a reliable pattern.")
            return
            
        from Addons.Czech_journals.widgets.smart_scraper.orchestrator import induce_path_pattern
        regex = induce_path_pattern(urls)
        
        if regex:
            # Find the common parent folder
            parent = items[0].parent()
            if parent:
                self._apply_state(parent, 2) # Mark parent as Article Target
                path = parent.data(1, Qt.UserRole)
                self.parent.pending_rules.setdefault("path_patterns", {})[path] = regex
                parent.setText(1, f"{parent.text(1).split(' [')[0]} [Pattern Detected]")
                parent.setForeground(1, Qt.blue)
                
                # Apply the pattern to all articles in this branch
                match_count = 0
                for i in range(parent.childCount()):
                    child = parent.child(i)
                    if child.data(1, Qt.UserRole) == "article_node":
                        url = child.toolTip(1)
                        slug = urlparse(url).path.rstrip('/').split('/')[-1]
                        import re
                        if re.match(regex, slug):
                            child.setData(0, Qt.UserRole, 3) # Mark as [TO BE SCRAPED]
                            self._style_item(child)
                            match_count += 1
                
                QMessageBox.information(self, "Pattern Induced", f"Generated Pattern: {regex}\nIdentified {match_count} matching articles in this folder.")
                self.btn_mode.setChecked(False); self.toggle_mode() # Back to view mode
        else:
            QMessageBox.warning(self, "No Pattern", "Could not find a clear statistical pattern in the selected URLs.")

    def on_context_menu(self, pos: QPoint):
        items = self.tree.selectedItems()
        if not items:
            item = self.tree.itemAt(pos); items = [item] if item else []
        if not items: return
        menu = QMenu()
        menu.addAction("Mark as CONTAINS ARTICLES (🟢)", lambda: [self._apply_state(i, 2) for i in items])
        menu.addAction("Mark as Traversal Only (⚫)", lambda: [self._apply_state(i, 1) for i in items])
        menu.addAction("Mark as BLOCKED (🔴)", lambda: [self._apply_state(i, 0) for i in items])
        folders = [i for i in items if i.data(1, Qt.UserRole) != "article_node"]
        if folders:
            menu.addSeparator(); menu.addAction("⚡ Merge Sub-paths (Flatten)", lambda: [self._merge_folder(i) for i in folders])
        menu.exec_(self.tree.mapToGlobal(pos))

    def _merge_folder(self, item):
        base_path = item.data(1, Qt.UserRole)
        if not base_path or base_path == "article_node": return
        articles = []
        def find_articles(node):
            for i in range(node.childCount()):
                child = node.child(i)
                if child.data(1, Qt.UserRole) == "article_node":
                    url = child.toolTip(1); articles.append(url)
                else: find_articles(child)
        find_articles(item)
        if not articles: QMessageBox.information(self, "Merge", "No articles found in this branch to merge."); return
        for i in reversed(range(item.childCount())): item.removeChild(item.child(i))
        for url in articles:
            path_clean = urlparse(url).path.rstrip('/'); slug = path_clean[len(base_path):].strip("/") or "index"
            art_item = QTreeWidgetItem(item); art_item.setData(0, Qt.EditRole, 1); art_item.setText(1, f"📄 {slug}")
            art_item.setData(1, Qt.UserRole, "article_node"); art_item.setData(0, Qt.UserRole, 0); art_item.setToolTip(1, url); self._style_item(art_item)
        item.setExpanded(True); self._apply_state(item, 2)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter): self.on_confirm()
        else: super().keyPressEvent(event)

    def on_confirm(self):
        allowed_articles = []
        traversal_paths = []
        blocked_paths = []
        
        # Mapping of folder path -> list of sample URLs for induction
        samples_for_induction = {}
        
        # Capture manually detected/grouped patterns
        patterns = self.parent.pending_rules.get("path_patterns", {}).copy()
        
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
            elif role == "pattern_group":
                # If a pattern group is 🟢, the parent folder becomes an article target
                if state == 2:
                    parent_path = item.parent().data(1, Qt.UserRole)
                    if parent_path not in allowed_articles:
                        allowed_articles.append(parent_path)
                    # Regex is stored in the text: "📂 [ Pattern Group: regex ]"
                    raw_text = item.text(1)
                    if "Pattern Group: " in raw_text:
                        regex = raw_text.split("Pattern Group: ")[1].split(" ]")[0]
                        patterns[parent_path] = regex
            else:
                p = role # Path
                node_samples = []
                if state == 2:
                    if p not in allowed_articles: allowed_articles.append(p)
                    samples_for_induction[p] = node_samples
                elif state == 1:
                    traversal_paths.append(p)
                else:
                    blocked_paths.append(p)
                
                for i in range(item.childCount()):
                    traverse(item.child(i), node_samples if state == 2 else None)
            
        root = self.tree.invisibleRootItem()
        for i in range(root.childCount()): traverse(root.child(i))
        
        # DYNAMIC REGEX INDUCTION (for folders without manual pattern groups)
        from Addons.Czech_journals.widgets.smart_scraper.orchestrator import induce_path_pattern
        for path, urls in samples_for_induction.items():
            if path not in patterns and urls:
                regex = induce_path_pattern(urls)
                if regex:
                    patterns[path] = regex
                    self.parent.main.log(f"Induced pattern for {path}: {regex}")
        
        self.parent.pending_rules["allowed_path_prefixes"] = allowed_articles
        self.parent.pending_rules["traversal_path_prefixes"] = traversal_paths
        self.parent.pending_rules["blocked_path_prefixes"] = blocked_paths
        self.parent.pending_rules["path_patterns"] = patterns
        
        # Override the Step 3 article pool with specifically selected orange articles
        self.parent.filtered_articles = training_urls
        self.parent.step_samples.populate_tree(training_urls, allowed_articles)
        self.parent.go_to(2)
