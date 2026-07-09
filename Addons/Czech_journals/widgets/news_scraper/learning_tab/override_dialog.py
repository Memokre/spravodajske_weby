from AnyQt.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QRadioButton,
    QPushButton, QTreeWidget, QTreeWidgetItem, QGroupBox, QMessageBox,
    QStackedWidget, QScrollArea, QButtonGroup, QTabWidget, QMenu, QWidget
)
from AnyQt.QtCore import Qt, QPoint
from urllib.parse import urlparse
from Addons.Czech_journals.widgets.news_scraper.smart_orchestrator import find_selector_in_html, validate_and_format_date, process_metadata_text
from Addons.Czech_journals.widgets.news_scraper.learning_tab.dialogs import RefineFieldDialog
from Orange.widgets import gui

class OverrideDialog(QDialog):
    def __init__(self, domain, orch, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Granular Editor: {domain}")
        self.resize(900, 650)
        self.domain = domain
        self.orch = orch
        
        # Load fresh data for this domain
        self.site_data = self.orch.get_site_data(f"https://{domain}")
        self.overrides = self.site_data.get("overrides", {})
        self.blocked = self.site_data.get("blocked_path_prefixes", [])
        
        self.main_layout = QVBoxLayout(self)
        self.stack = QStackedWidget()
        self.main_layout.addWidget(self.stack)
        
        # State
        self.current_path = None
        self.current_url = None
        self.training_html = ""
        self.candidates = {}
        self.discovered_links = []
        self.pending_overrides = self.overrides.copy()
        self.pending_blocked = self.blocked.copy()
        
        self._setup_start_page()
        self._setup_tree_page()
        self._setup_editor_page()
        
        self.stack.setCurrentIndex(0)

    def _setup_start_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(QLabel(f"<h2>Section Discovery: {self.domain}</h2>"))
        layout.addWidget(QLabel("Scan the website to see which paths are being captured by your current rules."))
        
        self.btn_run_scan = QPushButton("· Scan Site Structure (Using Rules) ·")
        self.btn_run_scan.setStyleSheet("background-color: #4CAF50; color: white; font-weight: bold; padding: 20px;")
        self.btn_run_scan.clicked.connect(self.on_trigger_scan)
        self.btn_run_scan.setAutoDefault(True)
        layout.addWidget(self.btn_run_scan)
        
        layout.addStretch()
        self.stack.addWidget(page)

    def _setup_tree_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(QLabel("<h2>1. Select Section & Sample</h2>"))
        layout.addWidget(QLabel("Browse the structure. Unchecked items are <b>Ignored</b> (Red)."))
        
        # Quick actions row
        quick_row = QHBoxLayout()
        btn_block_all = QPushButton("Block All Folders")
        btn_block_all.clicked.connect(self.on_block_all_folders)
        
        btn_allow_all = QPushButton("Allow All (Reset)")
        btn_allow_all.clicked.connect(self.on_unblock_all)
        
        quick_row.addWidget(btn_block_all)
        quick_row.addWidget(btn_allow_all)
        quick_row.addStretch()
        layout.addLayout(quick_row)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Path"])
        self.tree.setSortingEnabled(True)
        self.tree.setSelectionMode(QTreeWidget.ExtendedSelection)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.on_tree_context)
        self.tree.setStyleSheet("""
            QTreeWidget::item { padding: 5px; }
            QTreeWidget::item:selected { background-color: #e3f2fd; color: #1976d2; font-weight: bold; }
        """)
        self.tree.itemSelectionChanged.connect(self.on_selection_changed)
        layout.addWidget(self.tree)
        
        self.btn_train = QPushButton("· Customize Selectors for this Section ·")
        self.btn_train.setStyleSheet("background-color: #2196F3; color: white; font-weight: bold; padding: 15px;")
        self.btn_train.clicked.connect(self.on_start_training)
        self.btn_train.setAutoDefault(True)
        layout.addWidget(self.btn_train)
        self.stack.addWidget(page)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            idx = self.stack.currentIndex()
            if idx == 0: self.on_trigger_scan()
            elif idx == 1: self.on_start_training()
            elif idx == 2: self.on_save_path_overrides()
        else:
            super().keyPressEvent(event)

    def on_selection_changed(self):
        pass

    def on_block_all_folders(self):
        """Recursively blocks all folders currently in the tree."""
        root = self.tree.invisibleRootItem()
        def traverse(item):
            if item.data(1, Qt.UserRole) != "article":
                self._apply_block(item)
            for i in range(item.childCount()): traverse(item.child(i))
        for i in range(root.childCount()): traverse(root.child(i))
        self._refresh_tree()

    def on_unblock_all(self):
        """Clears all blocks and overrides for a fresh start."""
        confirm = QMessageBox.question(self, "Confirm Reset", "This will clear all blocked sections and custom rules for this site. Proceed?", QMessageBox.Yes | QMessageBox.No)
        if confirm == QMessageBox.Yes:
            self.pending_blocked = []
            # We keep overrides but they might be styled as red if parent isn't allowed
            # For a TRUE reset, clear allowed too
            if "allowed_path_prefixes" in self.site_data:
                self.site_data["allowed_path_prefixes"] = []
            self.pending_overrides = {}
            self._refresh_tree()

    def _setup_editor_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        self.editor_header = QLabel("<h2>2. Customize Selectors</h2>")
        layout.addWidget(self.editor_header)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)
        
        for cat in ["title", "author", "date"]:
            tab = QWidget()
            vbox = QVBoxLayout(tab)
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            container = QWidget()
            list_vbox = QVBoxLayout(container)
            scroll.setWidget(container)
            vbox.addWidget(scroll)
            
            tools = QHBoxLayout()
            edit = QLineEdit()
            edit.setPlaceholderText(f"Search {cat}...")
            btn_s = QPushButton("Search")
            btn_s.clicked.connect(lambda chk, c=cat: self.on_manual_search(c))
            tools.addWidget(edit)
            tools.addWidget(btn_s)
            btn_v = QPushButton("View Page")
            btn_v.clicked.connect(self.on_view_page)
            tools.addWidget(btn_v)
            btn_r = QPushButton("Refine...")
            btn_r.clicked.connect(lambda chk, c=cat: self.on_refine_click(c))
            tools.addWidget(btn_r)
            vbox.addLayout(tools)
            
            self.tabs.addTab(tab, cat.capitalize())
            setattr(self, f"vbox_{cat}", list_vbox)
            setattr(self, f"group_{cat}", QButtonGroup(self))
            setattr(self, f"search_{cat}", edit)
            
        btn_row = QHBoxLayout()
        btn_back = QPushButton("< Back to Tree")
        btn_back.clicked.connect(lambda: self.stack.setCurrentIndex(1))
        btn_save = QPushButton("· Save Overrides & Return ·")
        btn_save.setStyleSheet("background-color: #4CAF50; color: white; font-weight: bold; padding: 10px;")
        btn_save.clicked.connect(self.on_save_path_overrides)
        btn_save.setAutoDefault(True)
        
        btn_close = QPushButton("Close")
        btn_close.clicked.connect(self.reject)
        
        btn_row.addWidget(btn_back)
        btn_row.addStretch()
        btn_row.addWidget(btn_close)
        btn_row.addWidget(btn_save)
        layout.addLayout(btn_row)
        self.stack.addWidget(page)

    def on_trigger_scan(self):
        main = self.parent().main
        self.btn_run_scan.setText("Scanning Site Structure...")
        self.btn_run_scan.setEnabled(False)
        
        def on_done(grouped):
            self.btn_run_scan.setEnabled(True)
            self.btn_run_scan.setText("· Scan Site Structure (Using Rules) ·")
            self.discovered_links = [url for urls in grouped.values() for url in urls]
            self._refresh_tree()
            self.stack.setCurrentIndex(1)
            
        orig = main.on_discovery_finished
        main.on_discovery_finished = lambda g: [setattr(main, 'on_discovery_finished', orig), on_done(g)]
        main.start_discovery(f"https://{self.domain}")

    def _refresh_tree(self):
        from Addons.Czech_journals.widgets.news_scraper.smart_orchestrator import detect_slug_patterns
        self.tree.clear()
        
        patterns = detect_slug_patterns(self.discovered_links)
        root_data = {"_articles": [], "_children": {}}
        actual_allowed = self.site_data.get("allowed_path_prefixes", [])
        
        for url in self.discovered_links:
            path = urlparse(url).path
            parts = [s for s in path.split('/') if s]
            curr = root_data
            for p in parts:
                if p not in curr["_children"]:
                    curr["_children"][p] = {"_articles": [], "_children": {}}
                curr = curr["_children"][p]
            curr["_articles"].append(url)
        
        compressed_root = self._compress_dict(root_data)
        for url in compressed_root["_articles"]:
            self._add_article_item(self.tree.invisibleRootItem(), url, actual_allowed)
            
        self._add_items(self.tree.invisibleRootItem(), compressed_root, "", patterns, actual_allowed)
        self.tree.expandToDepth(0)

    def _add_article_item(self, parent_item, url, allowed):
        parsed = urlparse(url)
        slug = parsed.path.split('/')[-1] or "index"
        path = parsed.path
        art_item = QTreeWidgetItem(parent_item)
        art_item.setText(0, f"📄 {slug}")
        art_item.setData(0, Qt.UserRole, url)
        art_item.setData(1, Qt.UserRole, "article")
        
        is_allowed = any(path.startswith(a) for a in allowed)
        is_explicitly_blocked = any(path.startswith(b) for b in self.pending_blocked)
        
        if is_allowed and not is_explicitly_blocked:
            art_item.setForeground(0, Qt.black)
            font = art_item.font(0); font.setStrikeOut(False); art_item.setFont(0, font)
        else:
            art_item.setForeground(0, Qt.red)
            font = art_item.font(0); font.setStrikeOut(True); art_item.setFont(0, font)

    def _add_items(self, parent_item, data, current_path, patterns, allowed):
        for name, sub_data in sorted(data["_children"].items()):
            clean_name = name.strip("/")
            folder_path = f"{current_path}/{clean_name}/"
            
            item = QTreeWidgetItem(parent_item)
            item.setText(0, f"📁 /{clean_name}")
            item.setData(0, Qt.UserRole, folder_path)
            
            is_allowed = any(folder_path.startswith(a) for a in allowed)
            is_explicitly_blocked = any(folder_path.startswith(b) for b in self.pending_blocked)
            
            if is_allowed and not is_explicitly_blocked:
                item.setForeground(0, Qt.black)
                font = item.font(0); font.setStrikeOut(False); item.setFont(0, font)
                if folder_path in patterns:
                    item.setForeground(0, Qt.blue)
                    if "[Pattern Detected]" not in item.text(0):
                        item.setText(0, item.text(0) + " [Pattern Detected]")
                if folder_path in self.pending_overrides:
                    item.setForeground(0, Qt.blue)
                    if "[Custom]" not in item.text(0):
                        item.setText(0, item.text(0) + " [Custom]")
            else:
                item.setForeground(0, Qt.red)
                font = item.font(0); font.setStrikeOut(True); item.setFont(0, font)
                
            for url in sub_data["_articles"]:
                self._add_article_item(item, url, allowed)
            self._add_items(item, sub_data, folder_path, patterns, allowed)

    def _compress_dict(self, data):
        # We disabled compression in __init__.py tree, keeping same here for visual sync
        return data

    def on_tree_context(self, pos):
        items = self.tree.selectedItems()
        if not items:
            item = self.tree.itemAt(pos)
            if item: items = [item]
            else: return
            
        menu = QMenu()
        select_act = menu.addAction("Select Selected")
        block_act = menu.addAction("Block Selected")
        action = menu.exec_(self.tree.mapToGlobal(pos))
        
        if action == select_act:
            for item in items:
                if item.data(1, Qt.UserRole) != "article":
                    self._apply_unblock(item)
            self._refresh_tree()
        elif action == block_act:
            for item in items:
                if item.data(1, Qt.UserRole) != "article" and item.data(0, Qt.UserRole) != "/":
                    self._apply_block(item)
            self._refresh_tree()

    def _apply_block(self, item):
        path = item.data(0, Qt.UserRole)
        if path and path not in self.pending_blocked:
            self.pending_blocked.append(path)
        self.pending_overrides.pop(path, None)
        if "allowed_path_prefixes" in self.site_data:
            if path in self.site_data["allowed_path_prefixes"]:
                self.site_data["allowed_path_prefixes"].remove(path)
        # Downward recursion for blocking
        for i in range(item.childCount()):
            self._apply_block(item.child(i))

    def _apply_unblock(self, item):
        path = item.data(0, Qt.UserRole)
        if path in self.pending_blocked:
            self.pending_blocked.remove(path)
        if "allowed_path_prefixes" not in self.site_data:
            self.site_data["allowed_path_prefixes"] = []
        if path not in self.site_data["allowed_path_prefixes"]:
            self.site_data["allowed_path_prefixes"].append(path)
            
        # Recursive unblocking ONLY for articles
        for i in range(item.childCount()):
            child = item.child(i)
            if child.data(1, Qt.UserRole) == "article":
                self._apply_unblock(child)

    def on_start_training(self):
        item = self.tree.currentItem()
        if not item or not item.data(0, Qt.UserRole):
            return
        
        self.current_path = item.data(0, Qt.UserRole)
        if item.data(1, Qt.UserRole) == "article":
            self.current_url = self.current_path
            parent = item.parent()
            self.current_path = parent.data(0, Qt.UserRole) if parent else "/"
        else:
            sample_url = None
            for art in self.discovered_links:
                if urlparse(art).path.startswith(self.current_path):
                    sample_url = art; break
            if not sample_url:
                QMessageBox.warning(self, "No Sample", f"No article found for {self.current_path}")
                return
            self.current_url = sample_url
            
        self.editor_header.setText(f"<h2>Customizing: {self.current_path}</h2>")
        main = self.parent().main
        self.btn_train.setText("Loading Sample Article...")
        self.btn_train.setEnabled(False)
        
        def on_ready(data):
            self.btn_train.setEnabled(True)
            self.btn_train.setText("· Customize Selectors for this Section ·")
            self.candidates = data.get("candidates", {})
            self.training_html = data.get("html", "")
            for cat in ["title", "author", "date"]:
                self._populate_page(cat)
            self.stack.setCurrentIndex(2)
            
        orig = main.on_training_finished
        main.on_training_finished = lambda d: [setattr(main, 'on_training_finished', orig), on_ready(d)]
        main.start_training_worker(self.current_url)

    def _populate_page(self, cat):
        vbox = getattr(self, f"vbox_{cat}"); grp = getattr(self, f"group_{cat}")
        for i in reversed(range(vbox.count())):
            widget = vbox.itemAt(i).widget()
            if widget: widget.setParent(None)
        cands = self.candidates.get(cat, [])
        if cat != "date": cands = sorted(cands, key=lambda x: len(x['text']))
        current_sel = self.pending_overrides.get(self.current_path, {}).get(f"{cat}_selector")
        for i, c in enumerate(cands):
            rb = QRadioButton(c['text'][:300]); rb.setProperty("selector", c['selector'])
            rb.setStyleSheet("QRadioButton { padding: 5px; } QRadioButton::indicator { subcontrol-origin: padding; subcontrol-position: top left; margin-top: 5px; }")
            if c['selector'] == current_sel: rb.setChecked(True)
            grp.addButton(rb, i); vbox.addWidget(rb)
        vbox.addStretch()

    def on_manual_search(self, cat):
        text = getattr(self, f"search_{cat}").text().strip()
        if not text: return
        matches = find_selector_in_html(self.training_html, text)
        vbox = getattr(self, f"vbox_{cat}"); grp = getattr(self, f"group_{cat}")
        for m in matches:
            rb = QRadioButton(f"<b>[MATCH]</b> {m['text'][:200]}"); rb.setProperty("selector", m['selector'])
            rb.setStyleSheet("QRadioButton { color: #2196F3; padding: 5px; } QRadioButton::indicator { subcontrol-origin: padding; subcontrol-position: top left; margin-top: 5px; }")
            grp.addButton(rb, 1000 + len(grp.buttons())); vbox.insertWidget(0, rb); rb.setChecked(True)

    def on_refine_click(self, cat):
        grp = getattr(self, f"group_{cat}"); btn = grp.checkedButton()
        if not btn: return
        dlg = RefineFieldDialog(cat, btn.text(), self)
        if dlg.exec_():
            data = dlg.get_data(); rules = self.pending_overrides.get(self.current_path, {})
            rules.update({f"{cat}_split_char": data["split_char"], f"{cat}_split_index": data["split_index"]})
            self.pending_overrides[self.current_path] = rules
            new_rb = QRadioButton(f"<b>[REFINED]</b> {data['text']}"); new_rb.setProperty("selector", btn.property("selector"))
            new_rb.setChecked(True); grp.addButton(new_rb, 2000 + len(grp.buttons())); getattr(self, f"vbox_{cat}").insertWidget(0, new_rb)

    def on_save_path_overrides(self):
        rules = self.pending_overrides.get(self.current_path, {})
        for cat in ["title", "author", "date"]:
            btn = getattr(self, f"group_{cat}").checkedButton()
            if btn: rules[f"{cat}_selector"] = btn.property("selector")
        self.pending_overrides[self.current_path] = rules
        self.orch.knowledge[self.domain]["overrides"] = self.pending_overrides
        self.orch.knowledge[self.domain]["blocked_path_prefixes"] = self.pending_blocked
        self.orch.save_knowledge(); QMessageBox.information(self, "Saved", f"Granular settings for {self.domain} updated.")
        self.stack.setCurrentIndex(1); self._refresh_tree()

    def on_view_page(self):
        if self.current_url: self.parent().main.start_visible_browser(self.current_url)
