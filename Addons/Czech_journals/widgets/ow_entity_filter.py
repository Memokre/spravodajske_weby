import json
from collections import defaultdict
from AnyQt.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
                             QListWidget, QListWidgetItem, QLineEdit, 
                             QPushButton, QCheckBox, QAbstractItemView)
from AnyQt.QtCore import Qt
from Orange.widgets.widget import OWWidget, Input, Output, Msg
from Orange.widgets.settings import Setting
from Orange.widgets import gui
from Orange.data import Table, Domain, ContinuousVariable, StringVariable
import numpy as np

try:
    from orangecontrib.text.corpus import Corpus
except ImportError:
    Corpus = None

class EntityFilterItemWidget(QWidget):
    def __init__(self, name, ent_type, freq, is_checked=False, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 2, 4, 2)
        layout.setSpacing(6)

        self.cb = QCheckBox()
        self.cb.setChecked(is_checked)
        self.cb.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        layout.addWidget(self.cb)

        type_colors = {
            "PER": ("#e0e7ff", "#4338ca"),
            "ORG": ("#d1fae5", "#065f46"),
            "LOC": ("#fef3c7", "#92400e"),
            "MISC": ("#f1f5f9", "#475569")
        }
        bg_col, txt_col = type_colors.get(ent_type, ("#f1f5f9", "#475569"))

        self.tag = QLabel(ent_type)
        self.tag.setStyleSheet(f"background-color: {bg_col}; color: {txt_col}; font-size: 9px; font-weight: bold; padding: 1px 4px; border-radius: 3px;")
        layout.addWidget(self.tag)

        self.lbl_name = QLabel(name)
        self.lbl_name.setStyleSheet("font-weight: 600; font-size: 11px; color: #1e293b;")
        layout.addWidget(self.lbl_name, 1)

        self.lbl_freq = QLabel(f"{freq}x")
        self.lbl_freq.setStyleSheet("font-size: 10px; font-family: monospace; color: #64748b; background-color: #f1f5f9; border-radius: 3px; padding: 1px 4px;")
        layout.addWidget(self.lbl_freq)

    def set_checked(self, checked):
        self.cb.setChecked(checked)

class OWEntityFilter(OWWidget):
    name = "Entity Filter"
    description = "Filter corpus dynamically by discovered Named Entities (PER, ORG, LOC, MISC)."
    icon = "icons/entity_filter.svg"
    priority = 55

    class Inputs:
        corpus = Input("Corpus", Corpus) if Corpus else None

    class Outputs:
        matching_corpus = Output("Matches Filter (Corpus)", Corpus) if Corpus else None
        opposite_corpus = Output("Opposite Filter (Corpus)", Corpus) if Corpus else None

    class Warning(OWWidget.Warning):
        no_ner = Msg("Input Corpus lacks NER metadata ('NER_PER', 'NER_ORG', etc.). Run NER Labeler first.")

    active_type_filters = Setting(["PER", "ORG", "LOC", "MISC"])
    search_query = Setting("")
    sort_mode = Setting(0)
    min_freq_threshold = Setting(1)
    selected_entity_names = Setting([], schema_only=True)
    auto_apply = Setting(True)

    def __init__(self):
        super().__init__()
        self.corpus = None
        self.entities_data = []
        self.article_entity_sets = []
        self._syncing_ui = False

        self.resize(460, 560)
        self.mainArea.hide()
        self.controlArea.layout().setContentsMargins(6, 6, 6, 6)

        box_entities = gui.widgetBox(self.controlArea, "Named Entities (NER)")

        type_layout = QHBoxLayout()
        type_layout.setSpacing(3)
        self.type_btns = {}
        for cat in ["PER", "ORG", "LOC", "MISC"]:
            btn = QPushButton(cat)
            btn.setCheckable(True)
            btn.setChecked(cat in self.active_type_filters)
            btn.setStyleSheet("""
                QPushButton { font-size: 10px; font-weight: bold; padding: 3px 6px; border: 1px solid #cbd5e1; border-radius: 4px; background: white; color: #475569; }
                QPushButton:checked { background: #ea580c; color: white; border-color: #c2410c; }
            """)
            btn.clicked.connect(lambda checked, c=cat: self._on_type_toggled(c, checked))
            type_layout.addWidget(btn)
            self.type_btns[cat] = btn
        box_entities.layout().addLayout(type_layout)

        filter_box = gui.hBox(box_entities)
        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText("Search entity (e.g. Petr Pavel, CEZ)...")
        self.txt_search.setText(self.search_query)
        self.txt_search.textChanged.connect(self._on_search_changed)
        self.txt_search.setStyleSheet("padding: 4px 6px; font-size: 11px; border: 1px solid #cbd5e1; border-radius: 4px;")
        filter_box.layout().addWidget(self.txt_search, 1)

        gui.spin(
            filter_box, self, "min_freq_threshold", 1, 10000, 1,
            label="Min Frequency:",
            callback=self.rebuild_entity_list
        )

        quick_row = QHBoxLayout()
        btn_all = QPushButton("All")
        btn_none = QPushButton("Clear")
        btn_top10 = QPushButton("Top 10")
        btn_top20 = QPushButton("Top 20")
        btn_top50 = QPushButton("Top 50")
        for b in [btn_all, btn_none, btn_top10, btn_top20, btn_top50]:
            b.setStyleSheet("font-size: 10px; padding: 2px 5px; color: #475569; border: 1px solid #e2e8f0; border-radius: 3px; background: #f8fafc;")
            quick_row.addWidget(b)
        btn_all.clicked.connect(self._select_all_visible)
        btn_none.clicked.connect(self._deselect_all)
        btn_top10.clicked.connect(lambda: self._select_top_n(10))
        btn_top20.clicked.connect(lambda: self._select_top_n(20))
        btn_top50.clicked.connect(lambda: self._select_top_n(50))
        box_entities.layout().addLayout(quick_row)

        sort_box = gui.hBox(box_entities)
        gui.comboBox(
            sort_box, self, "sort_mode",
            items=["Frequency (Descending)", "Name (A to Z)", "Name (Z to A)"],
            label="Sort by:",
            orientation=Qt.Horizontal,
            callback=self.rebuild_entity_list
        )
        sort_box.layout().addStretch()
        self.lbl_stats = QLabel("0 selected")
        self.lbl_stats.setStyleSheet("font-size: 10px; color: #64748b; margin-left: 8px;")
        sort_box.layout().addWidget(self.lbl_stats)

        self.list_widget = QListWidget()
        self.list_widget.setSpacing(2)
        self.list_widget.setSelectionMode(QAbstractItemView.SingleSelection)
        self.list_widget.setStyleSheet("""
            QListWidget { border: 1px solid #e2e8f0; border-radius: 6px; background-color: #ffffff; min-height: 280px; }
            QListWidget::item { border-bottom: 1px solid #f1f5f9; border-radius: 4px; padding: 2px; }
            QListWidget::item:selected { background-color: #ffedd5; }
            QListWidget::item:hover:!selected { background-color: #f8fafc; }
        """)
        self.list_widget.itemClicked.connect(self._on_item_clicked)
        box_entities.layout().addWidget(self.list_widget, 1)

        gui.auto_commit(self.controlArea, self, "auto_apply", "Apply Filter", box=False)

    def hideEvent(self, event):
        super().hideEvent(event)
        self.search_query = ""
        self.txt_search.clear()

    @Inputs.corpus
    def set_corpus(self, corpus):
        self.corpus = corpus
        self.Warning.no_ner.clear()

        if not self.corpus or len(self.corpus) == 0:
            self.entities_data = []
            self.article_entity_sets = []
            self.rebuild_entity_list()
            self._clear_outputs()
            return

        self._extract_entities()
        self.rebuild_entity_list()
        self.commit.now()

    def _extract_entities(self):
        domain = self.corpus.domain
        meta_names = [m.name for m in domain.metas]

        per_idx = meta_names.index("NER_PER") if "NER_PER" in meta_names else (meta_names.index("entities_person") if "entities_person" in meta_names else -1)
        org_idx = meta_names.index("NER_ORG") if "NER_ORG" in meta_names else (meta_names.index("entities_org") if "entities_org" in meta_names else -1)
        loc_idx = meta_names.index("NER_LOC") if "NER_LOC" in meta_names else (meta_names.index("entities_loc") if "entities_loc" in meta_names else -1)
        misc_idx = meta_names.index("NER_MISC") if "NER_MISC" in meta_names else (meta_names.index("entities_misc") if "entities_misc" in meta_names else -1)
        ent_json_idx = meta_names.index("entities_json") if "entities_json" in meta_names else -1

        if per_idx == -1 and org_idx == -1 and loc_idx == -1 and misc_idx == -1 and ent_json_idx == -1:
            self.Warning.no_ner()
            self.entities_data = []
            self.article_entity_sets = []
            return

        entity_counts = defaultdict(int)
        entity_types = {}
        self.article_entity_sets = []

        for inst in self.corpus:
            doc_entities = {}

            if ent_json_idx >= 0:
                e_val = inst.metas[ent_json_idx]
                if e_val and str(e_val) != "nan":
                    try:
                        p_ents = json.loads(str(e_val))
                        if isinstance(p_ents, dict):
                            for cat, items in p_ents.items():
                                ctype = "PER" if "PER" in cat.upper() else ("ORG" if "ORG" in cat.upper() else ("LOC" if "LOC" in cat.upper() else "MISC"))
                                for item_name in items:
                                    c_name = item_name.strip()
                                    if c_name:
                                        doc_entities[c_name] = ctype
                    except Exception:
                        pass

            def parse_comma(col_idx, ent_type):
                if col_idx >= 0:
                    val = inst.metas[col_idx]
                    if val and str(val) != "nan" and str(val) != "":
                        for name_item in str(val).split(","):
                            c_name = name_item.strip()
                            if c_name and len(c_name) > 1:
                                doc_entities[c_name] = ent_type

            parse_comma(per_idx, "PER")
            parse_comma(org_idx, "ORG")
            parse_comma(loc_idx, "LOC")
            parse_comma(misc_idx, "MISC")

            for e_name, e_type in doc_entities.items():
                entity_counts[e_name] += 1
                entity_types[e_name] = e_type

            self.article_entity_sets.append(set(doc_entities.keys()))

        entities_list = []
        for e_name, count in entity_counts.items():
            entities_list.append({
                "name": e_name,
                "type": entity_types.get(e_name, "MISC"),
                "freq": count
            })

        self.entities_data = entities_list

    def rebuild_entity_list(self):
        self._syncing_ui = True
        try:
            self.list_widget.clear()
            if not self.entities_data:
                self.lbl_stats.setText("No entities found")
                return

            filtered = []
            for e in self.entities_data:
                matches_type = (e["type"] in self.active_type_filters)
                matches_search = (not self.search_query or self.search_query.lower() in e["name"].lower())
                matches_freq = (e["freq"] >= self.min_freq_threshold)
                if matches_type and matches_search and matches_freq:
                    filtered.append(e)

            if self.sort_mode == 0:
                filtered.sort(key=lambda x: x["freq"], reverse=True)
            elif self.sort_mode == 1:
                filtered.sort(key=lambda x: x["name"].lower())
            elif self.sort_mode == 2:
                filtered.sort(key=lambda x: x["name"].lower(), reverse=True)

            selected_set = set(self.selected_entity_names)

            for e in filtered[:250]:
                is_sel = e["name"] in selected_set
                item = QListWidgetItem()
                item.setData(Qt.UserRole, e["name"])
                widget = EntityFilterItemWidget(e["name"], e["type"], e["freq"], is_sel)
                self.list_widget.addItem(item)
                self.list_widget.setItemWidget(item, widget)

            self.lbl_stats.setText(f"{len(selected_set)} selected of {len(self.entities_data)}")
        finally:
            self._syncing_ui = False

    def _on_item_clicked(self, item):
        e_name = item.data(Qt.UserRole)
        selected_set = set(self.selected_entity_names)
        if e_name in selected_set:
            selected_set.remove(e_name)
        else:
            selected_set.add(e_name)

        self.selected_entity_names = list(selected_set)
        widget = self.list_widget.itemWidget(item)
        if widget and hasattr(widget, "set_checked"):
            widget.set_checked(e_name in selected_set)

        self.lbl_stats.setText(f"{len(selected_set)} selected of {len(self.entities_data)}")
        self.commit.deferred()

    def _select_all_visible(self):
        selected_set = set(self.selected_entity_names)
        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            e_name = item.data(Qt.UserRole)
            selected_set.add(e_name)
            widget = self.list_widget.itemWidget(item)
            if widget:
                widget.set_checked(True)
        self.selected_entity_names = list(selected_set)
        self.lbl_stats.setText(f"{len(selected_set)} selected of {len(self.entities_data)}")
        self.commit.deferred()

    def _deselect_all(self):
        self.selected_entity_names = []
        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            widget = self.list_widget.itemWidget(item)
            if widget:
                widget.set_checked(False)
        self.lbl_stats.setText(f"0 selected of {len(self.entities_data)}")
        self.commit.deferred()

    def _select_top_n(self, n):
        self.selected_entity_names = []
        for i in range(self.list_widget.count()):
            item = self.list_widget.item(i)
            e_name = item.data(Qt.UserRole)
            widget = self.list_widget.itemWidget(item)
            if i < n:
                self.selected_entity_names.append(e_name)
                if widget:
                    widget.set_checked(True)
            else:
                if widget:
                    widget.set_checked(False)
        self.lbl_stats.setText(f"{len(self.selected_entity_names)} selected of {len(self.entities_data)}")
        self.commit.deferred()

    def _on_type_toggled(self, cat, is_checked):
        curr = set(self.active_type_filters)
        if is_checked:
            curr.add(cat)
        else:
            curr.discard(cat)
        self.active_type_filters = list(curr)
        self.rebuild_entity_list()

    def _on_search_changed(self, text):
        self.search_query = text
        self.rebuild_entity_list()

    def _clear_outputs(self):
        if Corpus:
            self.Outputs.matching_corpus.send(None)
            self.Outputs.opposite_corpus.send(None)

    @gui.deferred
    def commit(self):
        if not self.corpus or len(self.corpus) == 0:
            self._clear_outputs()
            return

        selected_set = set(self.selected_entity_names)

        if not selected_set:
            if Corpus:
                self.Outputs.matching_corpus.send(self.corpus)
                self.Outputs.opposite_corpus.send(None)
            return

        matching_indices = []
        opposite_indices = []

        for i, doc_ents in enumerate(self.article_entity_sets):
            if bool(selected_set.intersection(doc_ents)):
                matching_indices.append(i)
            else:
                opposite_indices.append(i)

        if Corpus:
            if matching_indices:
                self.Outputs.matching_corpus.send(self.corpus[matching_indices])
            else:
                self.Outputs.matching_corpus.send(None)

            if opposite_indices:
                self.Outputs.opposite_corpus.send(self.corpus[opposite_indices])
            else:
                self.Outputs.opposite_corpus.send(None)

if __name__ == "__main__":
    from AnyQt.QtWidgets import QApplication
    import sys
    app = QApplication(sys.argv)
    w = OWEntityFilter()
    w.show()
    sys.exit(app.exec())
