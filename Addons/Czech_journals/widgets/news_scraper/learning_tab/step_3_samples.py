from AnyQt.QtWidgets import QWidget, QVBoxLayout, QLabel, QTreeWidget, QTreeWidgetItem, QPushButton, QMenu
from AnyQt.QtCore import Qt
from urllib.parse import urlparse
import re

class StepSamples(QWidget):
    def __init__(self, parent):
        super().__init__()
        self.parent = parent
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("<h2>STEP 3: Select A Sample Article</h2>"))
        layout.addWidget(QLabel("Review the filtered list. Right-click an article or folder to <b>Block</b> it if it's not a real article. Select ONE valid article and click Load."))
        
        self.sample_tree = QTreeWidget()
        self.sample_tree.setHeaderLabels(["Path"])
        self.sample_tree.setSortingEnabled(True)
        self.sample_tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.sample_tree.customContextMenuRequested.connect(self.on_context_menu)
        self.sample_tree.itemSelectionChanged.connect(self.update_button)
        layout.addWidget(self.sample_tree)
        
        self.btn_load = QPushButton("· Load Sample Data ·", clicked=self.on_load)
        self.btn_load.setEnabled(False)
        self.btn_load.setStyleSheet("padding: 10px; background-color: #f0f0f0; color: #999; border: 1px solid #ccc;")
        layout.addWidget(self.btn_load)

    def populate_tree(self, articles, allowed_paths):
        self.sample_tree.clear()
        root_data = {"_children": {}, "_articles": []}
        patterns = self.parent.pending_rules.get("path_patterns", {})
        
        for url in articles:
            path = urlparse(url).path
            parts = [s for s in path.split('/') if s]
            curr = root_data
            for p in parts:
                if p not in curr["_children"]:
                    curr["_children"][p] = {"_children": {}, "_articles": []}
                curr = curr["_children"][p]
            curr["_articles"].append(url)
            
        root = self.sample_tree.invisibleRootItem()
        self._add_items(root, root_data, "/", patterns, allowed_paths)
        self.sample_tree.expandToDepth(2)

    def _add_items(self, parent, data, current_path, patterns, allowed):
        for name, sub_data in sorted(data["_children"].items()):
            clean = name.strip("/")
            new_path = f"{current_path}{clean}/"
            
            # Check if this folder has any allowed articles
            def has_allowed(d, pth):
                if any(pth.startswith(a) for a in allowed): return True
                for c_name, c_data in d["_children"].items():
                    if has_allowed(c_data, f"{pth}{c_name.strip('/')}/"): return True
                return False
                
            if not has_allowed(sub_data, new_path) and not any(new_path.startswith(a) for a in allowed):
                continue
            
            item = QTreeWidgetItem(parent)
            item.setText(0, f"📁 /{clean}")
            item.setData(0, Qt.UserRole, new_path)
            
            if new_path in patterns:
                item.setForeground(0, Qt.blue)
                item.setText(0, f"{item.text(0)} [Pattern]")
                
            self._add_items(item, sub_data, new_path, patterns, allowed)
            
        # Articles
        matched = []
        rem = []
        pat = patterns.get(current_path)
        if pat:
            for url in data["_articles"]:
                slug = urlparse(url).path.rstrip('/').split('/')[-1] or "index"
                if re.match(pat, slug): matched.append(url)
                else: rem.append(url)
        else:
            rem = data["_articles"]
            
        if matched:
            grp = QTreeWidgetItem(parent)
            grp.setText(0, f"📂 [Pattern Group: {pat}]")
            grp.setForeground(0, Qt.blue)
            for u in matched: self._add_art(grp, u)
            
        for u in rem: self._add_art(parent, u)

    def _add_art(self, parent, url):
        slug = urlparse(url).path.rstrip('/').split('/')[-1] or "index"
        item = QTreeWidgetItem(parent)
        item.setText(0, f"📄 {slug}")
        item.setData(0, Qt.UserRole, url)

    def update_button(self):
        item = self.sample_tree.currentItem()
        if item and item.data(0, Qt.UserRole) and not str(item.data(0, Qt.UserRole)).endswith("/"):
            self.btn_load.setEnabled(True)
            self.btn_load.setStyleSheet("padding: 10px; background-color: #2196F3; color: white; font-weight: bold; border: none;")
        else:
            self.btn_load.setEnabled(False)
            self.btn_load.setStyleSheet("padding: 10px; background-color: #f0f0f0; color: #999; border: 1px solid #ccc;")

    def on_context_menu(self, pos):
        item = self.sample_tree.itemAt(pos)
        if not item: return
        
        path_or_url = item.data(0, Qt.UserRole)
        if not path_or_url: return
        
        menu = QMenu()
        block_act = menu.addAction("Block this Path/Article")
        action = menu.exec_(self.sample_tree.mapToGlobal(pos))
        
        if action == block_act:
            if not str(path_or_url).endswith("/"):
                # It's an article, block its exact path
                path = urlparse(path_or_url).path
                self.parent.on_block_path_from_samples(path)
            else:
                self.parent.on_block_path_from_samples(path_or_url)

    def on_load(self):
        self.btn_load.setEnabled(False)
        self.btn_load.setText("· Analyzing HTML... ·")
        self.parent.on_load_sample()
