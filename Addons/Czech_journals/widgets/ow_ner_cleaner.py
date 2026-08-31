import json
import os
import numpy as np
from collections import defaultdict

from AnyQt.QtCore import Qt, QSize, QTimer
from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QSplitter, QListWidget, QListWidgetItem,
    QLineEdit, QPushButton, QLabel, QMessageBox, QFileDialog, QAbstractItemView,
    QStackedLayout, QCheckBox, QComboBox
)

from Orange.widgets import gui, settings
from Orange.widgets.widget import OWWidget, Input, Output
from Orange.data import Table, StringVariable, Domain

TRY_CORPUS = False
try:
    from orangecontrib.text.corpus import Corpus
    TRY_CORPUS = True
except ImportError:
    pass

class EntityListItemWidget(QWidget):
    def __init__(self, name, ent_type, freq, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        type_colors = {
            "PER": ("#e0e7ff", "#4338ca"),
            "ORG": ("#d1fae5", "#065f46"),
            "LOC": ("#fef3c7", "#92400e"),
            "MISC": ("#f1f5f9", "#475569")
        }
        bg_col, txt_col = type_colors.get(ent_type, ("#f1f5f9", "#475569"))

        self.tag = QLabel(ent_type)
        self.tag.setStyleSheet(f"background-color: {bg_col}; color: {txt_col}; font-size: 9px; font-weight: bold; padding: 2px 4px; border-radius: 3px;")
        layout.addWidget(self.tag)

        self.lbl_name = QLabel(name)
        self.lbl_name.setStyleSheet("font-weight: 600; font-size: 12px; color: #1e293b;")
        layout.addWidget(self.lbl_name, 1)

        if freq is not None:
            self.lbl_freq = QLabel(f"{freq}x")
            self.lbl_freq.setStyleSheet("font-size: 10px; font-family: monospace; color: #64748b; background-color: #f1f5f9; border-radius: 3px; padding: 2px 4px;")
            layout.addWidget(self.lbl_freq)

class RemovableItemWidget(QWidget):
    def __init__(self, text, delete_cb, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 4)
        
        self.lbl = QLabel(text)
        self.lbl.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.lbl.setStyleSheet("font-size: 12px; color: #1e293b;")
        layout.addWidget(self.lbl, 1, Qt.AlignVCenter)
        
        self.btn_del = QPushButton("×")
        self.btn_del.setFixedSize(20, 20)
        self.btn_del.setStyleSheet("QPushButton { color: #ef4444; font-weight: bold; font-size: 18px; border: none; background: transparent; margin: 0; padding-bottom: 3px; } QPushButton:hover { background: #fee2e2; border-radius: 10px; }")
        self.btn_del.clicked.connect(delete_cb)
        layout.addWidget(self.btn_del, 0, Qt.AlignVCenter)

class OWCzechNERCleaner(OWWidget):
    name = "NER Cleaner"
    help = "widgets/ner_cleaner"
    description = "Manually group and merge entity variations and save rules."
    icon = "icons/ner_cleaner.svg"
    priority = 40
    category = "Czech Journals"
    
    mapping_rules = settings.Setting({})
    active_type_filters = settings.Setting(["PER", "ORG", "LOC", "MISC"])
    search_query = settings.Setting("")
    min_freq = settings.Setting(2)
    display_limit = settings.Setting(500)

    class Inputs:
        data = Input("Corpus", Corpus) if TRY_CORPUS else None
        
    class Outputs:
        corpus = Output("Corpus", Corpus) if TRY_CORPUS else None
        mapping = Output("Mapping", Table)
        
    def __init__(self):
        super().__init__()
        self.corpus = None
        self.extracted_entities = []
        
        if not self.mapping_rules:
            self.mapping_rules = {}
            
        self._migrate_rules()
            
        self.resize(1100, 700)
        self.mainArea.hide()
        self.controlArea.layout().setContentsMargins(6, 6, 6, 6)
        
        self.filter_timer = QTimer(self)
        self.filter_timer.setSingleShot(True)
        self.filter_timer.setInterval(1000)
        self.filter_timer.timeout.connect(self._populate_entity_list)
        
        self.main_h_layout = QHBoxLayout()
        self.controlArea.layout().addLayout(self.main_h_layout)
        
        # ================= LEFT COLUMN (SIDEBAR) =================
        self.sidebar = QWidget()
        self.sidebar_layout = QVBoxLayout()
        self.sidebar_layout.setContentsMargins(0, 0, 6, 0)
        self.sidebar.setLayout(self.sidebar_layout)
        self.sidebar.setMinimumWidth(260)
        self.sidebar.setMaximumWidth(340)
        
        box_filters = gui.widgetBox(self.sidebar, "Filters")
        gui.spin(box_filters, self, "min_freq", 1, 99999, label="Minimal occurrence", callback=self._on_min_freq_changed)
        
        box_entities = gui.widgetBox(self.sidebar, "Entities (NER)")
        
        type_btn_layout = QHBoxLayout()
        type_btn_layout.setSpacing(3)
        self.type_btns = {}
        for cat in ["PER", "ORG", "LOC", "MISC"]:
            btn = QPushButton(cat)
            btn.setCheckable(True)
            btn.setChecked(cat in self.active_type_filters)
            btn.setStyleSheet("""
                QPushButton { font-size: 10px; font-weight: bold; padding: 3px 6px; border: 1px solid #cbd5e1; border-radius: 4px; background: white; color: #475569; }
                QPushButton:checked { background: #ea580c; color: white; border-color: #c2410c; }
            """)
            btn.clicked.connect(lambda checked, c=cat: self._on_type_filter_toggled(c, checked))
            type_btn_layout.addWidget(btn)
            self.type_btns[cat] = btn
        box_entities.layout().addLayout(type_btn_layout)
        
        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText("Search entity...")
        self.txt_search.setText(self.search_query)
        self.txt_search.textChanged.connect(self._on_search_changed)
        self.txt_search.setStyleSheet("padding: 4px 6px; font-size: 11px; border: 1px solid #cbd5e1; border-radius: 4px;")
        box_entities.layout().addWidget(self.txt_search)
        
        quick_row = QHBoxLayout()
        btn_all = QPushButton("All")
        btn_none = QPushButton("Clear")
        btn_top15 = QPushButton("Top 15")
        btn_top30 = QPushButton("Top 30")
        for b in [btn_all, btn_none, btn_top15, btn_top30]:
            b.setStyleSheet("font-size: 10px; font-weight: bold; padding: 4px; color: #475569; border: 1px solid #cbd5e1; border-radius: 3px; background: #f8fafc;")
            quick_row.addWidget(b)
        btn_all.clicked.connect(lambda checked: self._set_display_limit(500))
        btn_none.clicked.connect(lambda checked: self.txt_search.clear())
        btn_top15.clicked.connect(lambda checked: self._set_display_limit(15))
        btn_top30.clicked.connect(lambda checked: self._set_display_limit(30))
        box_entities.layout().addLayout(quick_row)
        
        self.entity_list = QListWidget()
        self.entity_list.setSelectionMode(QAbstractItemView.SingleSelection)
        self.entity_list.setSpacing(2)
        self.entity_list.setStyleSheet("""
            QListWidget { border: 1px solid #e2e8f0; border-radius: 6px; background-color: #ffffff; margin-top: 4px; }
            QListWidget::item { border-bottom: 1px solid #f1f5f9; border-radius: 4px; padding: 2px; }
            QListWidget::item:selected { background-color: #ffedd5; }
            QListWidget::item:hover:!selected { background-color: #f8fafc; }
        """)
        self.entity_list.itemClicked.connect(self._on_left_item_clicked)
        box_entities.layout().addWidget(self.entity_list, 1)
        
        self.main_h_layout.addWidget(self.sidebar)
        
        # ================= RIGHT COLUMN (EDITOR) =================
        self.right_container = QWidget()
        self.right_layout = QVBoxLayout(self.right_container)
        self.right_layout.setContentsMargins(0, 0, 0, 0)
        self.main_h_layout.addWidget(self.right_container, 1)
        
        box_editor = gui.widgetBox(self.right_container, "Mapping Editor")
        
        # Main Entities Gallery
        main_header = QHBoxLayout()
        lbl_main = QLabel("<b>Main Entities</b>")
        lbl_main.setStyleSheet("font-size: 13px; color: #334155;")
        main_header.addWidget(lbl_main, 1)
        
        self.btn_add_main = QPushButton("+")
        self.btn_add_main.setFixedSize(24, 24)
        self.btn_add_main.setStyleSheet("QPushButton { font-weight: bold; font-size: 16px; background: #ea580c; color: white; border-radius: 12px; padding-bottom: 2px; } QPushButton:hover { background: #c2410c; }")
        self.btn_add_main.clicked.connect(self.add_new_main_entity)
        main_header.addWidget(self.btn_add_main)
        
        box_editor.layout().addLayout(main_header)
        
        self.main_list = QListWidget()
        self.main_list.setSpacing(2)
        self.main_list.setStyleSheet("""
            QListWidget { border: 1px solid #cbd5e1; border-radius: 6px; background-color: #f8fafc; }
            QListWidget::item { border-bottom: 1px solid #e2e8f0; border-radius: 4px; }
            QListWidget::item:selected { background-color: #e0f2fe; }
        """)
        self.main_list.itemSelectionChanged.connect(self._on_main_list_selection_changed)
        box_editor.layout().addWidget(self.main_list, 1)
        
        # Target Settings
        self.rules_panel = gui.widgetBox(box_editor, "Settings for Selected Target")
        
        self.chk_ignore = QCheckBox("Ignore Entity (Remove completely)")
        self.chk_ignore.clicked.connect(self._on_ignore_changed)
        self.rules_panel.layout().addWidget(self.chk_ignore)
        
        cat_layout = QHBoxLayout()
        cat_layout.addWidget(QLabel("Category Override:"))
        self.combo_override = QComboBox()
        self.combo_override.addItems(["Original", "PER", "ORG", "LOC", "MISC"])
        self.combo_override.currentTextChanged.connect(self._on_override_changed)
        cat_layout.addWidget(self.combo_override)
        self.rules_panel.layout().addLayout(cat_layout)
        
        # Variants Gallery
        lbl_variants = QLabel("<b>Included Subentities</b>")
        lbl_variants.setStyleSheet("margin-top: 5px; font-size: 13px; color: #334155;")
        box_editor.layout().addWidget(lbl_variants)
        
        self.variant_list = QListWidget()
        self.variant_list.setSpacing(2)
        self.variant_list.setStyleSheet("""
            QListWidget { border: 1px solid #cbd5e1; border-radius: 6px; background-color: #ffffff; }
            QListWidget::item { border-bottom: 1px solid #f1f5f9; border-radius: 4px; }
            QListWidget::item:hover { background-color: #f8fafc; }
        """)
        box_editor.layout().addWidget(self.variant_list, 1)
        
        # Persistence and Apply (Single Row)
        box_actions = gui.widgetBox(self.right_container, "Actions")
        actions_layout = QHBoxLayout()
        
        self.btn_save = QPushButton("Export Rules (JSON)")
        self.btn_save.clicked.connect(self.save_rules)
        self.btn_load = QPushButton("Import Rules (JSON)")
        self.btn_load.clicked.connect(self.load_rules)
        
        for b in [self.btn_save, self.btn_load]:
            b.setStyleSheet("padding: 8px; font-weight: bold; background: #f1f5f9; border: 1px solid #cbd5e1; border-radius: 4px; color: #475569;")
            actions_layout.addWidget(b)
            
        self.btn_apply = QPushButton("APPLY")
        self.btn_apply.setStyleSheet("""
            QPushButton { background-color: #ea580c; color: white; font-weight: bold; font-size: 14px; padding: 8px 24px; border-radius: 4px; }
            QPushButton:disabled { background-color: #cbd5e1; color: #94a3b8; }
        """)
        self.btn_apply.clicked.connect(self.apply_rules)
        actions_layout.addWidget(self.btn_apply)
        
        box_actions.layout().addLayout(actions_layout)
        
        self.refresh_main_list()
        
    def _mark_dirty(self):
        self.btn_apply.setEnabled(True)
        self.btn_apply.setText("APPLY")
        
    def _migrate_rules(self):
        migrated = False
        for m in list(self.mapping_rules.keys()):
            if isinstance(self.mapping_rules[m], list):
                self.mapping_rules[m] = {
                    "variants": self.mapping_rules[m],
                    "ignore": False,
                    "override": "Original"
                }
                migrated = True
        return migrated

    def _on_type_filter_toggled(self, category, checked):
        if checked and category not in self.active_type_filters:
            self.active_type_filters.append(category)
        elif not checked and category in self.active_type_filters:
            self.active_type_filters.remove(category)
        self.filter_timer.start()
        
    def _on_search_changed(self, text):
        self.search_query = text
        self.filter_timer.start()

    def _set_display_limit(self, limit):
        self.display_limit = limit
        self._populate_entity_list()
        
    def _on_min_freq_changed(self):
        self._mark_dirty()
        self._populate_entity_list()
        
    def get_assigned_lookup(self):
        lookup = {}
        for m, data in self.mapping_rules.items():
            if isinstance(data, list):
                continue # Safety in case of unmigrated edge cases
            lookup[m] = m
            for v in data.get("variants", []):
                lookup[v] = m
        return lookup
        
    def _on_left_item_clicked(self, item):
        unique_id = item.data(Qt.UserRole)
        is_main_selected = bool(self.main_list.selectedItems())
        
        if is_main_selected:
            main_ent = self.main_list.selectedItems()[0].data(Qt.UserRole)
            if unique_id != main_ent and unique_id not in self.mapping_rules[main_ent]["variants"]:
                self.mapping_rules[main_ent]["variants"].append(unique_id)
                self._mark_dirty()
                self.entity_list.clearSelection()
                self.refresh_main_list()
                self.refresh_variant_list()
                self._populate_entity_list()
        else:
            lookup = self.get_assigned_lookup()
            if unique_id in lookup:
                parent_main = lookup[unique_id]
                for i in range(self.main_list.count()):
                    if self.main_list.item(i).data(Qt.UserRole) == parent_main:
                        self.main_list.setCurrentRow(i)
                        break
                        
    def _on_main_list_selection_changed(self):
        selected = self.main_list.selectedItems()
        
        if selected:
            main_ent = selected[0].data(Qt.UserRole)
            rule_data = self.mapping_rules[main_ent]
            
            self.chk_ignore.setEnabled(True)
            self.combo_override.setEnabled(True)
            
            self.chk_ignore.blockSignals(True)
            self.chk_ignore.setChecked(rule_data.get("ignore", False))
            self.chk_ignore.blockSignals(False)
            
            self.combo_override.blockSignals(True)
            self.combo_override.setCurrentText(rule_data.get("override", "Original"))
            self.combo_override.blockSignals(False)
            
            if not self.txt_search.text():
                clean_name = main_ent.rsplit(" [", 1)[0]
                words = clean_name.split()
                prefixes = [w[:3] if len(w) >= 3 else w for w in words]
                prefix_query = ", ".join(prefixes)
                
                self.txt_search.blockSignals(True)
                self.txt_search.setText(prefix_query)
                self.search_query = prefix_query
                self.txt_search.blockSignals(False)
        else:
            self.chk_ignore.setEnabled(False)
            self.combo_override.setEnabled(False)
            self.chk_ignore.setChecked(False)
            self.combo_override.setCurrentText("Original")

        self.refresh_variant_list()
        self._populate_entity_list()
        
    def _on_ignore_changed(self, checked):
        selected = self.main_list.selectedItems()
        if selected:
            main_ent = selected[0].data(Qt.UserRole)
            self.mapping_rules[main_ent]["ignore"] = checked
            self._mark_dirty()
            
    def _on_override_changed(self, text):
        selected = self.main_list.selectedItems()
        if selected:
            main_ent = selected[0].data(Qt.UserRole)
            self.mapping_rules[main_ent]["override"] = text
            self._mark_dirty()
        
    @Inputs.data
    def set_data(self, data):
        self.corpus = data
        self.extracted_entities = []
        
        if self.corpus is not None:
            ner_cols = [m for m in self.corpus.domain.metas if isinstance(m, StringVariable) and m.name.startswith("NER_") and m.name != "NER_CONFIG"]
            ent_map = defaultdict(lambda: {"freq": 0, "type": "MISC"})
            
            for m in ner_cols:
                cat = m.name.replace("NER_", "")
                if cat not in ["PER", "ORG", "LOC"]:
                    cat = "MISC"
                    
                idx = self.corpus.domain.metas.index(m)
                col_data = self.corpus.metas[:, idx]
                
                for val in col_data:
                    if val and not (isinstance(val, float) and np.isnan(val)):
                        parts = [p.strip() for p in str(val).split(",") if p.strip()]
                        for p in parts:
                            ent_map[p]["freq"] += 1
                            ent_map[p]["type"] = cat
                            
            self.extracted_entities = []
            for name, info in ent_map.items():
                self.extracted_entities.append({"name": name, "type": info["type"], "freq": info["freq"]})
                
            self.extracted_entities.sort(key=lambda x: (-x["freq"], x["name"]))
            
            self._mark_dirty()
            self._populate_entity_list()
            self.Outputs.corpus.send(self.corpus)
        else:
            self.entity_list.clear()
            self.Outputs.corpus.send(None)
            self.Outputs.mapping.send(None)
            
    def _populate_entity_list(self):
        self.entity_list.clear()
        
        lookup = self.get_assigned_lookup()
        
        filtered = []
        search_parts = [p.strip().lower() for p in self.search_query.split(',') if p.strip()] if self.search_query else []
        
        for e in self.extracted_entities:
            if e["freq"] < self.min_freq:
                continue
                
            if e["type"] not in self.active_type_filters:
                continue
                
            if search_parts:
                lower_name = e["name"].lower()
                if not any(p in lower_name for p in search_parts):
                    continue
                
            unique_id = f"{e['name']} [{e['type']}]"
            
            if unique_id in lookup:
                continue
                
            filtered.append(e)
                
        rendered = filtered[:self.display_limit]
        
        for e in rendered:
            item = QListWidgetItem()
            unique_id = f"{e['name']} [{e['type']}]"
            item.setData(Qt.UserRole, unique_id)
            widget = EntityListItemWidget(e["name"], e["type"], e["freq"])
            item.setSizeHint(QSize(0, 34))
            self.entity_list.addItem(item)
            self.entity_list.setItemWidget(item, widget)
            
    def add_new_main_entity(self):
        selected = self.entity_list.selectedItems()
        if not selected:
            self.main_list.clearSelection()
            return
            
        unique_id = selected[0].data(Qt.UserRole)
        lookup = self.get_assigned_lookup()
        
        if unique_id in lookup:
            parent_main = lookup[unique_id]
            for i in range(self.main_list.count()):
                if self.main_list.item(i).data(Qt.UserRole) == parent_main:
                    self.main_list.setCurrentRow(i)
                    break
        else:
            self.mapping_rules[unique_id] = {
                "variants": [],
                "ignore": False,
                "override": "Original"
            }
            self._mark_dirty()
            self.entity_list.clearSelection()
            self.refresh_main_list()
            
            for i in range(self.main_list.count()):
                if self.main_list.item(i).data(Qt.UserRole) == unique_id:
                    self.main_list.setCurrentRow(i)
                    break
                    
    def delete_main_entity(self, main_ent):
        if main_ent in self.mapping_rules:
            del self.mapping_rules[main_ent]
            self._mark_dirty()
            self.refresh_main_list()
            self.refresh_variant_list()
            self._populate_entity_list()
            
    def delete_variant(self, main_ent, variant_ent):
        if main_ent in self.mapping_rules and variant_ent in self.mapping_rules[main_ent]["variants"]:
            self.mapping_rules[main_ent]["variants"].remove(variant_ent)
            self._mark_dirty()
            self.refresh_main_list()
            self.refresh_variant_list()
            self._populate_entity_list()
            
    def refresh_main_list(self):
        selected_main = self.main_list.selectedItems()[0].data(Qt.UserRole) if self.main_list.selectedItems() else None
        self.main_list.clear()
        
        for main_ent, data in sorted(self.mapping_rules.items()):
            if isinstance(data, list):
                continue
            item = QListWidgetItem()
            item.setData(Qt.UserRole, main_ent)
            variants = data.get("variants", [])
            text = f"{main_ent} ({len(variants)} entities)"
            widget = RemovableItemWidget(text, lambda checked=False, m=main_ent: self.delete_main_entity(m))
            item.setSizeHint(QSize(0, 34))
            self.main_list.addItem(item)
            self.main_list.setItemWidget(item, widget)
            
            if main_ent == selected_main:
                item.setSelected(True)
                
    def refresh_variant_list(self):
        self.variant_list.clear()
        selected = self.main_list.selectedItems()
        if not selected:
            return
            
        main_ent = selected[0].data(Qt.UserRole)
        if main_ent in self.mapping_rules and isinstance(self.mapping_rules[main_ent], dict):
            for v in sorted(self.mapping_rules[main_ent].get("variants", [])):
                item = QListWidgetItem()
                item.setData(Qt.UserRole, v)
                widget = RemovableItemWidget(v, lambda checked=False, var=v, m=main_ent: self.delete_variant(m, var))
                item.setSizeHint(QSize(0, 34))
                self.variant_list.addItem(item)
                self.variant_list.setItemWidget(item, widget)
                
    def save_rules(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save NER Mapping Rules", "NER_maps.json", "JSON Files (*.json)")
        if path:
            try:
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(self.mapping_rules, f, ensure_ascii=False, indent=2)
                QMessageBox.information(self, "Success", f"Rules saved to {os.path.basename(path)}")
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Could not save rules: {e}")
                
    def load_rules(self):
        path, _ = QFileDialog.getOpenFileName(self, "Load NER Mapping Rules", "", "JSON Files (*.json)")
        if path:
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    
                for main_ent, rules in data.items():
                    if isinstance(rules, list):
                        rules = {"variants": rules, "ignore": False, "override": "Original"}
                    if main_ent not in self.mapping_rules:
                        self.mapping_rules[main_ent] = {"variants": [], "ignore": False, "override": "Original"}
                        
                    self.mapping_rules[main_ent]["ignore"] = rules.get("ignore", False)
                    self.mapping_rules[main_ent]["override"] = rules.get("override", "Original")
                    
                    for v in rules.get("variants", []):
                        if v not in self.mapping_rules[main_ent]["variants"]:
                            self.mapping_rules[main_ent]["variants"].append(v)
                            
                self.refresh_main_list()
                self.refresh_variant_list()
                self._populate_entity_list()
                self._mark_dirty()
                QMessageBox.information(self, "Success", f"Rules loaded from {os.path.basename(path)}")
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Could not load rules: {e}")
                
    def apply_rules(self):
        if not self.corpus:
            return
            
        flat_mapping = {}
        for main_ent, data in self.mapping_rules.items():
            if isinstance(data, list):
                continue
            clean_main_ent = main_ent.rsplit(" [", 1)[0]
            
            rule_info = {
                "main_name": clean_main_ent,
                "ignore": data.get("ignore", False),
                "override": data.get("override", "Original")
            }
            
            flat_mapping[main_ent] = rule_info
            for v in data.get("variants", []):
                flat_mapping[v] = rule_info
                
        self.progressBarInit()
        
        ner_cols = [m for m in self.corpus.domain.metas if isinstance(m, StringVariable) and m.name.startswith("NER_") and m.name != "NER_CONFIG"]
        col_indices = [self.corpus.domain.metas.index(m) for m in ner_cols]
        
        idx_to_cat = {}
        cat_to_idx = {}
        for m in ner_cols:
            cat = m.name.replace("NER_", "")
            if cat not in ["PER", "ORG", "LOC"]:
                cat = "MISC"
            c_idx = self.corpus.domain.metas.index(m)
            idx_to_cat[c_idx] = cat
            cat_to_idx[cat] = c_idx
        
        global_freqs = {f"{e['name']} [{e['type']}]": e["freq"] for e in self.extracted_entities}
        
        new_metas = np.copy(self.corpus.metas)
        total_rows = len(new_metas)
        
        for row_idx in range(total_rows):
            new_col_parts = {c_idx: [] for c_idx in col_indices}
            
            for col_idx in col_indices:
                val = new_metas[row_idx, col_idx]
                if val and not (isinstance(val, float) and np.isnan(val)):
                    parts = [p.strip() for p in str(val).split(",") if p.strip()]
                    cat = idx_to_cat[col_idx]
                    
                    for p in parts:
                        unique_id = f"{p} [{cat}]"
                        if unique_id in flat_mapping:
                            rule = flat_mapping[unique_id]
                            if rule["ignore"]:
                                continue
                                
                            target_cat = rule["override"]
                            target_col_idx = cat_to_idx.get(target_cat)
                            
                            if target_cat != "Original" and target_col_idx is not None:
                                new_col_parts[target_col_idx].append(rule["main_name"])
                            else:
                                new_col_parts[col_idx].append(rule["main_name"])
                        else:
                            # Drop unmapped entities if they fall below the minimum frequency
                            if global_freqs.get(unique_id, 0) >= self.min_freq:
                                new_col_parts[col_idx].append(p)
                            
            for col_idx in col_indices:
                seen = set()
                deduped = []
                for x in new_col_parts[col_idx]:
                    if x not in seen:
                        seen.add(x)
                        deduped.append(x)
                new_metas[row_idx, col_idx] = ", ".join(deduped)
                    
            if row_idx % max(1, total_rows // 100) == 0:
                self.progressBarSet((row_idx / total_rows) * 100)
                
        new_corpus = Table.from_numpy(
            self.corpus.domain,
            self.corpus.X,
            self.corpus.Y,
            new_metas,
            self.corpus.W
        )
        
        if TRY_CORPUS:
            try:
                new_corpus = Corpus.from_table(self.corpus.domain, new_corpus)
                if hasattr(self.corpus, "tokens"):
                    new_corpus.tokens = self.corpus.tokens
            except Exception:
                pass
                
        self.Outputs.corpus.send(new_corpus)
        
        # Mapping export excludes ignored entities so they drop off the output mapping table entirely
        export_mapping = {}
        for k, rule in flat_mapping.items():
            if not rule["ignore"]:
                export_mapping[k] = rule["main_name"]
                
        var_variant = StringVariable("Variant")
        var_canonical = StringVariable("Canonical")
        map_domain = Domain([], metas=[var_variant, var_canonical])
        
        map_metas = np.empty((len(export_mapping), 2), dtype=object)
        for i, (v, c) in enumerate(export_mapping.items()):
            map_metas[i, 0] = v
            map_metas[i, 1] = c
            
        map_table = Table.from_numpy(map_domain, np.empty((len(export_mapping), 0)), metas=map_metas)
        self.Outputs.mapping.send(map_table)
        
        self.progressBarFinished()
        
        self.btn_apply.setEnabled(False)
        self.btn_apply.setText("Applied")
        QMessageBox.information(self, "Success", "Mappings applied to corpus.")
