from AnyQt.QtCore import Qt, QSize
from AnyQt.QtWidgets import QListWidgetItem

from Orange.widgets.widget import OWWidget, Input, Output, Msg
from Orange.widgets.settings import Setting
from Orange.data import Table

from Addons.Czech_journals.utils.signals import Corpus

from Addons.Czech_journals.widgets.core_ui import CzechJournalsWidgetBase
from Addons.Czech_journals.widgets.corpus_attribute_extractor.models import FeatureBadgeItemWidget
from Addons.Czech_journals.widgets.corpus_attribute_extractor.schema_helper import (
    get_available_targets,
    get_all_available_columns,
)
from Addons.Czech_journals.widgets.corpus_attribute_extractor.workers import (
    AttributeParseWorker,
    AttributeTableWorker,
)
from Addons.Czech_journals.widgets.corpus_attribute_extractor.ui_builder import build_attribute_extractor_ui


class OWCorpusAttributeExtractor(CzechJournalsWidgetBase):
    name = "Corpus Attribute Extractor"
    help = "widgets/corpus_attribute_extractor"
    description = "Universal attribute extractor, unroller, and grouper for corpus metadata, NER, and Topics."
    icon = "icons/corpus_attribute_extractor.svg"
    priority = 42
    category = "Czech Journals"

    want_main_area = False

    class Inputs:
        corpus = Input("Corpus", Corpus)

    class Outputs:
        table = Output("Data", Table, default=True)

    class Warning(CzechJournalsWidgetBase.Warning):
        no_ner = Msg("Corpus lacks NER annotations. Add an NER Labeler widget before this step.")
        no_topics = Msg("Corpus lacks TOPICS annotations. Add a Topic Map Labeler widget before this step.")

    class Error(CzechJournalsWidgetBase.Error):
        processing_error = Msg("Attribute extraction failed: {}")

    corpus_requirements = {}

    granularity_mode = Setting(0, schema_only=True)
    selected_targets = Setting([], schema_only=True)
    index_key = Setting("Auto / URL", schema_only=True)
    selected_columns = Setting([], schema_only=True)
    search_query = Setting("", schema_only=True)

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

        build_attribute_extractor_ui(self)

    def sizeHint(self):
        return QSize(1140, 680)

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
        self.target_list_widget.setUpdatesEnabled(False)
        self.target_list_widget.blockSignals(True)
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
            self.target_list_widget.blockSignals(False)
            self.target_list_widget.setUpdatesEnabled(True)
            self._syncing_targets = False

    def _on_target_item_clicked(self, item):
        code = item.data(Qt.UserRole)
        w = self.target_list_widget.itemWidget(item)
        if w and hasattr(w, "chk"):
            new_checked = not w.chk.isChecked()
            w.chk.setChecked(new_checked)
            self._on_target_checkbox_toggled(code, new_checked)

    def _set_apply_pending(self):
        self.set_action_pending(self.apply_btn, "Extract Attributes", font_size=12)

    def _set_applied(self):
        self.set_action_applied(self.apply_btn, "Applied", font_size=12)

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
            self.index_key,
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
        self.col_list_widget.setUpdatesEnabled(False)
        self.col_list_widget.blockSignals(True)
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
            self.col_list_widget.blockSignals(False)
            self.col_list_widget.setUpdatesEnabled(True)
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
        self.Error.processing_error.clear()
        self.Error.worker_failed.clear()

        if not self.validate_corpus():
            self._parsed_data = None
            self._render_target_list()
            self._update_index_key_combo()
            self._update_column_list(reset_to_default=True)
            self.preview_model.set_table(None)
            return

        self._parse_worker = AttributeParseWorker(self.corpus)
        self._parse_worker.finished.connect(self._on_parse_finished)
        self._parse_worker.error.connect(self._on_worker_error)
        self._parse_worker.start()

    def _on_worker_error(self, err_msg):
        self.preview_model.set_table(None)
        self._clear_outputs()
        self._set_applied()
        self.Error.worker_failed(f"Attribute extraction failed: {err_msg}")

    def _on_parse_finished(self, parsed_data):
        self._parsed_data = parsed_data
        avail = [t[0] for t in self._get_available_targets()]
        valid_selected = [t for t in self.selected_targets if t in avail]
        if not valid_selected:
            self.selected_targets = list(avail)
        else:
            self.selected_targets = valid_selected

        target_req_map = {
            "NER": "ner",
            "TOPICS": "topics",
            "SENTIMENT": "sentiment",
        }
        scoped_reqs = {
            target_req_map[t]: "recommended"
            for t in self.selected_targets
            if t in target_req_map
        }
        if scoped_reqs:
            self.validate_corpus(requirements=scoped_reqs, clear_on_error=False)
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
            self.selected_columns,
        )
        self._table_worker.finished.connect(self._on_table_finished)
        self._table_worker.error.connect(self._on_worker_error)
        self._table_worker.start()

    def _on_table_finished(self, filtered_table):
        self.Outputs.table.send(filtered_table)
        self.preview_model.set_table(filtered_table)
        self._set_applied()


if __name__ == "__main__":
    from AnyQt.QtWidgets import QApplication
    app = QApplication([])
    w = OWCorpusAttributeExtractor()
    w.show()
    app.exec()
