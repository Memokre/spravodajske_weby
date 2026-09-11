from AnyQt.QtCore import Qt
from AnyQt.QtWidgets import QWidget, QHBoxLayout, QVBoxLayout, QMessageBox
from Orange.widgets import settings
from Orange.widgets.widget import OWWidget, Input, Output
from Orange.data import Table

try:
    from orangecontrib.text.corpus import Corpus
    TRY_CORPUS = True
except ImportError:
    TRY_CORPUS = False

from Addons.Czech_journals.widgets.ner_cleaner.mapping_editor import MappingEditorWidget
from Addons.Czech_journals.widgets.ner_cleaner.data_processor import apply_cleaning_rules
from Addons.Czech_journals.widgets.common.ner_selector import (
    NERSelectorWidget,
    extract_corpus_entities
)

class OWCzechNERCleaner(OWWidget):
    name = "NER Cleaner"
    help = "widgets/ner_cleaner"
    description = "Manually group and merge entity variations and save rules."
    icon = "icons/ner_cleaner.svg"
    priority = 44
    category = "Czech Journals"

    want_main_area = False
    resizing_enabled = True

    mapping_rules = settings.Setting({}, schema_only=True)
    active_type_filters = settings.Setting(["PER", "ORG", "LOC", "MISC"])
    min_freq = settings.Setting(2)
    display_limit = settings.Setting(500)
    auto_apply = settings.Setting(True)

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
        self.controlArea.layout().setContentsMargins(6, 6, 6, 6)

        self.main_h_layout = QHBoxLayout()
        self.controlArea.layout().addLayout(self.main_h_layout)

        self.sidebar = QWidget()
        self.sidebar_layout = QVBoxLayout()
        self.sidebar_layout.setContentsMargins(0, 0, 6, 0)
        self.sidebar.setLayout(self.sidebar_layout)
        self.sidebar.setMinimumWidth(260)
        self.sidebar.setMaximumWidth(340)

        self.ner_selector = NERSelectorWidget(
            mode="single_select",
            default_min_freq=self.min_freq,
            max_display_limit=self.display_limit,
            show_sort_combo=False,
            parent=self
        )
        self.ner_selector.set_active_types(self.active_type_filters)
        self.ner_selector.item_clicked.connect(self._on_ner_item_clicked)
        self.ner_selector.type_filters_changed.connect(self._on_type_filters_changed)
        if hasattr(self.ner_selector, "spin_freq"):
            self.ner_selector.spin_freq.valueChanged.connect(self._on_min_freq_changed)
        self.sidebar_layout.addWidget(self.ner_selector, 1)

        self.main_h_layout.addWidget(self.sidebar)

        self.mapping_editor = MappingEditorWidget(self)
        self.mapping_editor.set_mapping_rules(self.mapping_rules)
        self.mapping_editor.cb_auto.setChecked(self.auto_apply)
        self.mapping_editor.auto_apply_changed.connect(self._on_auto_apply_changed)
        self.mapping_editor.rules_changed.connect(self._on_rules_changed)
        self.mapping_editor.apply_requested.connect(self.apply_rules)
        self.mapping_editor.btn_add_main.clicked.connect(self._on_add_main_clicked)
        self.main_h_layout.addWidget(self.mapping_editor, 1)

        self.ner_selector.set_excluded_lookup(self.mapping_editor.get_assigned_lookup())

    def _migrate_rules(self):
        for m in list(self.mapping_rules.keys()):
            if isinstance(self.mapping_rules[m], list):
                self.mapping_rules[m] = {
                    "variants": self.mapping_rules[m],
                    "ignore": False,
                    "override": "Original"
                }

    def _on_auto_apply_changed(self, checked):
        self.auto_apply = checked
        if self.auto_apply and self.corpus is not None:
            self.apply_rules()

    def _on_min_freq_changed(self, val):
        self.min_freq = val
        if self.auto_apply and self.corpus is not None:
            self.apply_rules()

    def _on_type_filters_changed(self, types):
        self.active_type_filters = types

    def _on_ner_item_clicked(self, entity_dict):
        unique_id = entity_dict.get("unique_id", f"{entity_dict['name']} [{entity_dict['type']}]")
        self.mapping_editor.handle_entity_click(unique_id)

    def _on_add_main_clicked(self):
        selected = self.ner_selector.list_widget.selectedItems()
        if not selected:
            self.mapping_editor.main_list.clearSelection()
            return
        unique_id = selected[0].data(Qt.UserRole)
        self.mapping_editor.add_main_entity(unique_id)
        self.ner_selector.list_widget.clearSelection()

    def _on_rules_changed(self):
        self.mapping_rules = self.mapping_editor.get_mapping_rules()
        self.ner_selector.set_excluded_lookup(self.mapping_editor.get_assigned_lookup())
        if self.auto_apply and self.corpus is not None:
            self.apply_rules()
        else:
            self.mapping_editor.btn_apply.setEnabled(True)
            self.mapping_editor.btn_apply.setText("APPLY")

    @Inputs.data
    def set_data(self, data):
        self.corpus = data
        self.extracted_entities = []

        if self.corpus is not None:
            self.extracted_entities, _, _, _ = extract_corpus_entities(self.corpus)
            self.ner_selector.set_excluded_lookup(self.mapping_editor.get_assigned_lookup())
            self.ner_selector.set_entities(self.extracted_entities)
            if self.auto_apply:
                self.apply_rules()
            else:
                self.Outputs.corpus.send(self.corpus)
                self.Outputs.mapping.send(None)
                self.mapping_editor.btn_apply.setEnabled(True)
                self.mapping_editor.btn_apply.setText("APPLY")
        else:
            self.ner_selector.set_entities([])
            self.Outputs.corpus.send(None)
            self.Outputs.mapping.send(None)

    def apply_rules(self):
        if not self.corpus:
            return

        self.progressBarInit()
        new_corpus, map_table = apply_cleaning_rules(
            self.corpus,
            self.mapping_rules,
            self.extracted_entities,
            self.min_freq,
            self.progressBarSet
        )
        self.Outputs.corpus.send(new_corpus)
        self.Outputs.mapping.send(map_table)
        self.progressBarFinished()

        self.mapping_editor.btn_apply.setEnabled(False)
        self.mapping_editor.btn_apply.setText("Applied")

if __name__ == "__main__":
    from AnyQt.QtWidgets import QApplication
    import sys
    app = QApplication(sys.argv)
    w = OWCzechNERCleaner()
    w.show()
    sys.exit(app.exec())
