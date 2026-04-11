from AnyQt.QtWidgets import QWidget, QVBoxLayout, QStackedWidget, QRadioButton, QMessageBox, QLabel
from AnyQt.QtCore import Qt
import json
from urllib.parse import urlparse

# Import modular steps
from Addons.Czech_journals.widgets.smart_scraper.learning_tab.step_1_discovery import StepDiscovery
from Addons.Czech_journals.widgets.smart_scraper.learning_tab.step_2_tree import StepTree
from Addons.Czech_journals.widgets.smart_scraper.learning_tab.step_3_samples import StepSamples
from Addons.Czech_journals.widgets.smart_scraper.learning_tab.step_4_metadata import StepMetadata
from Addons.Czech_journals.widgets.smart_scraper.learning_tab.step_7_finalize import StepFinalize
from Addons.Czech_journals.widgets.smart_scraper.learning_tab.step_8_gallery import StepGallery

# Import dialogs
from Addons.Czech_journals.widgets.smart_scraper.learning_tab.dialogs import RefineFieldDialog, VerificationGallery

from Addons.Czech_journals.widgets.smart_scraper.orchestrator import is_link_valid, find_selector_in_html

class LearningTab(QWidget):
    def __init__(self, parent_tab, main_widget):
        super().__init__(parent_tab)
        self.main = main_widget
        self.main_layout = QVBoxLayout(self)
        self.setLayout(self.main_layout)
        
        self.stack = QStackedWidget()
        self.main_layout.addWidget(self.stack)
        
        # State
        self.discovered_links = []
        self.filtered_articles = []
        self.training_html = ""
        self.pending_rules = {}
        self.current_candidates = {}
        self.test_map = {}
        self.active_article_url = None
        
        # Initialize Modular Steps
        self.step_discovery = StepDiscovery(self); self.stack.addWidget(self.step_discovery)
        self.step_tree = StepTree(self); self.stack.addWidget(self.step_tree)
        self.step_samples = StepSamples(self); self.stack.addWidget(self.step_samples)
        self.step_title = StepMetadata(self, "title"); self.stack.addWidget(self.step_title)
        self.step_author = StepMetadata(self, "author"); self.stack.addWidget(self.step_author)
        self.step_date = StepMetadata(self, "date"); self.stack.addWidget(self.step_date)
        self.step_finalize = StepFinalize(self); self.stack.addWidget(self.step_finalize)
        self.step_gallery = StepGallery(self); self.stack.addWidget(self.step_gallery)
        self._reset_headers()

    def _reset_headers(self):
        self.step_title.header_label.setText("<h2>STEP 4: Identify TITLE</h2>")
        self.step_author.header_label.setText("<h2>STEP 5: Identify AUTHOR</h2>")
        self.step_date.header_label.setText("<h2>STEP 6: Identify DATE</h2>")

    def go_to(self, index): self.stack.setCurrentIndex(index)

    def on_start_discovery(self, url):
        self.active_article_url = None
        self.discovered_links = []
        self.filtered_articles = []
        self.test_map = {}
        self.main.start_discovery(url)

    def on_discovery_complete(self, grouped):
        self.step_discovery.btn_discover.setEnabled(True)
        self.step_discovery.btn_discover.setText("· Start Discovery ·")
        self.discovered_links = [url for urls in grouped.values() for url in urls]
        if self.discovered_links:
            self._build_tree()
            self.go_to(1)

    def on_confirm_links(self):
        from Addons.Czech_journals.widgets.smart_scraper.orchestrator import get_link_priority
        url = self.step_discovery.url_input.text().strip()
        if not url.startswith("http"): url = "https://" + url
        hp_netloc = urlparse(url).netloc
        
        # Site data for the priority check
        rules = {
            "allowed_path_prefixes": self.pending_rules.get("allowed_path_prefixes", []),
            "traversal_path_prefixes": self.pending_rules.get("traversal_path_prefixes", []),
            "blocked_path_prefixes": self.pending_rules.get("blocked_path_prefixes", [])
        }
        
        # ONLY links that resolve to 'primary' (Article Target) make it to Step 3
        self.filtered_articles = [
            l for l in self.discovered_links 
            if get_link_priority(l, rules, hp_netloc) == 'primary'
        ]
        
        self.step_samples.populate_tree(self.filtered_articles, self.pending_rules.get("allowed_path_prefixes", []))
        self.go_to(2)

    def on_load_sample(self, url=None):
        if not url:
            item = self.step_samples.sample_tree.currentItem()
            url = item.data(0, Qt.UserRole) if item else None
        if url: 
            self.active_article_url = url
            self._reset_headers()
            self._clear_metadata_steps()
            self.main.start_training_worker(url)
            self.go_to(3)

    def _clear_metadata_steps(self):
        for cat in ["title", "author", "date"]:
            step = self._get_step_widget(cat)
            for i in reversed(range(step.vbox.count())):
                it = step.vbox.itemAt(i)
                if it and it.widget(): it.widget().setParent(None)
            step.search_edit.clear()

    def on_training_data_ready(self, candidates, html):
        self.current_candidates = candidates
        self.training_html = html
        for cat in ["title", "author", "date"]:
            self._populate_metadata_page(cat)

    def _get_step_widget(self, cat):
        return {"title": self.step_title, "author": self.step_author, "date": self.step_date}.get(cat)

    def _populate_metadata_page(self, cat):
        step = self._get_step_widget(cat); grp = step.group; vbox = step.vbox
        for i in reversed(range(vbox.count())): 
            it = vbox.itemAt(i)
            if it and it.widget(): it.widget().setParent(None)
            
        cands = self.current_candidates.get(cat, [])
        if cat != "date":
            cands = sorted(cands, key=lambda x: len(x['text']))
            
        from AnyQt.QtWidgets import QFrame, QHBoxLayout
        
        for i, c in enumerate(cands):
            if len(c['text']) > 1000: continue
            
            # Container for the candidate row
            frame = QFrame()
            row = QHBoxLayout(frame)
            row.setContentsMargins(5, 2, 5, 2)
            
            raw_val = c['text']
            main_val = raw_val
            source_context = ""
            
            if cat == "date" and " (from: " in raw_val:
                parts = raw_val.split(" (from: ")
                main_val = parts[0]
                source_context = parts[1][:-1]
            
            rb = QRadioButton()
            rb.setProperty("selector", c['selector'])
            rb.setText("") # Text is handled by labels for better alignment
            grp.addButton(rb, i)
            row.addWidget(rb)
            
            lbl_main = QLabel(f"<b>{main_val}</b>")
            lbl_main.setMinimumWidth(150)
            row.addWidget(lbl_main)
            
            if source_context:
                lbl_src = QLabel(f"<font color='gray'>[{source_context}]</font>")
                row.addWidget(lbl_src)
            
            row.addStretch()
            
            # Styling the row
            if c.get("is_formatted"):
                lbl_main.setStyleSheet("color: #2E7D32;") # Success Green
            
            frame.setStyleSheet("border-bottom: 1px solid #f0f0f0;")
            vbox.addWidget(frame)
            
        none = QRadioButton("Skip / None of these")
        grp.addButton(none, -1)
        vbox.addWidget(none)
        vbox.addStretch()

    def on_view_page(self):
        if self.active_article_url:
            self.main.start_visible_browser(self.active_article_url)

    def on_manual_search(self, cat):
        step = self._get_step_widget(cat); text = step.search_edit.text().strip()
        if not text: return
        candidates = find_selector_in_html(self.training_html, text)
        if candidates:
            grp = step.group; vbox = step.vbox
            for c in sorted(candidates, key=lambda x: len(x['text'])):
                if len(c['text']) > 1000: continue
                rb = QRadioButton(c['text']); rb.setProperty("selector", c['selector'])
                rb.setStyleSheet("QRadioButton { font-weight: bold; color: #2196F3; padding: 5px; } QRadioButton::indicator { subcontrol-origin: padding; subcontrol-position: top left; margin-top: 5px; }")
                grp.addButton(rb, 1000 + len(grp.buttons()))
                vbox.insertWidget(0, rb)
                rb.setChecked(True)

    def on_refine_click(self, cat):
        step = self._get_step_widget(cat); grp = step.group; btn = grp.checkedButton()
        if not btn or grp.checkedId() == -1: return
        dlg = RefineFieldDialog(cat, btn.text(), self)
        if dlg.exec_():
            data = dlg.get_data(); selector = btn.property("selector")
            if data["split_char"]:
                self.pending_rules[f"{cat}_split_char"] = data["split_char"]
                self.pending_rules[f"{cat}_split_index"] = data["split_index"]
            vbox = step.vbox
            new_rb = QRadioButton(f"[REFINED] <b>{data['text']}</b>")
            new_rb.setProperty("selector", selector)
            new_rb.setStyleSheet("QRadioButton { color: #2196F3; font-weight: bold; padding: 5px; } QRadioButton::indicator { subcontrol-origin: padding; subcontrol-position: top left; margin-top: 5px; }")
            grp.addButton(new_rb, 2000 + len(grp.buttons()))
            vbox.insertWidget(0, new_rb)
            new_rb.setChecked(True)

    def on_metadata_next(self, cat):
        idx = self.stack.currentIndex() + 1
        self.go_to(idx)
        if idx == 6: # Step 7 index
            self._update_recap()

    def _update_recap(self):
        rules = self.pending_rules.copy()
        summary_vals = {}
        
        for cat in ["title", "author", "date"]:
            step = self._get_step_widget(cat)
            grp = step.group
            btn = grp.checkedButton()
            if btn and grp.checkedId() != -1:
                rules[f"{cat}_selector"] = btn.property("selector")
                
                # Extract text from the row's labels since the button text is empty
                # The button is inside a row layout in a frame
                parent_frame = btn.parent()
                if parent_frame:
                    labels = parent_frame.findChildren(QLabel)
                    if labels:
                        # First label is our <b>Value</b>
                        val = labels[0].text().replace("<b>","").replace("</b>","")
                        summary_vals[cat] = val
            else:
                summary_vals[cat] = "Default / Skip"
        
        sum_text = "<h3>Summary</h3><ul>"
        for cat in ["title", "author", "date"]:
            val = summary_vals.get(cat, "Default")
            if len(val) > 100: val = val[:97] + "..."
            sum_text += f"<li><b>{cat.capitalize()}:</b> {val}</li>"
            
        sum_text += f"<li><b>Folders:</b> {len(rules.get('allowed_path_prefixes', []))} article targets</li></ul>"
        self.step_finalize.recap_label.setText(sum_text)
        self.step_finalize.recap_tech.setPlainText(json.dumps(rules, indent=4))

    def on_block_path_from_samples(self, path):
        if "blocked_path_prefixes" not in self.pending_rules: self.pending_rules["blocked_path_prefixes"] = []
        if path not in self.pending_rules["blocked_path_prefixes"]:
            self.pending_rules["blocked_path_prefixes"].append(path)
            self.main.log(f"Manual block from Step 3: {path}")
            
            # Remove from allowed to maintain consistency
            if path in self.pending_rules.get("allowed_path_prefixes", []):
                self.pending_rules["allowed_path_prefixes"].remove(path)
            
            # Re-filter and re-populate
            from Addons.Czech_journals.widgets.smart_scraper.orchestrator import get_link_priority
            url = self.step_discovery.url_input.text().strip()
            if not url.startswith("http"): url = "https://" + url
            hp_netloc = urlparse(url).netloc
            
            rules = {
                "allowed_path_prefixes": self.pending_rules.get("allowed_path_prefixes", []),
                "traversal_path_prefixes": self.pending_rules.get("traversal_path_prefixes", []),
                "blocked_path_prefixes": self.pending_rules.get("blocked_path_prefixes", [])
            }
            
            self.filtered_articles = [
                l for l in self.discovered_links 
                if get_link_priority(l, rules, hp_netloc) == 'primary'
            ]
            self.step_samples.populate_tree(self.filtered_articles, self.pending_rules.get("allowed_path_prefixes", []))

    def on_test_setup(self):
        from Addons.Czech_journals.widgets.smart_scraper.orchestrator import get_link_priority
        self.main.log("=== STARTING TEST SETUP ===")
        rules = self.pending_rules.copy()
        for cat in ["title", "author", "date"]:
            grp = self._get_step_widget(cat).group
            btn = grp.checkedButton()
            if btn and grp.checkedId() != -1: rules[f"{cat}_selector"] = btn.property("selector")
        
        target_prefixes = self.pending_rules.get("allowed_path_prefixes", [])
        if not target_prefixes:
            self.main.log("FAIL: No targets selected.")
            QMessageBox.warning(self, "No Targets", "No article target folders selected.")
            return
            
        self.main.log(f"Testing prefixes: {target_prefixes}")
        url = self.step_discovery.url_input.text().strip()
        if not url.startswith("http"): url = "https://" + url
        hp_netloc = urlparse(url).netloc
        
        def path_matches_prefix(p, prefix):
            pre = prefix.rstrip("/")
            if not pre: return True
            return p == pre or p.startswith(pre + "/")

        self.test_map = {}
        used_arts = set()
        
        for p in target_prefixes:
            self.main.log(f"Finding samples for: {p}")
            branch_candidates = []
            for art in self.discovered_links:
                if art in used_arts: continue
                if get_link_priority(art, rules, hp_netloc) == 'primary':
                    art_path = urlparse(art).path
                    if path_matches_prefix(art_path, p):
                        branch_candidates.append(art)
            
            self.main.log(f"Found {len(branch_candidates)} potential articles for {p}")
            if branch_candidates:
                # Pick up to 3 samples for variety/retry
                # Spread them out (start, middle, end)
                indices = [0, len(branch_candidates)//2, len(branch_candidates)-1]
                # Ensure unique and within range
                unique_indices = sorted(list(set([max(0, min(i, len(branch_candidates)-1)) for i in indices])))
                
                samples = []
                for idx in unique_indices:
                    url = branch_candidates[idx]
                    if url not in used_arts:
                        samples.append(url)
                        used_arts.add(url)
                
                # In test_map, we store the list of urls for this prefix
                self.test_map[p] = samples
                self.main.log(f"Selected {len(samples)} samples for {p}")
            else:
                self.main.log(f"WARN: No matching links for {p}")
        
        # Flatten the list of lists for the scraper
        test_links = [url for urls in self.test_map.values() for url in urls]
        if not test_links:
            self.main.log("ERROR: No valid articles to test.")
            return
            
        self.main.log(f"Dispatching test for {len(test_links)} links across {len(self.test_map)} prefixes...")
        self.step_finalize.btn_t.setEnabled(False)
        self.step_finalize.btn_t.setText("· TESTING... ·")
        self.main.start_scraping(test_links, 1, rules_override=rules)

    def on_test_finished(self, articles):
        self.step_finalize.btn_t.setEnabled(True)
        self.step_finalize.btn_t.setText("· Test Now ·")
        self.main.log(f"Test finished.")
        self.step_gallery.populate(self.test_map, articles)
        self.go_to(7)

    def on_save_all(self):
        # 1. Collect Metadata Rules (These will be our GLOBAL base)
        global_rules = {}
        for cat in ["title", "author", "date"]:
            grp = self._get_step_widget(cat).group
            btn = grp.checkedButton()
            if btn and grp.checkedId() != -1: 
                global_rules[f"{cat}_selector"] = btn.property("selector")
            
            # Carry over split rules
            for k in ["char", "index"]:
                key = f"{cat}_split_{k}"
                if key in self.pending_rules: 
                    global_rules[key] = self.pending_rules[key]

        # 2. Path Logic
        allowed = self.pending_rules.get("allowed_path_prefixes", [])
        traversal = self.pending_rules.get("traversal_path_prefixes", [])
        raw_blocked = self.pending_rules.get("blocked_path_prefixes", [])
        
        minimal_blocked = []
        for b in raw_blocked:
            if any(b.startswith(a) and b != a for a in (allowed + traversal)):
                minimal_blocked.append(b)
        
        # 3. Assemble final site knowledge object
        rules = global_rules.copy() # The global base
        rules["allowed_path_prefixes"] = allowed
        rules["traversal_path_prefixes"] = traversal
        rules["blocked_path_prefixes"] = minimal_blocked
        rules["path_patterns"] = self.pending_rules.get("path_patterns", {}) 
        rules["friendly_name"] = self.step_gallery.name_input.text().strip() or self.step_finalize.name_input.text().strip() or "New Source"
        
        # 4. Handle Section Overrides
        # If we trained on a specific branch, save those rules as an override too
        overrides = {}
        if self.active_article_url:
            path = urlparse(self.active_article_url).path
            best_prefix = None
            for a in allowed:
                if path.startswith(a):
                    if not best_prefix or len(a) > len(best_prefix): best_prefix = a
            
            if best_prefix:
                overrides[best_prefix] = global_rules.copy() # Mirror global to this specific section
                self.main.log(f"Established Section Override for: {best_prefix}")
        
        rules["overrides"] = overrides
        
        url = self.step_discovery.url_input.text().strip()
        if not url.startswith("http"): url = "https://" + url
        self.main.orch.update_site_data(url, rules)
        
        # Cleanup and Navigate
        self.discovered_links = []
        self.filtered_articles = []
        self.training_html = ""
        self.pending_rules = {}
        self.current_candidates = {}
        self.test_map = {}
        self.active_article_url = None
        self.step_discovery.url_input.clear()
        self.main.refresh_all_tabs()
        self.main.tabs_widget.setCurrentIndex(3)
        self.go_to(0)

    def on_block_path_from_gallery(self, path):
        if "blocked_path_prefixes" not in self.pending_rules: self.pending_rules["blocked_path_prefixes"] = []
        if path not in self.pending_rules["blocked_path_prefixes"]:
            self.pending_rules["blocked_path_prefixes"].append(path)
            self.main.log(f"Added {path} to blacklist.")
            if path in self.pending_rules.get("allowed_path_prefixes", []):
                self.pending_rules["allowed_path_prefixes"].remove(path)
            QMessageBox.information(self, "Path Blocked", f"The path {path} has been blacklisted.")

    def _build_tree(self):
        from AnyQt.QtWidgets import QTreeWidgetItem
        from Addons.Czech_journals.widgets.smart_scraper.orchestrator import detect_slug_patterns
        self.step_tree.tree.clear()
        
        # Detect patterns for UI highlighting (Visual only)
        patterns = detect_slug_patterns(self.discovered_links)
        self.pending_rules["path_patterns"] = patterns 
        
        # Structure: { name: { "_children": {}, "_articles": [] } }
        root_data = {"_children": {}, "_articles": []}
        
        for l in self.discovered_links:
            path = urlparse(l).path
            parts = [s for s in path.split('/') if s]
            
            curr = root_data
            for i, p in enumerate(parts):
                if i == len(parts) - 1:
                    # Article slug
                    curr["_articles"].append(l)
                else:
                    if p not in curr["_children"]: curr["_children"][p] = {"_children": {}, "_articles": []}
                    curr = curr["_children"][p]
        
        self._add_tree_items(self.step_tree.tree.invisibleRootItem(), root_data, "", patterns)
        self.step_tree.tree.collapseAll()

    def _add_tree_items(self, parent, data, current_path, patterns):
        from AnyQt.QtWidgets import QTreeWidgetItem
        from AnyQt.QtGui import QColor
        
        # Ensure current_path starts with / and doesn't end with double //
        base_path = "/" + current_path.strip("/")
        if base_path != "/": base_path += "/"
        
        # 1. Add Folders
        sorted_folders = sorted(data["_children"].items())
        for k, v in sorted_folders:
            clean_k = k.strip("/")
            path = base_path + clean_k + "/"
            
            # Recursive count calculation
            def get_total_count(node_data):
                count = len(node_data["_articles"])
                for child in node_data["_children"].values():
                    count += get_total_count(child)
                return count
            
            total_count = get_total_count(v)
            
            item = QTreeWidgetItem(parent)
            # Use EditRole with int for numeric sorting
            if total_count > 0:
                item.setData(0, Qt.EditRole, total_count)
            else:
                item.setText(0, "")
                
            item.setText(1, f"📁 /{clean_k}")
            item.setData(1, Qt.UserRole, path)
            item.setData(0, Qt.UserRole, 0) # Blocked by default
            
            if path in patterns:
                item.setForeground(1, Qt.blue)
                item.setText(1, f"{item.text(1)} [Pattern Detected]")
                
            self._add_tree_items(item, v, path, patterns)
            
        # 2. Add Articles
        for url in data["_articles"]:
            parsed = urlparse(url)
            slug = parsed.path.split('/')[-1] or "index"
            
            art_item = QTreeWidgetItem(parent)
            art_item.setData(0, Qt.EditRole, 1) # Numeric 1
            art_item.setText(1, f"📄 {slug}")
            art_item.setData(1, Qt.UserRole, "article_node")
            art_item.setData(0, Qt.UserRole, 0)
            art_item.setToolTip(1, url)
            
            art_item.setForeground(1, QColor("#f44336"))
            font = art_item.font(1); font.setStrikeOut(True); art_item.setFont(1, font)
