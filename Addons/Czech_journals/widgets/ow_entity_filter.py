from AnyQt.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                             QPushButton, QCheckBox, QFrame)
from Orange.widgets.widget import OWWidget, Input, Output, Msg
from Orange.widgets.settings import Setting

import numpy as np
from Orange.data import Table, Domain, ContinuousVariable, StringVariable

from Addons.Czech_journals.utils.signals import Corpus, to_corpus_and_table

from Addons.Czech_journals.widgets.entity_filter.selected_panel import SelectedEntitiesPanel
from Addons.Czech_journals.widgets.common.ner_selector import (
    NERSelectorWidget,
    extract_corpus_entities,
    filter_corpus_by_entities
)
from Addons.Czech_journals.widgets.entity_filter.workers import (
    EntityExtractWorker,
    EntityFilterWorker
)

def build_selected_entities_table(selected_names, entity_type_map, entities_data):
    if not selected_names:
        return None
    freq_lookup = {e["name"]: e.get("freq", 0) for e in entities_data}
    var_entity = StringVariable("Entity")
    var_type = StringVariable("Type")
    var_freq = ContinuousVariable("Frequency")
    domain = Domain([var_freq], metas=[var_entity, var_type])
    n = len(selected_names)
    x_data = np.zeros((n, 1), dtype=np.float64)
    metas = np.empty((n, 2), dtype=object)
    for i, name in enumerate(selected_names):
        x_data[i, 0] = freq_lookup.get(name, 0)
        metas[i, 0] = str(name)
        metas[i, 1] = str(entity_type_map.get(name, "MISC"))
    return Table.from_numpy(domain, x_data, metas=metas)

class OWEntityFilter(OWWidget):
    name = "Entity Filter"
    help = "widgets/entity_filter"
    description = "Filter corpus dynamically by discovered Named Entities (PER, ORG, LOC, MISC)."
    icon = "icons/entity_filter.svg"
    priority = 64
    category = "Czech Journals"

    class Inputs:
        corpus = Input("Corpus", Corpus)

    class Outputs:
        matching_corpus = Output("Matches Filter (Corpus)", Corpus, default=True)
        matching_table = Output("Matches Filter (Table)", Table)
        selected_rules = Output("Selected Rules (Table)", Table)
        opposite_corpus = Output("Opposite Filter (Corpus)", Corpus)
        opposite_table = Output("Opposite Filter (Table)", Table)

    class Warning(OWWidget.Warning):
        no_ner = Msg("Input lacks NER metadata ('NER_PER', 'NER_ORG', etc.). Add an NER Labeler widget before this step.")

    class Error(OWWidget.Error):
        processing_error = Msg("Entity filtering failed: {}")

    want_main_area = False
    resizing_enabled = True

    active_type_filters = Setting(["PER", "ORG", "LOC", "MISC"], schema_only=True)
    min_freq_threshold = Setting(1, schema_only=True)
    selected_entity_names = Setting([], schema_only=True)
    entity_memory = Setting([], schema_only=True)
    filter_entity_lists = Setting(False, schema_only=True)

    def __init__(self):
        super().__init__()
        self.corpus = None
        self.entities_data = []
        self.article_entity_sets = []
        self._entity_type_map = {}
        self._extract_worker = None
        self._filter_worker = None

        self.resize(820, 580)
        self.controlArea.layout().setContentsMargins(6, 6, 6, 6)

        outer = QHBoxLayout()
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(8)
        self.controlArea.layout().addLayout(outer)

        left_frame = QFrame()
        left_frame.setFrameShape(QFrame.StyledPanel)
        left_frame.setStyleSheet("QFrame { border: 1px solid #e2e8f0; border-radius: 6px; background: white; }")
        left_layout = QVBoxLayout(left_frame)
        left_layout.setContentsMargins(6, 6, 6, 6)
        left_layout.setSpacing(4)

        header_lbl = QLabel("Named Entities (NER)")
        header_lbl.setStyleSheet("font-weight: bold; font-size: 12px; color: #1e293b; border: none;")
        left_layout.addWidget(header_lbl)

        self.ner_selector = NERSelectorWidget(
            mode="multi_checkbox",
            default_min_freq=self.min_freq_threshold,
            parent=self
        )
        self.ner_selector.set_active_types(self.active_type_filters)
        self.ner_selector.selection_changed.connect(self._on_selector_selection_changed)
        self.ner_selector.type_filters_changed.connect(self._on_type_filters_changed)
        left_layout.addWidget(self.ner_selector, 1)

        filter_mode_row = QHBoxLayout()
        self.cb_filter_entity_lists = QCheckBox("Also filter entity lists (cleanup unselected)")
        self.cb_filter_entity_lists.setChecked(self.filter_entity_lists)
        self.cb_filter_entity_lists.setStyleSheet("font-size: 10px; color: #475569;")
        self.cb_filter_entity_lists.setToolTip("When checked, unselected entities are removed from metadata columns and JSON in matching articles.")
        self.cb_filter_entity_lists.toggled.connect(self._on_filter_entity_lists_toggled)
        filter_mode_row.addWidget(self.cb_filter_entity_lists, 1)
        left_layout.addLayout(filter_mode_row)

        self.btn_apply = QPushButton("Apply Filter")
        self.btn_apply.clicked.connect(self._do_commit)
        left_layout.addWidget(self.btn_apply)

        self._set_applied()

        outer.addWidget(left_frame, 3)

        self.selected_panel = SelectedEntitiesPanel(self)
        self.selected_panel.entity_removed.connect(self._remove_from_selected)
        self.selected_panel.cleared.connect(self._deselect_all)
        self.selected_panel.update_selected(self.selected_entity_names, self._entity_type_map)
        outer.addWidget(self.selected_panel, 2)

    def _set_apply_pending(self):
        self.btn_apply.setEnabled(True)
        self.btn_apply.setText("APPLY FILTER")
        self.btn_apply.setStyleSheet("""
            QPushButton {
                background-color: #ea580c;
                color: white;
                font-weight: bold;
                font-size: 11px;
                padding: 6px 14px;
                border-radius: 4px;
                border: none;
            }
            QPushButton:hover {
                background-color: #c2410c;
            }
        """)

    def _set_applied(self):
        self.btn_apply.setEnabled(False)
        self.btn_apply.setText("Applied")
        self.btn_apply.setStyleSheet("""
            QPushButton {
                background-color: #e2e8f0;
                color: #94a3b8;
                font-weight: bold;
                font-size: 11px;
                padding: 6px 14px;
                border-radius: 4px;
                border: 1px solid #cbd5e1;
            }
        """)

    def _on_selector_selection_changed(self, names):
        self.selected_entity_names = names
        self._sync_entity_memory()
        self.selected_panel.update_selected(self.selected_entity_names, self._entity_type_map)
        self._set_apply_pending()

    def _on_type_filters_changed(self, types):
        self.active_type_filters = types

    def _on_filter_entity_lists_toggled(self, checked):
        self.filter_entity_lists = checked
        self._set_apply_pending()

    def _stop_workers(self):
        if self._extract_worker and self._extract_worker.isRunning():
            self._extract_worker.stop()
            if not self._extract_worker.wait(500):
                self._extract_worker.terminate()
                self._extract_worker.wait()
            self._extract_worker = None
        if self._filter_worker and self._filter_worker.isRunning():
            self._filter_worker.stop()
            if not self._filter_worker.wait(500):
                self._filter_worker.terminate()
                self._filter_worker.wait()
            self._filter_worker = None

    @Inputs.corpus
    def set_corpus(self, corpus):
        self._stop_workers()
        self.corpus = corpus
        self.Warning.no_ner.clear()

        if not self.corpus or len(self.corpus) == 0:
            self.entities_data = []
            self.article_entity_sets = []
            self._entity_type_map = {}
            self.selected_entity_names = []
            self.ner_selector.set_entities([])
            self.selected_panel.update_selected([], {})
            self._clear_outputs()
            return

        self._extract_worker = EntityExtractWorker(self.corpus)
        self._extract_worker.finished.connect(self._on_extract_finished)
        self._extract_worker.start()

    def _on_extract_finished(self, res):
        entities_list, article_entity_sets, entity_type_map, has_ner = res
        if not has_ner:
            self.Warning.no_ner()
            self.entities_data = []
            self.article_entity_sets = []
            self._entity_type_map = {}
            self._clear_outputs()
            return

        self.entities_data = entities_list
        self.article_entity_sets = article_entity_sets
        self._entity_type_map = entity_type_map

        current_names = {e["name"] for e in self.entities_data}
        self.selected_entity_names = [n for n in self.entity_memory if n in current_names]

        self.ner_selector.set_entities(self.entities_data)
        self.ner_selector.set_selected_names(self.selected_entity_names)
        self.selected_panel.update_selected(self.selected_entity_names, self._entity_type_map)
        if self.selected_entity_names:
            self._do_commit()
        else:
            out_corpus, out_table = to_corpus_and_table(self.corpus)
            self.Outputs.matching_corpus.send(out_corpus)
            self.Outputs.matching_table.send(out_table)
            self.Outputs.opposite_corpus.send(None)
            self.Outputs.opposite_table.send(None)
            self.Outputs.selected_rules.send(None)
            self._set_applied()

    def _sync_entity_memory(self):
        mem_set = set(self.entity_memory)
        sel_set = set(self.selected_entity_names)
        mem_set.update(sel_set)
        mem_set -= ({e["name"] for e in self.entities_data} - sel_set)
        self.entity_memory = list(mem_set)

    def _remove_from_selected(self, name):
        self.selected_entity_names = [n for n in self.selected_entity_names if n != name]
        self._sync_entity_memory()
        self.ner_selector.set_selected_names(self.selected_entity_names)
        self.selected_panel.update_selected(self.selected_entity_names, self._entity_type_map)
        self._set_apply_pending()

    def _deselect_all(self):
        self.selected_entity_names = []
        mem_set = set(self.entity_memory)
        mem_set -= {e["name"] for e in self.entities_data}
        self.entity_memory = list(mem_set)
        self.ner_selector.deselect_all()
        self.selected_panel.update_selected([], self._entity_type_map)
        self._set_apply_pending()

    def _clear_outputs(self):
        self.Outputs.matching_corpus.send(None)
        self.Outputs.matching_table.send(None)
        self.Outputs.opposite_corpus.send(None)
        self.Outputs.opposite_table.send(None)
        self.Outputs.selected_rules.send(None)

    def _do_commit(self):
        if not self.corpus or len(self.corpus) == 0 or not self.article_entity_sets:
            self._clear_outputs()
            return

        if self._filter_worker and self._filter_worker.isRunning():
            self._filter_worker.stop()
            if not self._filter_worker.wait(300):
                self._filter_worker.terminate()
                self._filter_worker.wait()
            self._filter_worker = None

        self.btn_apply.setEnabled(False)
        self.btn_apply.setText("Applying...")
        self.Error.processing_error.clear()
        self._filter_worker = EntityFilterWorker(
            self.corpus,
            self.article_entity_sets,
            self.selected_entity_names,
            filter_entity_lists=self.filter_entity_lists
        )
        self._filter_worker.finished.connect(self._on_filter_finished)
        self._filter_worker.error.connect(self._on_worker_error)
        self._filter_worker.start()

    def _on_worker_error(self, err_msg):
        self._clear_outputs()
        self._set_applied()
        self.Error.processing_error(err_msg)

    def _on_filter_finished(self, res):
        matching_corpus, opposite_corpus = res
        rules_table = build_selected_entities_table(self.selected_entity_names, self._entity_type_map, self.entities_data)
        m_corpus, m_table = to_corpus_and_table(matching_corpus)
        o_corpus, o_table = to_corpus_and_table(opposite_corpus)
        self.Outputs.matching_corpus.send(m_corpus)
        self.Outputs.matching_table.send(m_table)
        self.Outputs.opposite_corpus.send(o_corpus)
        self.Outputs.opposite_table.send(o_table)
        self.Outputs.selected_rules.send(rules_table)
        self._set_applied()

    def onDeleteWidget(self):
        self._stop_workers()
        super().onDeleteWidget()

if __name__ == "__main__":
    from AnyQt.QtWidgets import QApplication
    import sys
    app = QApplication(sys.argv)
    w = OWEntityFilter()
    w.show()
    sys.exit(app.exec())
