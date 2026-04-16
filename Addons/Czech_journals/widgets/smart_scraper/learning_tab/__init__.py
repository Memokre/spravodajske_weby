from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QStackedWidget, 
    QRadioButton, QMessageBox, QFrame, QPushButton, QTreeWidgetItem
)
from AnyQt.QtCore import Qt
from AnyQt.QtGui import QColor
import json
import re
from datetime import datetime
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

from Addons.Czech_journals.widgets.smart_scraper.orchestrator import (
    is_link_valid, find_selector_in_html, get_link_priority, detect_slug_patterns
)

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
        
        # AUTHOR STEP: Enable Multi-select (non-exclusive)
        self.step_author = StepMetadata(self, "author")
        self.step_author.group.setExclusive(False)
        self.stack.addWidget(self.step_author)
        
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
        self.go_to(2)

    def on_load_sample(self, url=None):
        if not url:
            item = self.step_samples.sample_tree.currentItem()
            url = item.data(0, Qt.UserRole) if item else None
        if url: 
            self.active_article_url = url
            self.main.log(f"<b>IDENTIFYING METADATA...</b>")
            self.main.log("This might take a few moments as we analyze the HTML structure.")
            self._reset_headers()
            self._clear_metadata_steps()
            self.main.start_training_worker(url)
            self.go_to(3)

    def _clear_metadata_steps(self):
        for cat in ["title", "author", "date"]:
            self._get_step_widget(cat).clear()

    def on_training_data_ready(self, candidates, html):
        self.current_candidates = candidates
        self.training_html = html
        self.main.log("=== METADATA IDENTIFICATION FINISHED ===")
        for cat in ["title", "author", "date"]:
            count = len(candidates.get(cat, []))
            self.main.log(f"-> {cat.upper()}: Found {count} candidates.")
            self._populate_metadata_page(cat)

    def _get_step_widget(self, cat):
        return {"title": self.step_title, "author": self.step_author, "date": self.step_date}.get(cat)

    def _add_candidate_row(self, cat, text, selector, is_formatted=False, is_manual=False, is_refined=False, insert_at_top=False, snippet=None):
        step = self._get_step_widget(cat)
        grp = step.group
        vbox = step.vbox
        main_val = " ".join(text.split())
        source_context = ""
        if cat == "date" and " (from: " in text:
            parts = text.split(" (from: ")
            main_val = parts[0].strip()
            source_context = parts[1][:-1]
        frame = QFrame()
        frame.setObjectName("CandidateCard")
        outer_vbox = QVBoxLayout(frame); outer_vbox.setContentsMargins(0, 0, 0, 0); outer_vbox.setSpacing(0)
        content_widget = QWidget(); row = QHBoxLayout(content_widget); row.setContentsMargins(10, 8, 10, 8); row.setSpacing(10)
        rb = QRadioButton(); rb.setProperty("selector", selector); rb.setProperty("raw_text", main_val); rb.setText("")
        grp.addButton(rb, 1000 + len(grp.buttons())); row.addWidget(rb)
        display_text = main_val
        if " >> join: " in selector: display_text = f"[JOINED] {main_val}"
        elif is_refined: display_text = f"[REFINED] {main_val}"
        elif is_manual: display_text = f"[MANUAL] {main_val}"
        lbl_main = QLabel(display_text); lbl_main.setWordWrap(True); lbl_main.setStyleSheet("font-weight: bold; font-size: 11pt; color: #333;"); row.addWidget(lbl_main, 1)
        if source_context:
            lbl_src = QLabel(f"Source: {source_context}"); lbl_src.setStyleSheet("color: #757575; font-style: italic; font-size: 9pt;"); row.addWidget(lbl_src)
        if snippet:
            btn_snippet = QPushButton("</>"); btn_snippet.setFixedSize(24, 24); btn_snippet.setToolTip("Show HTML Snippet")
            btn_snippet.setStyleSheet("background: transparent; color: #999; border: 1px solid #ddd; border-radius: 12px;")
            snippet_box = QLabel(f"<code>{snippet.replace('<', '&lt;').replace('>', '&gt;')}</code>")
            snippet_box.setWordWrap(True); snippet_box.setStyleSheet("background: #333; color: #eee; padding: 10px; font-family: monospace; font-size: 9pt; border-radius: 4px; margin: 5px 10px 10px 10px;"); snippet_box.setVisible(False)
            def toggle_snippet(checked, box=snippet_box): box.setVisible(not box.isVisible())
            btn_snippet.clicked.connect(toggle_snippet); row.addWidget(btn_snippet)
        outer_vbox.addWidget(content_widget)
        if snippet: outer_vbox.addWidget(snippet_box)
        if is_formatted: frame.setStyleSheet("#CandidateCard { background-color: #E8F5E9; border: 1px solid #A5D6A7; border-radius: 4px; margin-bottom: 4px; }")
        elif is_manual or is_refined or " >> join: " in selector: frame.setStyleSheet("#CandidateCard { background-color: #E3F2FD; border: 1px solid #90CAF9; border-radius: 4px; margin-bottom: 4px; }")
        else: frame.setStyleSheet("#CandidateCard { background-color: #f9f9f9; border: 1px solid #e0e0e0; border-radius: 4px; margin-bottom: 4px; }")
        if insert_at_top: vbox.insertWidget(0, frame)
        else: vbox.addWidget(frame)
        return rb

    def _populate_metadata_page(self, cat):
        step = self._get_step_widget(cat); step.clear()
        cands = self.current_candidates.get(cat, [])
        if not cands:
            no_data = QLabel(f"No {cat} candidates found automatically."); no_data.setStyleSheet("color: #f44336; font-style: italic; padding: 10px;"); step.vbox.addWidget(no_data)
        else:
            if cat != "date": cands = sorted(cands, key=lambda x: len(x['text']))
            first_rb = None
            for i, c in enumerate(cands):
                if len(c['text']) > 1000: continue
                rb = self._add_candidate_row(cat, c['text'], c['selector'], is_formatted=c.get('is_formatted', False), snippet=c.get('snippet'))
                if not first_rb: first_rb = rb
                if c.get('is_formatted'): rb.setChecked(True)
            if first_rb and not step.group.checkedButton(): first_rb.setChecked(True)
        skip_frame = QFrame(); skip_row = QHBoxLayout(skip_frame); none = QRadioButton("Skip / Manual Override"); none.setStyleSheet("font-weight: normal; color: #666;"); step.group.addButton(none, -1); skip_row.addWidget(none); skip_row.addStretch(); step.vbox.addWidget(skip_frame); step.vbox.addStretch()

    def on_view_page(self):
        if self.active_article_url: self.main.start_visible_browser(self.active_article_url)

    def on_manual_search(self, cat):
        step = self._get_step_widget(cat); text = step.search_edit.text().strip()
        if not text: return
        self.main.log(f"Manual search for '{text}' in {cat}...")
        limit = 50 if cat in ["author", "date"] else 100
        candidates = find_selector_in_html(self.training_html, text); valid_cands = [c for c in candidates if len(c['text']) <= limit]
        if valid_cands:
            self.main.log(f"Manual search found {len(valid_cands)} matches (filtered by length).")
            for c in sorted(valid_cands, key=lambda x: len(x['text']), reverse=True):
                self._add_candidate_row(cat, c['text'], c['selector'], is_manual=True, insert_at_top=True, snippet=c.get('snippet'))
            self.main.log("Manual items added to the top. Please select one to use it.")
        else:
            if not candidates: QMessageBox.warning(self, "No Results", f"The text '{text}' was not found in the HTML source.")
            else: QMessageBox.warning(self, "Results Filtered", f"Found matches, but they exceeded the {limit} char limit for {cat}.")

    def on_refine_click(self, cat):
        step = self._get_step_widget(cat); grp = step.group; btn = grp.checkedButton()
        if not btn or grp.checkedId() == -1: return
        raw_text = btn.property("raw_text") or ""
        dlg = RefineFieldDialog(cat, raw_text, self)
        if dlg.exec_():
            data = dlg.get_data(); selector = btn.property("selector")
            if data["split_char"]: self.pending_rules[f"{cat}_split_char"] = data["split_char"]; self.pending_rules[f"{cat}_split_index"] = data["split_index"]
            rb = self._add_candidate_row(cat, data['text'], selector, is_refined=True, insert_at_top=True); rb.setChecked(True)

    def on_metadata_next(self, cat):
        idx = self.stack.currentIndex() + 1; self.go_to(idx)
        if idx == 6: self._update_recap()

    def _update_recap(self):
        rules = self.pending_rules.copy(); summary_vals = {}
        for cat in ["title", "author", "date"]:
            step = self._get_step_widget(cat); grp = step.group
            if cat == "author":
                checked_btns = [b for b in grp.buttons() if b.isChecked() and grp.id(b) != -1]
                if checked_btns:
                    rules[f"{cat}_selector"] = " || ".join([b.property("selector") for b in checked_btns])
                    texts = []
                    for b in checked_btns:
                        parent_frame = b.parent()
                        if parent_frame:
                            labels = parent_frame.findChildren(QLabel)
                            if labels:
                                val = labels[0].text()
                                for prefix in ["[MANUAL] ", "[REFINED] ", "[JOINED] "]:
                                    if val.startswith(prefix): val = val[len(prefix):]
                                texts.append(val)
                    summary_vals[cat] = ", ".join(texts)
                else: summary_vals[cat] = "Default / Skip"
            else:
                btn = grp.checkedButton()
                if btn and grp.checkedId() != -1:
                    rules[f"{cat}_selector"] = btn.property("selector"); parent_frame = btn.parent()
                    if parent_frame:
                        labels = parent_frame.findChildren(QLabel)
                        if labels:
                            val = labels[0].text()
                            for prefix in ["[MANUAL] ", "[REFINED] ", "[JOINED] "]:
                                if val.startswith(prefix): val = val[len(prefix):]
                            summary_vals[cat] = val
                else: summary_vals[cat] = "Default / Skip"
        sum_text = "<h3>Summary</h3><ul>"
        for cat in ["title", "author", "date"]:
            val = summary_vals.get(cat, "Default"); val = val[:97] + "..." if len(val) > 100 else val
            sum_text += f"<li><b>{cat.capitalize()}:</b> {val}</li>"
        sum_text += f"<li><b>Folders:</b> {len(rules.get('allowed_path_prefixes', []))} article targets</li></ul>"
        self.step_finalize.recap_label.setText(sum_text); self.step_finalize.recap_tech.setPlainText(json.dumps(rules, indent=4))

    def _build_tree(self):
        self.step_tree.tree.clear(); url = self.step_discovery.url_input.text().strip()
        if not url.startswith("http"): url = "https://" + url
        base_netloc = urlparse(url).netloc; patterns = detect_slug_patterns(self.discovered_links, url); self.pending_rules["path_patterns"] = patterns 
        root_data = {"_children": {}, "_articles": []}
        for l in self.discovered_links:
            parsed = urlparse(l); netloc = parsed.netloc; path = parsed.path.strip("/")
            parts = []
            if netloc != base_netloc: parts.append(f"//{netloc}")
            if path: parts.extend([s for s in path.split('/') if s])
            curr = root_data
            if not parts: curr["_articles"].append(l)
            else:
                for i, p in enumerate(parts):
                    if i == len(parts) - 1: curr["_articles"].append(l)
                    else:
                        if p not in curr["_children"]: curr["_children"][p] = {"_children": {}, "_articles": []}
                        curr = curr["_children"][p]
        site_root = QTreeWidgetItem(self.step_tree.tree); site_root.setText(1, "📂 [Site Root] /"); site_root.setData(1, Qt.UserRole, "/"); site_root.setData(0, Qt.UserRole, 1); site_root.setExpanded(True); self._add_tree_items(site_root, root_data, "/", patterns)

    def _add_tree_items(self, parent, data, current_path, patterns):
        for k, v in sorted(data["_children"].items()):
            clean_k = k.strip("/")
            if k.startswith("//"):
                new_path = k + "/"
            else:
                new_path = "/" + clean_k + "/" if current_path == "/" else current_path.rstrip("/") + "/" + clean_k + "/"
            
            def get_total_count(node_data):
                count = len(node_data["_articles"])
                for child in node_data["_children"].values(): count += get_total_count(child)
                return count
            total_count = get_total_count(v); item = QTreeWidgetItem(parent)
            if total_count > 0: item.setData(0, Qt.EditRole, total_count)
            else: item.setText(0, "")
            display_name = f"📁 /{clean_k}" if not clean_k.startswith("//") else f"🌐 {clean_k}"
            item.setText(1, display_name); item.setData(1, Qt.UserRole, new_path); item.setData(0, Qt.UserRole, 0)
            if new_path in patterns: item.setForeground(1, Qt.blue); item.setText(1, f"{item.text(1)} [Pattern Detected]")
            self._add_tree_items(item, v, new_path, patterns)
        matched_articles = []; remaining_articles = []
        pattern = patterns.get(current_path)
        if pattern:
            for url in data["_articles"]:
                slug = urlparse(url).path.rstrip('/').split('/')[-1] if urlparse(url).path.rstrip('/') else "index"
                if re.match(pattern, slug): matched_articles.append(url)
                else: remaining_articles.append(url)
        else: remaining_articles = data["_articles"]
        if matched_articles:
            group_node = QTreeWidgetItem(parent); group_node.setText(1, f"📂 [ Pattern Group: {pattern} ]"); group_node.setForeground(1, Qt.blue); group_node.setData(1, Qt.UserRole, "pattern_group"); group_node.setData(0, Qt.UserRole, 0); group_node.setData(0, Qt.EditRole, len(matched_articles))
            for url in matched_articles: self._add_article_node(group_node, url)
        for url in remaining_articles: self._add_article_node(parent, url)

    def _add_article_node(self, parent, url):
        parsed = urlparse(url); path_clean = parsed.path.rstrip('/'); slug = path_clean.split('/')[-1] if path_clean else "index"
        art_item = QTreeWidgetItem(parent); art_item.setData(0, Qt.EditRole, 1); art_item.setText(1, f"📄 {slug}")
        art_item.setData(1, Qt.UserRole, "article_node"); art_item.setData(0, Qt.UserRole, 0)
        art_item.setToolTip(1, url); art_item.setForeground(1, QColor("#f44336"))
        font = art_item.font(1); font.setStrikeOut(True); art_item.setFont(1, font)

    def on_block_path_from_samples(self, path):
        if "blocked_path_prefixes" not in self.pending_rules: self.pending_rules["blocked_path_prefixes"] = []
        if path not in self.pending_rules["blocked_path_prefixes"]:
            self.pending_rules["blocked_path_prefixes"].append(path); self.main.log(f"Manual block from Step 3: {path}")
            if path in self.pending_rules.get("allowed_path_prefixes", []): self.pending_rules["allowed_path_prefixes"].remove(path)
            hp_netloc = urlparse(self.step_discovery.url_input.text().strip()).netloc
            rules = {"allowed_path_prefixes": self.pending_rules.get("allowed_path_prefixes", []), "traversal_path_prefixes": self.pending_rules.get("traversal_path_prefixes", []), "blocked_path_prefixes": self.pending_rules.get("blocked_path_prefixes", [])}
            self.filtered_articles = [l for l in self.discovered_links if is_link_valid(l, rules, hp_netloc)]; self.step_samples.populate_tree(self.filtered_articles, self.pending_rules.get("allowed_path_prefixes", []))

    def on_test_setup(self):
        self.main.log("=== STARTING TEST SETUP ===")
        rules = self.pending_rules.copy()
        for cat in ["title", "author", "date"]:
            grp = self._get_step_widget(cat).group
            checked_btns = [b for b in grp.buttons() if b.isChecked() and grp.id(b) != -1]
            if checked_btns:
                if cat == "author": rules[f"{cat}_selector"] = " || ".join([b.property("selector") for b in checked_btns])
                else: rules[f"{cat}_selector"] = checked_btns[0].property("selector")
        target_prefixes = self.pending_rules.get("allowed_path_prefixes", [])
        if not target_prefixes: self.main.log("FAIL: No targets selected."); QMessageBox.warning(self, "No Targets", "No article target folders selected."); return
        
        hp_url = self.step_discovery.url_input.text().strip()
        if not hp_url.startswith("http"): hp_url = "https://" + hp_url
        hp_netloc = urlparse(hp_url).netloc

        def path_matches_prefix(p, prefix):
            pre = prefix.rstrip("/"); return p == pre or p.startswith(pre + "/") if pre else True
        
        self.test_map = {}; used_arts = set()
        for p in target_prefixes:
            branch_candidates = []
            for art in self.discovered_links:
                if art in used_arts: continue
                if is_link_valid(art, rules, hp_netloc):
                    l_parsed = urlparse(art)
                    # Standard Identity logic
                    identity = f"//{l_parsed.netloc}{l_parsed.path or '/'}" if l_parsed.netloc != hp_netloc else (l_parsed.path or "/")
                    if path_matches_prefix(identity, p): branch_candidates.append(art)
            if branch_candidates:
                indices = [0, len(branch_candidates)//2, len(branch_candidates)-1]; unique_indices = sorted(list(set([max(0, min(i, len(branch_candidates)-1)) for i in indices])))
                samples = []
                for idx in unique_indices:
                    url_sample = branch_candidates[idx]
                    if url_sample not in used_arts: samples.append(url_sample); used_arts.add(url_sample)
                self.test_map[p] = samples
        test_links = [url for urls in self.test_map.values() for url in urls]
        if not test_links: self.main.log("ERROR: No valid articles to test."); return
        self.main.log(f"Dispatching test for {len(test_links)} links..."); self.step_finalize.btn_t.setEnabled(False); self.step_finalize.btn_t.setText("· TESTING... ·"); self.main.start_scraping(test_links, 1, rules_override=rules)

    def on_test_finished(self, articles):
        self.step_finalize.btn_t.setEnabled(True); self.step_finalize.btn_t.setText("· Test Now ·"); self.main.log(f"Test finished."); self.step_gallery.populate(self.test_map, articles); self.go_to(7)

    def on_save_all(self):
        global_rules = {}
        for cat in ["title", "author", "date"]:
            grp = self._get_step_widget(cat).group
            if cat == "author":
                checked_btns = [b for b in grp.buttons() if b.isChecked() and grp.id(b) != -1]
                if checked_btns: global_rules[f"{cat}_selector"] = " || ".join([b.property("selector") for b in checked_btns])
            else:
                btn = grp.checkedButton()
                if btn and grp.checkedId() != -1: global_rules[f"{cat}_selector"] = btn.property("selector")
            for k in ["char", "index"]:
                key = f"{cat}_split_{k}"
                if key in self.pending_rules: global_rules[key] = self.pending_rules[key]
        allowed = self.pending_rules.get("allowed_path_prefixes", [])
        traversal = self.pending_rules.get("traversal_path_prefixes", [])
        raw_blocked = self.pending_rules.get("blocked_path_prefixes", [])
        minimal_blocked = [b for b in raw_blocked if any(b.startswith(a) and b != a for a in (allowed + traversal))]
        rules = global_rules.copy()
        rules["allowed_path_prefixes"] = allowed
        rules["traversal_path_prefixes"] = traversal
        rules["blocked_path_prefixes"] = minimal_blocked
        rules["path_patterns"] = self.pending_rules.get("path_patterns", {})
        rules["friendly_name"] = self.step_gallery.name_input.text().strip() or self.step_finalize.name_input.text().strip() or "New Source"
        overrides = {}
        url = self.step_discovery.url_input.text().strip()
        if not url.startswith("http"):
            url = "https://" + url
        self.main.orch.update_site_data(url, rules)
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
        if "blocked_path_prefixes" not in self.pending_rules:
            self.pending_rules["blocked_path_prefixes"] = []
        if path not in self.pending_rules["blocked_path_prefixes"]:
            self.pending_rules["blocked_path_prefixes"].append(path)
            self.main.log(f"Added {path} to blacklist.")
            if path in self.pending_rules.get("allowed_path_prefixes", []):
                self.pending_rules["allowed_path_prefixes"].remove(path)
            QMessageBox.information(self, "Path Blocked", f"The path {path} has been blacklisted.")
