from AnyQt.QtCore import Qt
from AnyQt.QtWidgets import QWidget, QHBoxLayout, QVBoxLayout, QMessageBox
from Orange.widgets import settings
from Orange.widgets.widget import OWWidget, Input, Output, Msg
from Orange.data import Table

from Addons.Czech_journals.utils.signals import Corpus

from Addons.Czech_journals.widgets.core_ui import CzechJournalsWidgetBase
from Addons.Czech_journals.widgets.ner_cleaner.mapping_editor import MappingEditorWidget
from Addons.Czech_journals.widgets.ner_cleaner.data_processor import apply_cleaning_rules
from Addons.Czech_journals.widgets.ner_cleaner.suggester import EntitySuggester
from Addons.Czech_journals.utils import database
from Addons.Czech_journals.widgets.common.ner_selector import (
    NERSelectorWidget,
    extract_corpus_entities
)
from Addons.Czech_journals.widgets.ner_cleaner.workers import (
    NERCleanExtractWorker,
    NERCleanApplyWorker
)

class OWCzechNERCleaner(CzechJournalsWidgetBase):
    name = "NER Cleaner"
    help = "widgets/ner_cleaner"
    description = "Manually group and merge entity variations and save rules."
    icon = "icons/ner_cleaner.svg"
    priority = 44
    category = "Czech Journals"

    want_main_area = False
    resizing_enabled = True

    class Warning(CzechJournalsWidgetBase.Warning):
        no_ner = Msg("Input lacks NER metadata. Add an NER Labeler widget before this step.")
        pruned_entities = Msg("{}")

    class Error(CzechJournalsWidgetBase.Error):
        processing_error = Msg("NER cleaning failed: {}")

    corpus_requirements = {"ner": "required"}

    mapping_rules = settings.Setting({}, schema_only=True)
    active_type_filters = settings.Setting(["PER", "ORG", "LOC", "MISC"], schema_only=True)
    min_freq = settings.Setting(2, schema_only=True)
    display_limit = settings.Setting(500, schema_only=True)
    auto_rules_enabled = settings.Setting(False, schema_only=True)
    auto_rules_scope = settings.Setting(100, schema_only=True)
    auto_rules_existing = settings.Setting("merge", schema_only=True)
    auto_rules_cats = settings.Setting(["PER", "ORG", "LOC", "MISC"], schema_only=True)
    auto_rules_thresh = settings.Setting(0.45, schema_only=True)

    class Inputs:
        data = Input("Corpus", Corpus)

    class Outputs:
        corpus = Output("Corpus", Corpus, default=True)
        mapping = Output("Mapping", Table)

    def __init__(self):
        super().__init__()
        self.corpus = None
        self.extracted_entities = []
        self._extract_worker = None
        self._apply_worker = None

        if not self.mapping_rules:
            self.mapping_rules = {}

        self._migrate_rules()

        self.resize(1280, 860)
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
        self._restore_auto_rules_settings()
        self.mapping_editor.rules_changed.connect(self._on_rules_changed)
        self.mapping_editor.apply_requested.connect(self.apply_rules)
        self.mapping_editor.batch_auto_finished.connect(self._on_batch_auto_finished)
        self._apply_after_batch = False
        self.sidebar_layout.addWidget(self.mapping_editor.btn_apply)
        self.main_h_layout.addWidget(self.mapping_editor, 1)

        self.ner_selector.set_excluded_lookup(self.mapping_editor.get_assigned_lookup())

    def _restore_auto_rules_settings(self):
        ed = self.mapping_editor
        ed.chk_auto_on_input.setChecked(bool(self.auto_rules_enabled))
        ed.spin_thresh.setValue(float(self.auto_rules_thresh))
        idx_scope = ed.combo_auto_scope.findData(int(self.auto_rules_scope))
        if idx_scope >= 0:
            ed.combo_auto_scope.setCurrentIndex(idx_scope)
        idx_ex = ed.combo_auto_existing.findData(self.auto_rules_existing)
        if idx_ex >= 0:
            ed.combo_auto_existing.setCurrentIndex(idx_ex)
        cats_set = set(self.auto_rules_cats or ["PER", "ORG", "LOC", "MISC"])
        for cat, chk in ed.auto_cat_checks.items():
            chk.setChecked(cat in cats_set)
            chk.toggled.connect(self._sync_auto_rules_settings)
        ed.chk_auto_on_input.toggled.connect(self._sync_auto_rules_settings)
        ed.spin_thresh.valueChanged.connect(self._sync_auto_rules_settings)
        ed.combo_auto_scope.currentIndexChanged.connect(self._sync_auto_rules_settings)
        ed.combo_auto_existing.currentIndexChanged.connect(self._sync_auto_rules_settings)

    def _sync_auto_rules_settings(self, *_args):
        ed = self.mapping_editor
        self.auto_rules_enabled = bool(ed.chk_auto_on_input.isChecked())
        self.auto_rules_thresh = float(ed.spin_thresh.value())
        self.auto_rules_scope = int(ed.combo_auto_scope.currentData() or 0)
        self.auto_rules_existing = ed.combo_auto_existing.currentData() or "merge"
        self.auto_rules_cats = [c for c, chk in ed.auto_cat_checks.items() if chk.isChecked()]

    def _on_batch_auto_finished(self):
        if self._apply_after_batch:
            self._apply_after_batch = False
            self.apply_rules()

    def _migrate_rules(self):
        if not isinstance(self.mapping_rules, dict):
            self.mapping_rules = {}
            return
        migrated = {}
        changed = False
        for m, val in self.mapping_rules.items():
            if isinstance(val, list):
                migrated[m] = {
                    "variants": list(val),
                    "ignore": False,
                    "override": "Original",
                    "auto_run": False,
                }
                changed = True
            elif isinstance(val, dict):
                entry = dict(val)
                if "auto_run" not in entry:
                    entry["auto_run"] = False
                    changed = True
                migrated[m] = entry
            else:
                changed = True
        if changed:
            self.mapping_rules = migrated
            from Addons.Czech_journals.utils import funcs
            funcs.mark_workflow_unsaved(self)

    def _on_min_freq_changed(self, val):
        self.min_freq = val
        self.mapping_editor.set_apply_pending()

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
        self.mapping_editor.set_apply_pending()

    def _stop_workers(self):
        if hasattr(self, "mapping_editor"):
            self.mapping_editor.stop_workers()
        had_worker = bool(self._extract_worker or self._apply_worker)
        if self._extract_worker and self._extract_worker.isRunning():
            self._extract_worker.stop()
            if not self._extract_worker.wait(500):
                self._extract_worker.terminate()
                self._extract_worker.wait()
        self._extract_worker = None
        if self._apply_worker and self._apply_worker.isRunning():
            self._apply_worker.stop()
            if not self._apply_worker.wait(500):
                self._apply_worker.terminate()
                self._apply_worker.wait()
        self._apply_worker = None
        if had_worker and not getattr(self, "_is_deleted", False):
            self.progressBarFinished()

    @Inputs.data
    def set_data(self, data):
        self._stop_workers()
        self.corpus = data
        self.extracted_entities = []
        self.Warning.no_ner.clear()
        self.Error.processing_error.clear()
        self.Error.worker_failed.clear()

        if not self.validate_corpus():
            self.ner_selector.set_entities([])
            if hasattr(self, "mapping_editor"):
                self.mapping_editor.set_suggester(None)
            return

        self.progressBarInit()
        self.progressBarSet(5)
        self._extract_worker = NERCleanExtractWorker(self.corpus)
        self._extract_worker.finished.connect(self._on_extract_finished)
        self._extract_worker.error.connect(self._on_worker_error)
        self._extract_worker.start()

    def _on_worker_error(self, err_msg):
        self.progressBarFinished()
        self._clear_outputs()
        if hasattr(self, "mapping_editor"):
            self.mapping_editor.set_applied()
        self.Error.worker_failed(f"NER cleaning failed: {err_msg}")

    def _on_extract_finished(self, res):
        entities_list, _, _, has_ner = res
        self.extracted_entities = entities_list
        if not has_ner or not entities_list:
            self.progressBarFinished()
            self.Error.missing_upstream("Corpus has NER metadata, but no valid entities were extracted.")
            self.ner_selector.set_entities([])
            self._clear_outputs()
            return
        self.progressBarSet(15)
        self.suggester = EntitySuggester(self.extracted_entities)
        self.mapping_editor.set_suggester(self.suggester)
        self.ner_selector.set_excluded_lookup(self.mapping_editor.get_assigned_lookup(), rebuild=False)
        self.ner_selector.set_entities(self.extracted_entities)
        self.Outputs.mapping.send(None)
        if self.auto_rules_enabled:
            self._apply_after_batch = True
            self.mapping_editor.run_batch_auto_rules()
        elif self.mapping_rules:
            self.apply_rules()
        else:
            self.progressBarFinished()
            self.Outputs.corpus.send(self.corpus)
            self.mapping_editor.set_applied()

    def apply_rules(self):
        if not self.corpus:
            return

        try:
            database.save_ner_cleaner_rules(self.mapping_rules, replace=True)
        except Exception as exc:
            self.Warning.pruned_entities(f"Failed to save NER cleaner rules to database: {exc}")

        if self._apply_worker and self._apply_worker.isRunning():
            self.stop_worker("_apply_worker")

        import copy
        self.mapping_editor._apply_state = None
        self.mapping_editor.btn_apply.setEnabled(False)
        self.mapping_editor.btn_apply.setText("Applying...")
        self.progressBarInit()
        self._apply_worker = NERCleanApplyWorker(
            self.corpus,
            copy.deepcopy(self.mapping_rules),
            copy.deepcopy(self.extracted_entities),
            self.min_freq
        )
        self._apply_worker.progress.connect(self._on_apply_progress)
        self._apply_worker.finished.connect(self._on_apply_finished)
        self._apply_worker.error.connect(self._on_worker_error)
        self._apply_worker.start()

    def _on_apply_progress(self, value):
        pct = 75.0 + (float(value) * 0.25) if getattr(self, "_apply_after_batch", False) else float(value)
        self.progressBarSet(pct)

    def progressBarSet(self, value, *args, **kwargs):
        if getattr(self, "processingState", 0) == 1:
            super().progressBarSet(value, *args, **kwargs)

    def _on_apply_finished(self, res):
        if self._apply_worker:
            try:
                self._apply_worker.progress.disconnect(self._on_apply_progress)
            except Exception:
                pass
        self._apply_after_batch = False
        new_corpus, map_table = res
        self.progressBarFinished()
        self.Outputs.corpus.send(new_corpus)
        self.Outputs.mapping.send(map_table)
        self.mapping_editor.set_applied()

if __name__ == "__main__":
    from AnyQt.QtWidgets import QApplication
    import sys
    app = QApplication(sys.argv)
    w = OWCzechNERCleaner()
    w.show()
    sys.exit(app.exec())
