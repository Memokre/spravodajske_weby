import os
import json
from AnyQt.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
                             QListWidget, QListWidgetItem, QLineEdit, 
                             QPushButton, QComboBox, QCheckBox, QStackedLayout,
                             QScrollArea, QSlider)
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

from .entity_topic_matrix.data_processor import extract_corpus_data
from .entity_topic_matrix.matrix_diagram import EntityMatrixDiagram

class EntityListItemWidget(QWidget):
    def __init__(self, name, ent_type, freq, top_topic_color, is_checked=True, parent=None):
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

        if top_topic_color:
            self.dot = QLabel()
            self.dot.setFixedSize(8, 8)
            self.dot.setStyleSheet(f"background-color: {top_topic_color}; border-radius: 4px;")
            layout.addWidget(self.dot)

        self.lbl_freq = QLabel(f"{freq}x")
        self.lbl_freq.setStyleSheet("font-size: 10px; font-family: monospace; color: #64748b; background-color: #f1f5f9; border-radius: 3px; padding: 1px 4px;")
        layout.addWidget(self.lbl_freq)

    def set_checked(self, checked):
        self.cb.setChecked(checked)

class OWEntityTopicMatrix(OWWidget):
    name = "Entity-Topic Matrix"
    description = "Visualizes cross-associations between Named Entities and Topics in a high-density 2D heatmap matrix."
    icon = "icons/entity_topic_matrix.svg"
    priority = 87

    prob_threshold = Setting(0.15)
    metric_mode = Setting("raw")
    draw_bubbles = Setting(False)
    cell_scale = Setting(44)
    active_type_filters = Setting(["PER", "ORG", "LOC", "MISC"])
    sort_method = Setting("freq")
    search_query = Setting("")

    class Inputs:
        data = Input("Corpus", Corpus) if Corpus else None

    class Warning(OWWidget.Warning):
        no_topics = Msg("Input Corpus lacks 'TOPICS' metadata. Run Topic Labeler first.")
        no_ner = Msg("Input Corpus lacks NER metadata ('NER_PER', 'NER_ORG', etc.). Run NER Labeler first.")

    def __init__(self):
        super().__init__()
        self.corpus = None
        self.extracted_data = {"topics": [], "entities": [], "articles": [], "linksRaw": [], "linksPmi": []}
        self.selected_entity_ids = set()
        self._syncing_list = False

        self.resize(1100, 700)
        self.mainArea.hide()
        self.controlArea.layout().setContentsMargins(6, 6, 6, 6)

        self.main_h_layout = QHBoxLayout()
        self.controlArea.layout().addLayout(self.main_h_layout)

        self.sidebar = QWidget()
        self.sidebar_layout = QVBoxLayout()
        self.sidebar_layout.setContentsMargins(0, 0, 6, 0)
        self.sidebar.setLayout(self.sidebar_layout)
        self.sidebar.setMinimumWidth(260)
        self.sidebar.setMaximumWidth(340)

        box_params = gui.widgetBox(self.sidebar, "Extraction & Display")
        gui.doubleSpin(
            box_params, self, "prob_threshold", 0.01, 1.0, 0.05,
            label="Min Topic Probability:",
            callback=self._on_prob_threshold_changed
        )
        gui.comboBox(
            box_params, self, "metric_mode",
            label="Metric:",
            items=["Raw Co-occurrence Weight", "Normalized PMI"],
            sendSelectedValue=False,
            callback=self._on_metric_changed
        )
        gui.checkBox(
            box_params, self, "draw_bubbles",
            label="Bubble mode (Proportional circles)",
            callback=self._update_matrix_view
        )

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
            b.setStyleSheet("font-size: 10px; padding: 2px 5px; color: #475569; border: 1px solid #e2e8f0; border-radius: 3px; background: #f8fafc;")
            quick_row.addWidget(b)
        btn_all.clicked.connect(self._select_all_entities)
        btn_none.clicked.connect(self._select_none_entities)
        btn_top15.clicked.connect(lambda: self._select_top_n(15))
        btn_top30.clicked.connect(lambda: self._select_top_n(30))
        box_entities.layout().addLayout(quick_row)

        self.lbl_selected_status = QLabel("0 selected")
        self.lbl_selected_status.setStyleSheet("font-size: 10px; color: #64748b; margin-top: 2px;")
        box_entities.layout().addWidget(self.lbl_selected_status)

        self.entity_list = QListWidget()
        self.entity_list.setSpacing(2)
        self.entity_list.setStyleSheet("""
            QListWidget { border: 1px solid #e2e8f0; border-radius: 6px; background-color: #ffffff; }
            QListWidget::item { border-bottom: 1px solid #f1f5f9; border-radius: 4px; padding: 2px; }
            QListWidget::item:selected { background-color: #ffedd5; }
            QListWidget::item:hover:!selected { background-color: #f8fafc; }
        """)
        self.entity_list.itemClicked.connect(self._on_entity_item_clicked)
        box_entities.layout().addWidget(self.entity_list, 1)

        self.main_h_layout.addWidget(self.sidebar)

        self.right_container = QWidget()
        self.right_layout = QVBoxLayout(self.right_container)
        self.right_layout.setContentsMargins(0, 0, 0, 0)
        self.main_h_layout.addWidget(self.right_container, 1)

        self.stacked = QStackedLayout()
        self.right_layout.addLayout(self.stacked)

        self.lbl_empty = QLabel("Connect a Corpus containing NER and TOPICS annotations.")
        self.lbl_empty.setAlignment(Qt.AlignCenter)
        self.lbl_empty.setStyleSheet("color: #94a3b8; font-size: 13pt; background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px;")
        self.stacked.addWidget(self.lbl_empty)

        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setStyleSheet("background-color: white; border: 1px solid #e2e8f0; border-radius: 6px;")

        self.matrix_diagram = EntityMatrixDiagram()
        self.matrix_diagram.cellClicked.connect(self._on_matrix_cell_clicked)
        self.scroll_area.setWidget(self.matrix_diagram)
        self.stacked.addWidget(self.scroll_area)

        self.stacked.setCurrentWidget(self.lbl_empty)

    def hideEvent(self, event):
        super().hideEvent(event)
        self.search_query = ""
        self.txt_search.clear()

    @Inputs.data
    def set_data(self, corpus):
        self.corpus = corpus
        self.Warning.no_topics.clear()
        self.Warning.no_ner.clear()

        if corpus is None or len(corpus) == 0:
            self.extracted_data = {"topics": [], "entities": [], "articles": [], "linksRaw": [], "linksPmi": []}
            self.selected_entity_ids.clear()
            self._populate_entity_list()
            self.stacked.setCurrentWidget(self.lbl_empty)
            return

        domain = corpus.domain
        meta_names = [m.name for m in domain.metas]

        has_topics = any(name in meta_names for name in ["TOPICS", "topics_json", "topics"])
        if not has_topics:
            self.Warning.no_topics()

        has_ner = any(name in meta_names for name in ["NER_PER", "NER_ORG", "NER_LOC", "NER_MISC", "entities_person", "entities_json"])
        if not has_ner:
            self.Warning.no_ner()

        self._process_corpus()

    def _process_corpus(self):
        if self.corpus is None:
            return

        self.extracted_data = extract_corpus_data(self.corpus, self.prob_threshold)

        self._populate_entity_list()
        self._update_matrix_view()

    def _populate_entity_list(self):
        self._syncing_list = True
        try:
            self.entity_list.clear()
            entities = self.extracted_data.get("entities", [])
            topics_map = {t["id"]: t["color"] for t in self.extracted_data.get("topics", [])}

            filtered = []
            for e in entities:
                matches_type = (e["type"] in self.active_type_filters)
                matches_search = (not self.search_query or self.search_query.lower() in e["name"].lower())
                if matches_type and matches_search:
                    filtered.append(e)

            for e in filtered[:120]:
                top_topic_color = None
                if e.get("topics"):
                    top_t_id = max(e["topics"].keys(), key=lambda k: e["topics"][k])
                    top_topic_color = topics_map.get(top_t_id)

                is_sel = e["id"] in self.selected_entity_ids
                item = QListWidgetItem()
                item.setData(Qt.UserRole, e["id"])
                widget = EntityListItemWidget(e["name"], e["type"], e["freq"], top_topic_color, is_sel)
                self.entity_list.addItem(item)
                self.entity_list.setItemWidget(item, widget)

            self.lbl_selected_status.setText(f"{len(self.selected_entity_ids)} selected of {len(entities)}")
        finally:
            self._syncing_list = False

    def _on_entity_item_clicked(self, item):
        ent_id = item.data(Qt.UserRole)
        if ent_id in self.selected_entity_ids:
            self.selected_entity_ids.remove(ent_id)
        else:
            self.selected_entity_ids.add(ent_id)

        widget = self.entity_list.itemWidget(item)
        if widget and hasattr(widget, "set_checked"):
            widget.set_checked(ent_id in self.selected_entity_ids)

        all_ents = self.extracted_data.get("entities", [])
        self.lbl_selected_status.setText(f"{len(self.selected_entity_ids)} selected of {len(all_ents)}")
        self._update_matrix_view()

    def _select_all_entities(self):
        for i in range(self.entity_list.count()):
            item = self.entity_list.item(i)
            ent_id = item.data(Qt.UserRole)
            self.selected_entity_ids.add(ent_id)
            widget = self.entity_list.itemWidget(item)
            if widget and hasattr(widget, "set_checked"):
                widget.set_checked(True)
        all_ents = self.extracted_data.get("entities", [])
        self.lbl_selected_status.setText(f"{len(self.selected_entity_ids)} selected of {len(all_ents)}")
        self._update_matrix_view()

    def _select_none_entities(self):
        self.selected_entity_ids.clear()
        for i in range(self.entity_list.count()):
            item = self.entity_list.item(i)
            widget = self.entity_list.itemWidget(item)
            if widget and hasattr(widget, "set_checked"):
                widget.set_checked(False)
        all_ents = self.extracted_data.get("entities", [])
        self.lbl_selected_status.setText(f"0 selected of {len(all_ents)}")
        self._update_matrix_view()

    def _select_top_n(self, n):
        self.selected_entity_ids.clear()
        for i in range(self.entity_list.count()):
            item = self.entity_list.item(i)
            ent_id = item.data(Qt.UserRole)
            widget = self.entity_list.itemWidget(item)
            if i < n:
                self.selected_entity_ids.add(ent_id)
                if widget and hasattr(widget, "set_checked"):
                    widget.set_checked(True)
            else:
                if widget and hasattr(widget, "set_checked"):
                    widget.set_checked(False)
        all_ents = self.extracted_data.get("entities", [])
        self.lbl_selected_status.setText(f"{len(self.selected_entity_ids)} selected of {len(all_ents)}")
        self._update_matrix_view()

    def _on_type_filter_toggled(self, cat, is_checked):
        curr = set(self.active_type_filters)
        if is_checked:
            curr.add(cat)
        else:
            curr.discard(cat)
        self.active_type_filters = list(curr)
        self._populate_entity_list()

    def _on_search_changed(self, text):
        self.search_query = text
        self._populate_entity_list()

    def _on_prob_threshold_changed(self):
        self._process_corpus()

    def _on_metric_changed(self):
        self._update_matrix_view()

    def _update_matrix_view(self):
        all_ents = self.extracted_data.get("entities", [])
        topics = self.extracted_data.get("topics", [])

        selected_ents = [e for e in all_ents if e["id"] in self.selected_entity_ids]

        if not selected_ents or not topics:
            self.stacked.setCurrentWidget(self.lbl_empty)
            return

        is_pmi = (self.metric_mode == 1)
        links = self.extracted_data.get("linksPmi" if is_pmi else "linksRaw", [])

        link_map = {}
        cooccur_map = {}
        for l in links:
            k = (l["source"], l["target"])
            link_map[k] = l["weight"]
            cooccur_map[k] = l.get("cooccur", 1)

        matrix = []
        cooccur_matrix = []

        for ent in selected_ents:
            row = []
            cooccur_row = []
            for top in topics:
                k = (ent["id"], top["id"])
                val = link_map.get(k, 0.0)
                co = cooccur_map.get(k, 0)
                row.append(val)
                cooccur_row.append(co)
            matrix.append(row)
            cooccur_matrix.append(cooccur_row)

        self.matrix_diagram.set_data(
            selected_ents, topics, matrix, cooccur_matrix, self.draw_bubbles
        )
        self.stacked.setCurrentWidget(self.scroll_area)

    def _on_matrix_cell_clicked(self, entity_name, topic_name):
        pass

if __name__ == "__main__":
    from AnyQt.QtWidgets import QApplication
    app = QApplication([])
    w = OWEntityTopicMatrix()
    w.show()
    app.exec()
