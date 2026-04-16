from AnyQt.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QTreeWidget, QTreeWidgetItem, QPushButton, QMenu
from AnyQt.QtCore import Qt, QPoint
from Orange.widgets import gui
from urllib.parse import urlparse

class StepSamples(QWidget):
    def __init__(self, parent):
        super().__init__(); self.parent = parent; layout = QVBoxLayout(self)
        layout.addWidget(QLabel("<h2>STEP 3: Select Training Article</h2>"))
        
        # Legend Box
        legend = gui.widgetBox(self, "Scraper logic preview")
        legend.layout().addWidget(QLabel(
            "Based on your selections in Step 2:<br>"
            "🟢 <b>Article Target</b> folders provide the primary articles below.<br>"
            "🔴 <b>Blocked</b> folders and unselected paths are hidden.<br>"
            "<br><small>Articles below are 🟠 <b>Temporary Samples</b> used only for training.</small>"
        ))
        layout.addWidget(legend)
        
        self.sample_tree = QTreeWidget()
        self.sample_tree.setHeaderHidden(True)
        self.sample_tree.setIndentation(20)
        self.sample_tree.setAlternatingRowColors(True)
        self.sample_tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.sample_tree.customContextMenuRequested.connect(self.on_context_menu)
        self.sample_tree.setStyleSheet("""
            QTreeWidget { border: 1px solid #ddd; border-radius: 4px; background-color: white; }
            QTreeWidget::item { padding: 6px; border-bottom: 1px solid #f0f0f0; }
            QTreeWidget::item:selected { background-color: #e3f2fd; color: #1976d2; font-weight: bold; }
        """)
        layout.addWidget(self.sample_tree)
        
        btns = QHBoxLayout()
        btns.addWidget(QPushButton("< Back", clicked=lambda: self.parent.go_to(1)))
        self.btn_load = QPushButton("· Load Selected Article ·")
        self.btn_load.setStyleSheet("background-color: #2196F3; color: white; font-weight: bold; padding: 12px; border-radius: 5px;")
        self.btn_load.clicked.connect(self.on_load)
        btns.addWidget(self.btn_load); layout.addLayout(btns)

    def on_context_menu(self, pos: QPoint):
        item = self.sample_tree.itemAt(pos)
        if not item: return
        
        # Canonical path or URL is stored in UserRole
        triggered_data = item.data(0, Qt.UserRole)
        if not triggered_data: return
        
        # If it's a URL (article), convert to path for blocking
        if triggered_data.startswith("http"):
            triggered_path = urlparse(triggered_data).path
        else:
            triggered_path = triggered_data

        menu = QMenu()
        act = menu.addAction(f"Block path: {triggered_path}")
        
        action = menu.exec_(self.sample_tree.mapToGlobal(pos))
        if action == act:
            self.parent.on_block_path_from_samples(triggered_path)

    def populate_tree(self, articles, allowed_prefixes):
        """Builds a hierarchical tree of articles based on the path structure."""
        self.sample_tree.clear()
        if not articles: return
        
        root_data = {"_articles": [], "_children": {}}
        
        for art in articles:
            full_path = urlparse(art).path
            
            # Find the best allowed prefix (folder marked 🟢)
            best_prefix = ""
            for pref in allowed_prefixes:
                # Prefix check must be careful with trailing slashes
                # e.g. /a/ should match /a/123/slug
                p_check = pref if pref.endswith("/") else pref + "/"
                if full_path.startswith(p_check) and len(pref) > len(best_prefix):
                    best_prefix = pref
            
            if best_prefix:
                # FLATTENING LOGIC: Treat everything after 🟢 folder as a single slug
                folder_path_str = best_prefix.strip("/")
                folder_parts = folder_path_str.split("/") if folder_path_str else []
                
                # Slug is the REMAINDER of the path
                slug = full_path[len(best_prefix):].strip("/")
                if not slug: slug = "index"
                
                curr = root_data
                for p in folder_parts:
                    if p not in curr["_children"]:
                        curr["_children"][p] = {"_articles": [], "_children": {}}
                    curr = curr["_children"][p]
                
                curr["_articles"].append((art, slug))
            else:
                # Fallback: Traditional nested structure
                path = full_path.strip("/")
                parts = path.split("/") if path else []
                curr = root_data
                for i, p in enumerate(parts):
                    if i == len(parts) - 1:
                        curr["_articles"].append((art, p or "index"))
                    else:
                        if p not in curr["_children"]:
                            curr["_children"][p] = {"_articles": [], "_children": {}}
                        curr = curr["_children"][p]
            
        # Prune empty branches first
        def prune(node):
            child_keys = list(node["_children"].keys())
            for k in child_keys:
                prune(node["_children"][k])
                if not node["_children"][k]["_articles"] and not node["_children"][k]["_children"]:
                    del node["_children"][k]
        
        prune(root_data)
        if not root_data["_articles"] and not root_data["_children"]: return

        # Compress only folders that have one child AND no articles
        compressed_root = self._compress_dict(root_data)
        self._add_items(self.sample_tree.invisibleRootItem(), compressed_root, "/")
        self.sample_tree.expandToDepth(0)

    def _compress_dict(self, data):
        new_children = {}
        for k, v in data["_children"].items():
            v = self._compress_dict(v)
            if len(v["_children"]) == 1 and not v["_articles"]:
                ck = list(v["_children"].keys())[0]
                new_children[f"{k}/{ck}"] = v["_children"][ck]
            else:
                new_children[k] = v
        data["_children"] = new_children
        return data

    def _add_items(self, parent_item, data, current_path):
        from AnyQt.QtGui import QColor
        # 1. Add Folders (Children)
        for name, sub_data in sorted(data["_children"].items()):
            clean_name = name.strip("/")
            if current_path == "/":
                folder_path = f"/{clean_name}/"
            else:
                folder_path = f"{current_path.rstrip('/')}/{clean_name}/"
            
            folder_item = QTreeWidgetItem(parent_item)
            folder_item.setText(0, f"📁 /{clean_name}")
            folder_item.setForeground(0, Qt.gray)
            folder_item.setData(0, Qt.UserRole, folder_path)
            folder_item.setFlags(folder_item.flags() | Qt.ItemIsSelectable)
            self._add_items(folder_item, sub_data, folder_path)
            
        # 2. Add Articles (Orange terminal samples)
        # Articles in data["_articles"] are now (url, display_name) tuples
        for url, display_name in data["_articles"]:
            art_item = QTreeWidgetItem(parent_item)
            art_item.setText(0, f"📄 {display_name}")
            art_item.setForeground(0, QColor("#EF6C00")) # Dark Orange
            art_item.setToolTip(0, url)
            art_item.setData(0, Qt.UserRole, url)
            art_item.setFlags(art_item.flags() | Qt.ItemIsSelectable)

    def on_load(self):
        item = self.sample_tree.currentItem()
        if not item or not item.data(0, Qt.UserRole):
            from AnyQt.QtWidgets import QMessageBox
            QMessageBox.warning(self, "Selection Required", "Please select an article file (📄), not a folder.")
            return
        
        data = item.data(0, Qt.UserRole)
        if not data.startswith("http"):
            from AnyQt.QtWidgets import QMessageBox
            QMessageBox.warning(self, "Selection Required", "Please select an article file (📄), not a folder.")
            return
            
        self.parent.on_load_sample(data)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.on_load()
        else:
            super().keyPressEvent(event)
