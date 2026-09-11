from AnyQt.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                             QPushButton, QCheckBox, QFrame)
from Orange.widgets.widget import OWWidget, Input, Output, Msg
from Orange.widgets.settings import Setting

try:
    from orangecontrib.text.corpus import Corpus
except ImportError:
    Corpus = None

from Addons.Czech_journals.widgets.entity_filter.selected_panel import SelectedEntitiesPanel
from Addons.Czech_journals.widgets.common.ner_selector import (
    NERSelectorWidget,
    extract_corpus_entities,
    filter_corpus_by_entities
)

class OWEntityFilter(OWWidget):
    name = "Entity Filter"
    help = "widgets/entity_filter"
    description = "Filter corpus dynamically by discovered Named Entities (PER, ORG, LOC, MISC)."
    icon = "icons/entity_filter.svg"
    priority = 64

    class Inputs:
        corpus = Input("Corpus", Corpus) if Corpus else None

    class Outputs:
        matching_corpus = Output("Matches Filter (Corpus)", Corpus) if Corpus else None
        opposite_corpus = Output("Opposite Filter (Corpus)", Corpus) if Corpus else None

    class Warning(OWWidget.Warning):
        no_ner = Msg("Input Corpus lacks NER metadata ('NER_PER', 'NER_ORG', etc.). Run NER Labeler first.")

    want_main_area = False
    resizing_enabled = True

    active_type_filters = Setting(["PER", "ORG", "LOC", "MISC"])
    min_freq_threshold = Setting(1)
    selected_entity_names = Setting([], schema_only=True)
    entity_memory = Setting([], schema_only=True)
    auto_apply = Setting(True)
    filter_entity_lists = Setting(False)

    def __init__(self):
        super().__init__()
        self.corpus = None
        self.entities_data = []
        self.article_entity_sets = []
        self._entity_type_map = {}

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

        auto_row = QHBoxLayout()
        self.cb_auto = QCheckBox("Apply Filter Automatically")
        self.cb_auto.setChecked(self.auto_apply)
        self.cb_auto.setStyleSheet("font-size: 10px; color: #475569;")
        self.cb_auto.toggled.connect(self._on_auto_apply_toggled)
        auto_row.addWidget(self.cb_auto, 1)

        self.btn_apply = QPushButton("Apply Filter")
        self.btn_apply.setStyleSheet("font-size: 10px; padding: 3px 10px; border: 1px solid #cbd5e1; border-radius: 4px; background: #f8fafc; color: #475569;")
        self.btn_apply.clicked.connect(self._do_commit)
        auto_row.addWidget(self.btn_apply)
        left_layout.addLayout(auto_row)

        outer.addWidget(left_frame, 3)

        self.selected_panel = SelectedEntitiesPanel(self)
        self.selected_panel.entity_removed.connect(self._remove_from_selected)
        self.selected_panel.cleared.connect(self._deselect_all)
        outer.addWidget(self.selected_panel, 2)

    def _on_selector_selection_changed(self, names):
        self.selected_entity_names = names
        self._sync_entity_memory()
        self.selected_panel.update_selected(self.selected_entity_names, self._entity_type_map)
        if self.auto_apply:
            self._do_commit()

    def _on_type_filters_changed(self, types):
        self.active_type_filters = types

    def _on_auto_apply_toggled(self, checked):
        self.auto_apply = checked

    def _on_filter_entity_lists_toggled(self, checked):
        self.filter_entity_lists = checked
        if self.auto_apply:
            self._do_commit()

    @Inputs.corpus
    def set_corpus(self, corpus):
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

        self._extract_entities()

        current_names = {e["name"] for e in self.entities_data}
        self.selected_entity_names = [n for n in self.entity_memory if n in current_names]

        self.ner_selector.set_entities(self.entities_data)
        self.ner_selector.set_selected_names(self.selected_entity_names)
        self.selected_panel.update_selected(self.selected_entity_names, self._entity_type_map)
        self._do_commit()

    def _extract_entities(self):
        entities_list, article_entity_sets, entity_type_map, has_ner = extract_corpus_entities(self.corpus)
        if not has_ner:
            self.Warning.no_ner()
            self.entities_data = []
            self.article_entity_sets = []
            self._entity_type_map = {}
            return

        self.entities_data = entities_list
        self.article_entity_sets = article_entity_sets
        self._entity_type_map = entity_type_map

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
        if self.auto_apply:
            self._do_commit()

    def _deselect_all(self):
        self.selected_entity_names = []
        mem_set = set(self.entity_memory)
        mem_set -= {e["name"] for e in self.entities_data}
        self.entity_memory = list(mem_set)
        self.ner_selector.deselect_all()
        self.selected_panel.update_selected([], self._entity_type_map)
        if self.auto_apply:
            self._do_commit()

    def _clear_outputs(self):
        if Corpus:
            self.Outputs.matching_corpus.send(None)
            self.Outputs.opposite_corpus.send(None)

    def _do_commit(self):
        if not self.corpus or len(self.corpus) == 0:
            self._clear_outputs()
            return

        matching_corpus, opposite_corpus = filter_corpus_by_entities(
            self.corpus,
            self.article_entity_sets,
            self.selected_entity_names,
            filter_entity_lists=self.filter_entity_lists
        )

        if Corpus:
            self.Outputs.matching_corpus.send(matching_corpus)
            self.Outputs.opposite_corpus.send(opposite_corpus)

if __name__ == "__main__":
    from AnyQt.QtWidgets import QApplication
    import sys
    app = QApplication(sys.argv)
    w = OWEntityFilter()
    w.show()
    sys.exit(app.exec())
