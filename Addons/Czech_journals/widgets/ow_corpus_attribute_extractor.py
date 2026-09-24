import sys

from AnyQt.QtCore import Qt, QSize
from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTableView, QHeaderView, QAbstractItemView,
    QLineEdit, QListWidget, QListWidgetItem, QComboBox
)

from Orange.widgets.widget import OWWidget, Input, Output, Msg
from Orange.widgets import gui
from Orange.widgets.settings import Setting
from Orange.data import Table, ContinuousVariable, StringVariable, TimeVariable

try:
    from orangecontrib.text.corpus import Corpus
except ImportError:
    Corpus = None

from Addons.Czech_journals.widgets.corpus_attribute_extractor.models import FastTablePreviewModel, FeatureBadgeItemWidget
from Addons.Czech_journals.widgets.corpus_attribute_extractor.extractor import (
    parse_corpus,
    filter_table_columns,
    build_expanded_table,
    build_catalog_table,
    build_wide_table
)
from Addons.Czech_journals.widgets.corpus_attribute_extractor.schema_helper import (
    get_available_targets,
    get_all_available_columns
)
from Addons.Czech_journals.widgets.corpus_attribute_extractor.workers import (
    AttributeParseWorker,
    AttributeTableWorker
)

class OWCorpusAttributeExtractor(OWWidget):
    name = "Corpus Attribute Extractor"
    help = "widgets/corpus_attribute_extractor"
    description = "Universal attribute extractor, unroller, and grouper for corpus metadata, NER, and Topics."
    icon = "icons/corpus_attribute_extractor.svg"
    priority = 42
    category = "Czech Journals"

    want_main_area = False

    class Inputs:
        corpus = Input("Corpus", Corpus) if Corpus else None

    class Outputs:
        table = Output("Data", Table)

    class Warning(OWWidget.Warning):
        no_ner = Msg("Corpus lacks NER annotations. Run NER Labeler first.")
        no_topics = Msg("Corpus lacks TOPICS annotations. Run Topic Map Labeler first.")

    granularity_mode = Setting(0)
    selected_targets = Setting([])
    index_key = Setting("Auto / URL")
    selected_columns = Setting([])
    search_query = Setting("")

    def __init__(self):
        super().__init__()
        self.corpus = None
        self._parsed_data = None
        self._parse_worker = None
        self._table_worker = None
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

        self.apply_btn = QPushButton("Extract Attributes")
        self.apply_btn.clicked.connect(self.commit)
        self.sidebar_layout.addWidget(self.apply_btn)

        self._set_applied()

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

    def _get_available_targets(self):
        return get_available_targets(self._parsed_data)

    def _render_target_list(self):
        self._syncing_targets = True
        try:
            self.target_list_widget.clear()
            self._target_widgets.clear()

            targets = self._get_available_targets()

            for code, label, tcode in targets:
                is_sel = code in self.selected_targets
                item = QListWidgetItem()
                item.setData(Qt.UserRole, code)

                widget = FeatureBadgeItemWidget(label, tcode, "Target", is_sel)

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

    def _set_apply_pending(self):
        self.apply_btn.setEnabled(True)
        self.apply_btn.setText("Extract Attributes")
        self.apply_btn.setStyleSheet(
            "background-color: #FF9800; color: white; padding: 6px; "
            "border-radius: 4px; font-weight: bold;"
        )

    def _set_applied(self):
        self.apply_btn.setEnabled(False)
        self.apply_btn.setText("Applied")
        self.apply_btn.setStyleSheet(
            "background-color: #e2e8f0; color: #94a3b8; padding: 6px; "
            "border-radius: 4px; font-weight: bold; border: 1px solid #cbd5e1;"
        )

    def _on_target_checkbox_toggled(self, category, is_checked):
        if is_checked and category not in self.selected_targets:
            self.selected_targets = self.selected_targets + [category]
        elif not is_checked and category in self.selected_targets:
            self.selected_targets = [x for x in self.selected_targets if x != category]
        self._update_column_list()
        self._set_apply_pending()

    def _on_mode_changed(self):
        self._update_column_list()
        self._set_apply_pending()

    def _on_index_key_changed(self, text):
        self.index_key = text
        self._set_apply_pending()

    def _on_settings_changed(self):
        self._set_apply_pending()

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
                self.selected_columns = self.selected_columns + [col_name]
            elif not new_checked and col_name in self.selected_columns:
                self.selected_columns = [x for x in self.selected_columns if x != col_name]
            self._set_apply_pending()

    def _get_all_available_columns(self):
        return get_all_available_columns(
            self.granularity_mode,
            self.selected_targets,
            self._parsed_data,
            self.corpus,
            self.index_key
        )

    def _update_column_list(self, reset_to_default=False):
        available_tuples = self._get_all_available_columns()
        avail_names = [t[0] for t in available_tuples]

        valid_cols = [c for c in self.selected_columns if c in avail_names]
        if reset_to_default or not valid_cols:
            self.selected_columns = list(avail_names)
        else:
            self.selected_columns = valid_cols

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

                self.col_list_widget.addItem(item)
                self.col_list_widget.setItemWidget(item, widget)
                self._col_widgets[col_name] = widget
        finally:
            self._syncing_cols = False

    def _on_checkbox_toggled(self, col_name, is_checked):
        if is_checked and col_name not in self.selected_columns:
            self.selected_columns = self.selected_columns + [col_name]
        elif not is_checked and col_name in self.selected_columns:
            self.selected_columns = [x for x in self.selected_columns if x != col_name]
        self._set_apply_pending()

    def _select_all_columns(self):
        available_tuples = self._get_all_available_columns()
        self.selected_columns = [t[0] for t in available_tuples]
        self._render_column_list()
        self._set_apply_pending()

    def _clear_all_columns(self):
        self.selected_columns = []
        self._render_column_list()
        self._set_apply_pending()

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

    def _stop_workers(self):
        if self._parse_worker and self._parse_worker.isRunning():
            self._parse_worker.stop()
            if not self._parse_worker.wait(500):
                self._parse_worker.terminate()
                self._parse_worker.wait()
            self._parse_worker = None
        if self._table_worker and self._table_worker.isRunning():
            self._table_worker.stop()
            if not self._table_worker.wait(500):
                self._table_worker.terminate()
                self._table_worker.wait()
            self._table_worker = None

    @Inputs.corpus
    def set_corpus(self, corpus):
        self._stop_workers()
        self.corpus = corpus
        self.Warning.no_ner.clear()
        self.Warning.no_topics.clear()

        if self.corpus is None or self.corpus.domain is None or len(self.corpus) == 0:
            self._parsed_data = None
            self._render_target_list()
            self._update_index_key_combo()
            self._update_column_list(reset_to_default=True)
            self.preview_model.set_table(None)
            self.Outputs.table.send(None)
            return

        self._parse_worker = AttributeParseWorker(self.corpus)
        self._parse_worker.finished.connect(self._on_parse_finished)
        self._parse_worker.start()

    def _on_parse_finished(self, parsed_data):
        self._parsed_data = parsed_data
        if not self._parsed_data["has_ner"]:
            self.Warning.no_ner()
        if not self._parsed_data["has_topics"]:
            self.Warning.no_topics()

        avail = [t[0] for t in self._get_available_targets()]
        valid_selected = [t for t in self.selected_targets if t in avail]
        if not valid_selected:
            self.selected_targets = list(avail)
        else:
            self.selected_targets = valid_selected
        self._render_target_list()
        self._update_index_key_combo()
        self._update_column_list(reset_to_default=False)
        self.commit()

    def commit(self):
        if self.corpus is None or len(self.corpus) == 0 or not self._parsed_data:
            self.preview_model.set_table(None)
            self.Outputs.table.send(None)
            self._set_applied()
            return

        self._set_applied()

        if self._table_worker and self._table_worker.isRunning():
            self._table_worker.stop()
            if not self._table_worker.wait(300):
                self._table_worker.terminate()
                self._table_worker.wait()
            self._table_worker = None

        self._table_worker = AttributeTableWorker(
            self.corpus,
            self._parsed_data,
            self.granularity_mode,
            self.selected_targets,
            self.index_key,
            self.selected_columns
        )
        self._table_worker.finished.connect(self._on_table_finished)
        self._table_worker.start()

    def _on_table_finished(self, filtered_table):
        self.Outputs.table.send(filtered_table)
        self.preview_model.set_table(filtered_table)
        self._set_applied()

    def onDeleteWidget(self):
        self._stop_workers()
        super().onDeleteWidget()

if __name__ == "__main__":
    from AnyQt.QtWidgets import QApplication
    app = QApplication([])
    w = OWCorpusAttributeExtractor()
    w.show()
    app.exec()
