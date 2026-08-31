import sys
import json
import datetime
from collections import defaultdict
import numpy as np

from AnyQt.QtCore import Qt, QAbstractTableModel, QModelIndex, QSize
from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QCheckBox, QTableView, QHeaderView, QAbstractItemView,
    QLineEdit, QListWidget, QListWidgetItem, QComboBox
)

from Orange.widgets.widget import OWWidget, Input, Output, Msg
from Orange.widgets import gui
from Orange.widgets.settings import Setting
from Orange.data import Table, Domain, ContinuousVariable, StringVariable, TimeVariable

try:
    from orangecontrib.text.corpus import Corpus
except ImportError:
    Corpus = None

def _safe_float(val, default=0.0):
    if val is None:
        return default
    if isinstance(val, (int, float)):
        return float(val) if not np.isnan(val) else default
    s = str(val).strip()
    if not s or s in ("?", "nan", "None"):
        return default
    try:
        return float(s)
    except ValueError:
        return default

def _format_date_val(raw):
    if raw is None:
        return ""
    s_raw = str(raw).strip()
    if s_raw in ("?", "nan", "None", ""):
        return ""

    val_num = None
    if isinstance(raw, (int, float)):
        val_num = float(raw)
    else:
        try:
            val_num = float(s_raw)
        except ValueError:
            pass

    if val_num is not None:
        if val_num > 1000000000000:
            val_num /= 1000.0
        if 100000000 < val_num < 4000000000:
            dt = datetime.datetime.fromtimestamp(val_num)
            return dt.strftime("%Y-%m-%d %H:%M")

    return s_raw

class FastTablePreviewModel(QAbstractTableModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.headers = []
        self.rows = []

    def set_table(self, table):
        self.beginResetModel()
        if table is None or len(table) == 0:
            self.headers = []
            self.rows = []
        else:
            attrs = table.domain.attributes
            metas = table.domain.metas
            self.headers = [v.name for v in attrs] + [v.name for v in metas]
            n_attrs = len(attrs)
            n_rows = min(15, len(table))
            self.rows = []
            for r in range(n_rows):
                row_vals = []
                for c in range(len(self.headers)):
                    if c < n_attrs:
                        val = table.X[r, c]
                        row_vals.append(f"{val:.2f}" if isinstance(val, float) and not np.isnan(val) else str(val))
                    else:
                        m_idx = c - n_attrs
                        val = table.metas[r, m_idx]
                        row_vals.append("" if val is None or str(val) in ("nan", "?", "None") else str(val))
                self.rows.append(row_vals)
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return len(self.headers)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        if role == Qt.DisplayRole:
            return self.rows[index.row()][index.column()]
        return None

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role == Qt.DisplayRole and orientation == Qt.Horizontal:
            if section < len(self.headers):
                return self.headers[section]
        return super().headerData(section, orientation, role)

class FeatureBadgeItemWidget(QWidget):
    def __init__(self, var_name, var_type_code, group_tag="", is_checked=True, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 2, 4, 2)
        layout.setSpacing(6)

        self.chk = QCheckBox()
        self.chk.setChecked(is_checked)
        layout.addWidget(self.chk)

        colors = {
            "S": ("#e0f2fe", "#0369a1"),
            "N": ("#dcfce7", "#15803d"),
            "T": ("#ede9fe", "#6d28d9"),
            "C": ("#fef3c7", "#b45309")
        }
        bg, fg = colors.get(var_type_code, ("#f1f5f9", "#475569"))

        lbl_badge = QLabel(f" {var_type_code} ")
        lbl_badge.setStyleSheet(f"font-size: 10px; font-weight: bold; background: {bg}; color: {fg}; border-radius: 3px; padding: 1px 3px;")
        layout.addWidget(lbl_badge)

        self.lbl_name = QLabel(var_name)
        self.lbl_name.setStyleSheet("font-size: 11px; color: #1e293b; font-weight: 500;")
        layout.addWidget(self.lbl_name)

        if group_tag:
            lbl_group = QLabel(f"[{group_tag}]")
            lbl_group.setStyleSheet("font-size: 9px; color: #94a3b8; padding-left: 2px;")
            layout.addWidget(lbl_group)

        layout.addStretch()

class OWCorpusAttributeExtractor(OWWidget):
    name = "Corpus Attribute Extractor"
    description = "Universal attribute extractor, unroller, and grouper for corpus metadata, NER, and Topics."
    icon = "icons/corpus_attribute_extractor.svg"
    priority = 25
    
    want_main_area = False

    class Inputs:
        corpus = Input("Corpus", Corpus) if Corpus else None

    class Outputs:
        table = Output("Data", Table)

    class Warning(OWWidget.Warning):
        no_ner = Msg("Corpus lacks NER annotations.")
        no_topics = Msg("Corpus lacks TOPICS annotations.")

    granularity_mode = Setting(0)
    selected_targets = Setting([], schema_only=True)
    index_key = Setting("Auto / URL")
    selected_columns = Setting([], schema_only=True)
    search_query = Setting("", schema_only=True)
    auto_apply = Setting(True)

    def __init__(self):
        super().__init__()
        self.corpus = None
        self._parsed_data = None
        self._col_widgets = {}
        self._target_widgets = {}
        self._syncing_cols = False
        self._syncing_targets = False

        self.resize(1500, 800)
        self.controlArea.layout().setContentsMargins(6, 6, 6, 6)

        self.main_h_layout = QHBoxLayout()
        self.controlArea.layout().addLayout(self.main_h_layout)

        self.sidebar = QWidget()
        self.sidebar.setFixedWidth(310)
        self.sidebar_layout = QVBoxLayout()
        self.sidebar_layout.setContentsMargins(0, 0, 6, 0)
        self.sidebar.setLayout(self.sidebar_layout)

        box_target = gui.widgetBox(self.sidebar, "Target Content")
        self.target_list_widget = QListWidget()
        self.target_list_widget.setMinimumHeight(130)
        self.target_list_widget.setSpacing(1)
        self.target_list_widget.setStyleSheet("""
            QListWidget { border: 1px solid #e2e8f0; border-radius: 4px; background: #ffffff; }
            QListWidget::item { border-bottom: 1px solid #f8fafc; }
        """)
        self.target_list_widget.itemClicked.connect(self._on_target_item_clicked)
        box_target.layout().addWidget(self.target_list_widget, 1)
        self._render_target_list()

        box_mode = gui.widgetBox(self.sidebar, "Output Granularity")
        gui.comboBox(
            box_mode, self, "granularity_mode",
            items=[
                "Expanded Mentions (1 row per occurrence)",
                "Aggregated Catalog (Unique items)",
                "Wide Document Table (1 row per article)"
            ],
            callback=self._on_mode_changed
        )

        box_index = gui.widgetBox(self.sidebar, "Primary Index")
        self.cb_index_key = QComboBox()
        self.cb_index_key.addItem("Auto / URL")
        self.cb_index_key.currentTextChanged.connect(self._on_index_key_changed)
        box_index.layout().addWidget(self.cb_index_key)

        box_columns = gui.widgetBox(self.sidebar, "Exportable Attributes")

        filter_row = QHBoxLayout()
        self.txt_col_search = QLineEdit()
        self.txt_col_search.setPlaceholderText("Filter attributes...")
        self.txt_col_search.setStyleSheet("padding: 3px 6px; font-size: 11px; border: 1px solid #cbd5e1; border-radius: 4px;")
        self.txt_col_search.textChanged.connect(self._on_col_search_changed)
        filter_row.addWidget(self.txt_col_search, 1)

        btn_select_all = QPushButton("All")
        btn_select_all.setStyleSheet("font-size: 10px; padding: 3px 6px; color: #475569; border: 1px solid #e2e8f0; border-radius: 3px; background: #f8fafc;")
        btn_select_all.clicked.connect(self._select_all_columns)
        filter_row.addWidget(btn_select_all)

        btn_clear_all = QPushButton("Clear")
        btn_clear_all.setStyleSheet("font-size: 10px; padding: 3px 6px; color: #475569; border: 1px solid #e2e8f0; border-radius: 3px; background: #f8fafc;")
        btn_clear_all.clicked.connect(self._clear_all_columns)
        filter_row.addWidget(btn_clear_all)
        box_columns.layout().addLayout(filter_row)

        self.col_list_widget = QListWidget()
        self.col_list_widget.setMinimumHeight(160)
        self.col_list_widget.setSpacing(1)
        self.col_list_widget.setStyleSheet("""
            QListWidget { border: 1px solid #e2e8f0; border-radius: 4px; background: #ffffff; }
            QListWidget::item { border-bottom: 1px solid #f8fafc; }
        """)
        self.col_list_widget.itemClicked.connect(self._on_col_item_clicked)
        box_columns.layout().addWidget(self.col_list_widget, 1)

        self.sidebar_layout.setStretchFactor(box_target, 1)
        self.sidebar_layout.setStretchFactor(box_columns, 1)


        gui.auto_commit(self.sidebar, self, "auto_apply", "Extract Attributes", box=False)

        self.main_h_layout.addWidget(self.sidebar, 0)

        self.right_container = QWidget()
        self.right_layout = QVBoxLayout()
        self.right_layout.setContentsMargins(0, 0, 0, 0)
        self.right_container.setLayout(self.right_layout)

        box_preview = gui.widgetBox(self.right_container, "Data Preview (Top 15 Rows)")
        self.preview_model = FastTablePreviewModel()
        self.preview_table = QTableView()
        self.preview_table.setModel(self.preview_model)
        self.preview_table.setAlternatingRowColors(True)
        self.preview_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.preview_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.preview_table.horizontalHeader().setStretchLastSection(True)
        self.preview_table.horizontalHeader().setDefaultSectionSize(120)
        self.preview_table.setStyleSheet("""
            QTableView { border: 1px solid #e2e8f0; border-radius: 6px; background-color: #ffffff; gridline-color: #f1f5f9; font-size: 11px; }
            QHeaderView::section { background-color: #f8fafc; color: #475569; font-weight: bold; border: 1px solid #e2e8f0; padding: 5px; font-size: 11px; }
        """)
        box_preview.layout().addWidget(self.preview_table, 1)

        self.main_h_layout.addWidget(self.right_container, 1)

    def sizeHint(self):
        return QSize(1500, 850)

    def minimumSizeHint(self):
        return QSize(950, 650)

    def hideEvent(self, event):
        super().hideEvent(event)
        self.search_query = ""
        self.txt_col_search.clear()

    def _render_target_list(self):
        self._syncing_targets = True
        try:
            self.target_list_widget.clear()
            self._target_widgets.clear()



            targets = [
                ("PER", "PER (Persons)", "S"),
                ("ORG", "ORG (Organizations)", "S"),
                ("LOC", "LOC (Locations)", "S"),
                ("MISC", "MISC (Miscellaneous)", "S"),
                ("TOPICS", "TOPICS (Topic Probabilities)", "C"),
                ("ARTICLES", "ARTICLES (Document Rows)", "S")
            ]

            for code, label, tcode in targets:
                is_sel = code in self.selected_targets
                item = QListWidgetItem()
                item.setData(Qt.UserRole, code)

                widget = FeatureBadgeItemWidget(label, tcode, "Target", is_sel)
                widget.chk.clicked.connect(lambda checked, c=code: self._on_target_checkbox_toggled(c, checked))

                self.target_list_widget.addItem(item)
                self.target_list_widget.setItemWidget(item, widget)
                self._target_widgets[code] = widget
        finally:
            self._syncing_targets = False

    def _on_target_item_clicked(self, item):
        code = item.data(Qt.UserRole)
        w = self.target_list_widget.itemWidget(item)
        if w and hasattr(w, "chk"):
            new_checked = not w.chk.isChecked()
            w.chk.setChecked(new_checked)
            self._on_target_checkbox_toggled(code, new_checked)

    def _on_target_checkbox_toggled(self, category, is_checked):
        if is_checked and category not in self.selected_targets:
            self.selected_targets.append(category)
        elif not is_checked and category in self.selected_targets:
            self.selected_targets.remove(category)
        self._update_column_list()
        self.commit.deferred()

    def _on_mode_changed(self):
        self._update_column_list()
        self.commit.deferred()

    def _on_index_key_changed(self, text):
        self.index_key = text
        self.commit.deferred()

    def _on_settings_changed(self):
        self.commit.deferred()

    def _on_col_search_changed(self, text):
        self.search_query = text
        self._render_column_list()

    def _on_col_item_clicked(self, item):
        col_name = item.data(Qt.UserRole)
        w = self.col_list_widget.itemWidget(item)
        if w and hasattr(w, "chk"):
            new_checked = not w.chk.isChecked()
            w.chk.setChecked(new_checked)
            if new_checked and col_name not in self.selected_columns:
                self.selected_columns.append(col_name)
            elif not new_checked and col_name in self.selected_columns:
                self.selected_columns.remove(col_name)
            self.commit.deferred()

    def _get_all_available_columns(self):
        mode = self.granularity_mode
        cols = []

        if not self.selected_targets:
            return cols

        if mode == 0:
            cols.append(("Record_Type", "S", "Core"))
            cols.append(("Item_Name", "S", "Target"))
            cols.append(("Category", "S", "Target"))
            cols.append(("Item_Type", "S", "Target"))
            cols.append(("Score_Weight", "N", "Target"))
            if self.corpus is not None and self.corpus.domain is not None:
                for v in self.corpus.domain.metas + self.corpus.domain.attributes:
                    if v.name not in ("NER_PER", "NER_ORG", "NER_LOC", "NER_MISC", "TOPICS", "entities_json", "topics_json", "entities_person", "entities_org", "entities_loc", "entities_misc", "topics"):
                        type_c = "N" if isinstance(v, ContinuousVariable) else ("T" if isinstance(v, TimeVariable) else "S")
                        cols.append((v.name, type_c, "Doc Meta"))
        elif mode == 1:
            cols.append(("Record_Type", "S", "Core"))
            cols.append(("Item_Name", "S", "Target"))
            cols.append(("Category", "S", "Target"))
            cols.append(("Item_Type", "S", "Target"))
            cols.append(("Top_Associated", "S", "Target"))
            cols.append(("Total_Mentions", "N", "Agg"))
            cols.append(("Article_Count", "N", "Agg"))
            if "TOPICS" in self.selected_targets:
                cols.append(("Mean_Probability", "N", "Agg"))
                cols.append(("Max_Probability", "N", "Agg"))
        else:
            cols.append(("Article_Index", "N", "Core"))
            if self.corpus is not None and self.corpus.domain is not None:
                for v in self.corpus.domain.metas + self.corpus.domain.attributes:
                    if v.name not in ("NER_PER", "NER_ORG", "NER_LOC", "NER_MISC", "TOPICS", "entities_json", "topics_json", "entities_person", "entities_org", "entities_loc", "entities_misc", "topics"):
                        type_c = "N" if isinstance(v, ContinuousVariable) else ("T" if isinstance(v, TimeVariable) else "S")
                        cols.append((v.name, type_c, "Doc Meta"))
            if "TOPICS" in self.selected_targets and self._parsed_data:
                for t_name in sorted(self._parsed_data["unique_topics"].keys()):
                    clean_t = t_name.replace(" ", "_").replace("-", "_")
                    cols.append((f"Topic_{clean_t}", "N", "Topic Model"))
                cols.append(("Primary_Topic", "S", "Topic Model"))
            has_ner_target = any(c in self.selected_targets for c in ["PER", "ORG", "LOC", "MISC"])
            if has_ner_target:
                cols.extend([
                    ("Count_PER", "N", "NER Count"),
                    ("Count_ORG", "N", "NER Count"),
                    ("Count_LOC", "N", "NER Count"),
                    ("Count_MISC", "N", "NER Count"),
                    ("Total_Entities", "N", "NER Count"),
                    ("Top_Person", "S", "NER Count")
                ])

        return cols

    def _update_column_list(self, reset_to_default=False):
        available_tuples = self._get_all_available_columns()
        avail_names = [t[0] for t in available_tuples]

        if reset_to_default:
            self.selected_columns = []
        else:
            self.selected_columns = [c for c in self.selected_columns if c in avail_names]

        self._render_column_list()
        self._update_index_key_combo()

    def _render_column_list(self):
        self._syncing_cols = True
        try:
            self.col_list_widget.clear()
            self._col_widgets.clear()

            available_tuples = self._get_all_available_columns()
            q = self.search_query.lower().strip()

            for col_name, col_type, group_tag in available_tuples:
                if q and q not in col_name.lower() and q not in group_tag.lower():
                    continue

                is_sel = col_name in self.selected_columns
                item = QListWidgetItem()
                item.setData(Qt.UserRole, col_name)

                widget = FeatureBadgeItemWidget(col_name, col_type, group_tag, is_sel)
                widget.chk.clicked.connect(lambda checked, cn=col_name: self._on_checkbox_toggled(cn, checked))

                self.col_list_widget.addItem(item)
                self.col_list_widget.setItemWidget(item, widget)
                self._col_widgets[col_name] = widget
        finally:
            self._syncing_cols = False

    def _on_checkbox_toggled(self, col_name, is_checked):
        if is_checked and col_name not in self.selected_columns:
            self.selected_columns.append(col_name)
        elif not is_checked and col_name in self.selected_columns:
            self.selected_columns.remove(col_name)
        self.commit.deferred()

    def _select_all_columns(self):
        available_tuples = self._get_all_available_columns()
        self.selected_columns = [t[0] for t in available_tuples]
        self._render_column_list()
        self.commit.deferred()

    def _clear_all_columns(self):
        self.selected_columns = []
        self._render_column_list()
        self.commit.deferred()

    def _update_index_key_combo(self):
        self.cb_index_key.blockSignals(True)
        self.cb_index_key.clear()
        self.cb_index_key.addItem("Auto / URL")

        available_tuples = self._get_all_available_columns()
        for col_name, col_type, group_tag in available_tuples:
            if col_name != "Auto / URL":
                self.cb_index_key.addItem(col_name)

        idx = self.cb_index_key.findText(self.index_key)
        if idx >= 0:
            self.cb_index_key.setCurrentIndex(idx)
        else:
            self.cb_index_key.setCurrentIndex(0)
            self.index_key = "Auto / URL"
        self.cb_index_key.blockSignals(False)

    @Inputs.corpus
    def set_corpus(self, corpus):
        self.corpus = corpus
        self.Warning.no_ner.clear()
        self.Warning.no_topics.clear()

        if self.corpus is None or self.corpus.domain is None or len(self.corpus) == 0:
            self._parsed_data = None
            self._update_index_key_combo()
            self._update_column_list()
            self.preview_model.set_table(None)
            self.Outputs.table.send(None)
            return

        self._parse_corpus()
        self._update_index_key_combo()
        self._update_column_list()
        self.commit.now()

    def _parse_corpus(self):
        domain = self.corpus.domain
        meta_names = [m.name for m in domain.metas]

        per_idx = meta_names.index("NER_PER") if "NER_PER" in meta_names else (meta_names.index("entities_person") if "entities_person" in meta_names else -1)
        org_idx = meta_names.index("NER_ORG") if "NER_ORG" in meta_names else (meta_names.index("entities_org") if "entities_org" in meta_names else -1)
        loc_idx = meta_names.index("NER_LOC") if "NER_LOC" in meta_names else (meta_names.index("entities_loc") if "entities_loc" in meta_names else -1)
        misc_idx = meta_names.index("NER_MISC") if "NER_MISC" in meta_names else (meta_names.index("entities_misc") if "entities_misc" in meta_names else -1)
        ent_json_idx = meta_names.index("entities_json") if "entities_json" in meta_names else -1

        top_json_idx = meta_names.index("TOPICS") if "TOPICS" in meta_names else (meta_names.index("topics_json") if "topics_json" in meta_names else (meta_names.index("topics") if "topics" in meta_names else -1))

        if per_idx == -1 and org_idx == -1 and loc_idx == -1 and misc_idx == -1 and ent_json_idx == -1:
            self.Warning.no_ner()

        if top_json_idx == -1:
            self.Warning.no_topics()

        articles = []
        unique_entities = defaultdict(lambda: {"type": "MISC", "count": 0, "articles": set(), "topics": defaultdict(float)})
        unique_topics = defaultdict(lambda: {"count": 0, "probs": [], "articles": set(), "entities": defaultdict(int)})

        corpus_vars = list(domain.metas) + list(domain.attributes)

        for i, inst in enumerate(self.corpus):
            doc_meta_dict = {}
            for v in corpus_vars:
                if v.name not in ("NER_PER", "NER_ORG", "NER_LOC", "NER_MISC", "TOPICS", "entities_json", "topics_json", "entities_person", "entities_org", "entities_loc", "entities_misc", "topics"):
                    raw_val = inst[v]
                    if isinstance(v, TimeVariable) or "date" in v.name.lower() or "time" in v.name.lower():
                        doc_meta_dict[v.name] = _format_date_val(raw_val)
                    elif isinstance(v, ContinuousVariable):
                        doc_meta_dict[v.name] = _safe_float(raw_val, 0.0)
                    else:
                        doc_meta_dict[v.name] = str(raw_val) if raw_val is not None and str(raw_val) not in ("nan", "?", "None") else ""

            doc_ents = {}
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
                                        doc_ents[c_name] = ctype
                    except Exception:
                        pass

            def parse_col(col_idx, ent_type):
                if col_idx >= 0:
                    val = inst.metas[col_idx]
                    if val and str(val) != "nan" and str(val) != "":
                        for name_item in str(val).split(","):
                            c_name = name_item.strip()
                            if c_name and len(c_name) > 1:
                                doc_ents[c_name] = ent_type

            parse_col(per_idx, "PER")
            parse_col(org_idx, "ORG")
            parse_col(loc_idx, "LOC")
            parse_col(misc_idx, "MISC")

            doc_topics = {}
            if top_json_idx >= 0:
                t_val = inst.metas[top_json_idx]
                if t_val and str(t_val) != "nan":
                    try:
                        p_top = json.loads(str(t_val))
                        if isinstance(p_top, list):
                            for item in p_top:
                                if isinstance(item, dict):
                                    t_name = str(item.get("name", "")).strip()
                                    t_prob = _safe_float(item.get("value", 0.0))
                                    if t_name and t_prob > 0:
                                        doc_topics[t_name] = t_prob
                        elif isinstance(p_top, dict):
                            for t_name, t_prob in p_top.items():
                                if _safe_float(t_prob) > 0:
                                    doc_topics[str(t_name).strip()] = _safe_float(t_prob)
                    except Exception:
                        pass

            for e_name, e_type in doc_ents.items():
                unique_entities[e_name]["type"] = e_type
                unique_entities[e_name]["count"] += 1
                unique_entities[e_name]["articles"].add(i)
                for t_name, t_prob in doc_topics.items():
                    unique_entities[e_name]["topics"][t_name] += t_prob

            for t_name, t_prob in doc_topics.items():
                unique_topics[t_name]["count"] += 1
                unique_topics[t_name]["probs"].append(t_prob)
                unique_topics[t_name]["articles"].add(i)
                for e_name in doc_ents:
                    unique_topics[t_name]["entities"][e_name] += 1

            articles.append({
                "index": i,
                "meta": doc_meta_dict,
                "entities": doc_ents,
                "topics": doc_topics
            })

        self._parsed_data = {
            "articles": articles,
            "unique_entities": unique_entities,
            "unique_topics": unique_topics
        }

    @gui.deferred
    def commit(self):
        if not self.corpus or not self._parsed_data:
            self.preview_model.set_table(None)
            self.Outputs.table.send(None)
            return

        articles = self._parsed_data["articles"]
        unique_entities = self._parsed_data["unique_entities"]
        unique_topics = self._parsed_data["unique_topics"]

        mode = self.granularity_mode

        if mode == 0:
            table = self._build_expanded_table(articles)
        elif mode == 1:
            table = self._build_catalog_table(unique_entities, unique_topics)
        else:
            table = self._build_wide_table(articles, unique_topics)

        filtered_table = self._filter_table_columns(table)
        self.Outputs.table.send(filtered_table)

        self.preview_model.set_table(filtered_table)

    def _filter_table_columns(self, table):
        if not table or not self.selected_columns:
            return None

        wanted = set(self.selected_columns)
        new_attrs = [v for v in table.domain.attributes if v.name in wanted]
        new_metas = [v for v in table.domain.metas if v.name in wanted]

        if not new_attrs and not new_metas:
            return None

        domain = Domain(new_attrs, metas=new_metas)

        attr_idx = [table.domain.attributes.index(v) for v in new_attrs]
        meta_idx = [table.domain.metas.index(v) for v in new_metas]

        new_X = table.X[:, attr_idx] if new_attrs and table.X.shape[1] > 0 else np.empty((len(table), 0))
        new_metas_arr = table.metas[:, meta_idx] if new_metas and table.metas.shape[1] > 0 else np.empty((len(table), 0), dtype=object)

        return Table.from_numpy(domain, X=new_X, metas=new_metas_arr)

    def _build_expanded_table(self, articles):
        rows_x = []
        rows_metas = []

        var_type = StringVariable("Record_Type")
        var_name = StringVariable("Item_Name")
        var_cat = StringVariable("Category")
        var_itype = StringVariable("Item_Type")
        var_score = ContinuousVariable("Score_Weight")

        corpus_meta_vars = []
        if self.corpus is not None and self.corpus.domain is not None:
            for v in self.corpus.domain.metas + self.corpus.domain.attributes:
                if v.name not in ("NER_PER", "NER_ORG", "NER_LOC", "NER_MISC", "TOPICS", "entities_json", "topics_json", "entities_person", "entities_org", "entities_loc", "entities_misc", "topics"):
                    corpus_meta_vars.append(StringVariable(v.name) if not isinstance(v, ContinuousVariable) else ContinuousVariable(v.name))

        metas_list = [var_type, var_name, var_cat, var_itype] + [v for v in corpus_meta_vars if not isinstance(v, ContinuousVariable)]
        attrs_list = [var_score] + [v for v in corpus_meta_vars if isinstance(v, ContinuousVariable)]

        domain = Domain(attrs_list, metas=metas_list)

        for art in articles:
            m_dict = art["meta"]
            doc_meta_vals = [m_dict.get(v.name, "") for v in metas_list[4:]]
            doc_attr_vals = [_safe_float(m_dict.get(v.name, 0.0)) for v in attrs_list[1:]]

            for e_name, e_type in art["entities"].items():
                if e_type in self.selected_targets:
                    rows_x.append([1.0] + doc_attr_vals)
                    rows_metas.append([f"Entity_{e_type}", e_name, "Entity", e_type] + doc_meta_vals)

            if "TOPICS" in self.selected_targets:
                for t_name, t_prob in art["topics"].items():
                    rows_x.append([float(t_prob)] + doc_attr_vals)
                    rows_metas.append(["Topic", t_name, "Topic", "TOPIC"] + doc_meta_vals)

            if "ARTICLES" in self.selected_targets:
                art_title = str(m_dict.get("title", f"Article #{art['index'] + 1}"))
                rows_x.append([1.0] + doc_attr_vals)
                rows_metas.append(["Article", art_title, "Article", "ARTICLE"] + doc_meta_vals)

        if not rows_x:
            return None

        arr_x = np.array(rows_x, dtype=float)
        arr_metas = np.array(rows_metas, dtype=object)
        return Table.from_numpy(domain, X=arr_x, metas=arr_metas)

    def _build_catalog_table(self, unique_entities, unique_topics):
        rows_x = []
        rows_metas = []

        var_type = StringVariable("Record_Type")
        var_name = StringVariable("Item_Name")
        var_cat = StringVariable("Category")
        var_itype = StringVariable("Item_Type")
        var_top_assoc = StringVariable("Top_Associated")

        var_count = ContinuousVariable("Total_Mentions")
        var_art_count = ContinuousVariable("Article_Count")

        domain = Domain(
            [var_count, var_art_count],
            metas=[var_type, var_name, var_cat, var_itype, var_top_assoc]
        )

        filtered_ents = [
            (name, data) for name, data in unique_entities.items()
            if data["type"] in self.selected_targets
        ]
        filtered_ents.sort(key=lambda x: x[1]["count"], reverse=True)

        for name, data in filtered_ents:
            top_topic = max(data["topics"].keys(), key=lambda k: data["topics"][k]) if data["topics"] else ""
            rows_x.append([float(data["count"]), float(len(data["articles"]))])
            rows_metas.append([f"Entity_{data['type']}", name, "Entity", data["type"], top_topic])

        if "TOPICS" in self.selected_targets:
            sorted_topics = sorted(unique_topics.items(), key=lambda x: x[1]["count"], reverse=True)
            for name, data in sorted_topics:
                top_e = max(data["entities"].keys(), key=lambda k: data["entities"][k]) if data["entities"] else ""
                rows_x.append([float(data["count"]), float(len(data["articles"]))])
                rows_metas.append(["Topic", name, "Topic", "TOPIC", top_e])

        if not rows_x:
            return None

        arr_x = np.array(rows_x, dtype=float)
        arr_metas = np.array(rows_metas, dtype=object)
        return Table.from_numpy(domain, X=arr_x, metas=arr_metas)

    def _build_wide_table(self, articles, unique_topics):
        topic_names = sorted(unique_topics.keys())

        attrs = []
        if "TOPICS" in self.selected_targets:
            for t_name in topic_names:
                clean_t = t_name.replace(" ", "_").replace("-", "_")
                attrs.append(ContinuousVariable(f"Topic_{clean_t}"))

        has_ner = any(c in self.selected_targets for c in ["PER", "ORG", "LOC", "MISC"])
        if has_ner:
            if "PER" in self.selected_targets:
                attrs.append(ContinuousVariable("Count_PER"))
            if "ORG" in self.selected_targets:
                attrs.append(ContinuousVariable("Count_ORG"))
            if "LOC" in self.selected_targets:
                attrs.append(ContinuousVariable("Count_LOC"))
            if "MISC" in self.selected_targets:
                attrs.append(ContinuousVariable("Count_MISC"))
            attrs.append(ContinuousVariable("Total_Entities"))

        var_art_idx = ContinuousVariable("Article_Index")
        attrs.insert(0, var_art_idx)

        corpus_meta_vars = []
        if self.corpus is not None and self.corpus.domain is not None:
            for v in self.corpus.domain.metas + self.corpus.domain.attributes:
                if v.name not in ("NER_PER", "NER_ORG", "NER_LOC", "NER_MISC", "TOPICS", "entities_json", "topics_json", "entities_person", "entities_org", "entities_loc", "entities_misc", "topics"):
                    corpus_meta_vars.append(StringVariable(v.name) if not isinstance(v, ContinuousVariable) else ContinuousVariable(v.name))

        var_primary_top = StringVariable("Primary_Topic")
        var_top_per = StringVariable("Top_Person")

        metas_list = [v for v in corpus_meta_vars if not isinstance(v, ContinuousVariable)] + [var_primary_top, var_top_per]
        attrs_list = attrs + [v for v in corpus_meta_vars if isinstance(v, ContinuousVariable)]

        domain = Domain(attrs_list, metas=metas_list)

        rows_x = []
        rows_metas = []

        for art in articles:
            m_dict = art["meta"]
            row_x = [float(art["index"])]

            if "TOPICS" in self.selected_targets:
                for t_name in topic_names:
                    row_x.append(float(art["topics"].get(t_name, 0.0)))

            if has_ner:
                per_c = sum(1 for _, t in art["entities"].items() if t == "PER")
                org_c = sum(1 for _, t in art["entities"].items() if t == "ORG")
                loc_c = sum(1 for _, t in art["entities"].items() if t == "LOC")
                misc_c = sum(1 for _, t in art["entities"].items() if t == "MISC")
                tot_c = len(art["entities"])

                if "PER" in self.selected_targets:
                    row_x.append(float(per_c))
                if "ORG" in self.selected_targets:
                    row_x.append(float(org_c))
                if "LOC" in self.selected_targets:
                    row_x.append(float(loc_c))
                if "MISC" in self.selected_targets:
                    row_x.append(float(misc_c))
                row_x.append(float(tot_c))

            for v in corpus_meta_vars:
                if isinstance(v, ContinuousVariable):
                    row_x.append(_safe_float(m_dict.get(v.name, 0.0)))

            rows_x.append(row_x)

            primary_top = max(art["topics"].keys(), key=lambda k: art["topics"][k]) if art["topics"] else ""
            persons = [name for name, t in art["entities"].items() if t == "PER"]
            top_per = persons[0] if persons else ""

            doc_meta_vals = [m_dict.get(v.name, "") for v in metas_list[:-2]]
            rows_metas.append(doc_meta_vals + [primary_top, top_per])

        if not rows_x:
            return None

        arr_x = np.array(rows_x, dtype=float)
        arr_metas = np.array(rows_metas, dtype=object)
        return Table.from_numpy(domain, X=arr_x, metas=arr_metas)

if __name__ == "__main__":
    from AnyQt.QtWidgets import QApplication
    app = QApplication([])
    w = OWCorpusAttributeExtractor()
    w.show()
    app.exec()
