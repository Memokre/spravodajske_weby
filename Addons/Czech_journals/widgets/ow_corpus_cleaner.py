import re
import sys
import json
import numpy as np
from AnyQt.QtCore import pyqtSignal, QThread, Qt
from AnyQt.QtWidgets import QMessageBox, QGroupBox, QVBoxLayout, QHBoxLayout, QLabel

from Orange.widgets import gui
from Orange.widgets.widget import Input, Output, OWWidget, Msg
from Orange.widgets.settings import Setting

from Addons.Czech_journals.widgets.core_ui import CzechJournalsBaseWidget
from Addons.Czech_journals.utils import funcs
from Addons.Czech_journals.utils.funcs import mark_workflow_unsaved

from Orange.data import Table
from Addons.Czech_journals.utils.signals import Corpus

from Addons.Czech_journals.widgets.corpus_cleaner.cleaner_worker import CleanerWorker, PosTagDiscoveryWorker
from Addons.Czech_journals.widgets.corpus_cleaner.pos_dropdown import PosTagDropdown
from Addons.Czech_journals.widgets.common.style import P

class OWCorpusCleaner(CzechJournalsBaseWidget):
    name = "Corpus Cleaner"
    help = "widgets/corpus_cleaner"
    description = "A visual interface for cleaning text, applying POS filters, and lemmatization."
    icon = "icons/corpus_cleaner.svg"
    priority = 40
    category = "Czech Journals"
    
    want_main_area = False
    width = 750 
    height = 400

    
    selected_pos_tags = Setting(["NOUN", "VERB", "ADJ", "PROPN"], schema_only=True)
    available_pos_tags = Setting(["NOUN", "VERB", "ADJ", "ADV", "PROPN"], schema_only=True)
    apply_bigrams = Setting(False, schema_only=True)
    
    use_min_len = Setting(True, schema_only=True)
    min_len = Setting(3, schema_only=True) 
    use_max_len = Setting(False, schema_only=True)
    max_len = Setting(20, schema_only=True)

    keep_original_text = Setting(True, schema_only=True)
    keep_tagged_content = Setting(False, schema_only=True)

    class Inputs:
        data = Input("Corpus", Corpus)

    class Outputs:
        corpus = Output("Corpus", Corpus, default=True)

    class Warning(CzechJournalsBaseWidget.Warning):
        no_lemmas = Msg("Input Corpus lacks POS tags ('tagged_content'). Please connect a Lemmatizer with POS TAGGING enabled before cleaning.")

    corpus_requirements = {"lemmas": "required", "text_state": "tagged"}

    def __init__(self):
        super().__init__()
        self.corpus = None
        self.worker = None

        box_text = gui.widgetBox(self.controls_panel, "Word Length")
        gui.checkBox(box_text, self, "use_min_len", "Min Word Length", callback=self.on_settings_changed)
        gui.spin(box_text, self, "min_len", 1, 20, callback=self.on_settings_changed)
        gui.checkBox(box_text, self, "use_max_len", "Max Word Length", callback=self.on_settings_changed)
        gui.spin(box_text, self, "max_len", 1, 100, callback=self.on_settings_changed)

        box_filter = gui.widgetBox(self.controls_panel, "Filter Words (POS)")
        gui.checkBox(box_filter, self, "apply_bigrams", "Apply Known Bigrams", callback=self.on_settings_changed)

        lbl_pos = QLabel("Allowed POS Tags:")
        lbl_pos.setStyleSheet(f"font-size: 11px; color: {P.SLATE_500}; font-weight: bold; margin-top: 6px;")
        box_filter.layout().addWidget(lbl_pos)

        self.dropdown_pos = PosTagDropdown(
            self.available_pos_tags,
            self.selected_pos_tags,
            self
        )
        self.dropdown_pos.selectionChanged.connect(self._on_pos_selection_changed)
        box_filter.layout().addWidget(self.dropdown_pos)

        box_retention = gui.widgetBox(self.controls_panel, "Corpus Retention")
        gui.checkBox(box_retention, self, "keep_original_text", "Keep Original Body", callback=self.on_settings_changed)
        gui.checkBox(box_retention, self, "keep_tagged_content", "Keep Tagged Content", callback=self.on_settings_changed)

        self.controls_layout.addSpacing(20)
        self.controls_layout.addStretch()
        self.apply_btn = self.build_action_button("APPLY FILTER")
        self.apply_btn.setEnabled(False)
        self.apply_btn.clicked.connect(self.commit)
        self.controls_layout.addWidget(self.apply_btn)

        self.pos_worker = None
        self.log_activity("Cleaner initialized.")

    def _stop_workers(self):
        if self.pos_worker and self.pos_worker.isRunning():
            self.pos_worker.stop()
            if not self.pos_worker.wait(500):
                self.pos_worker.terminate()
                self.pos_worker.wait()
            self.pos_worker = None
        if self.worker and self.worker.isRunning():
            self.worker.stop()
            if not self.worker.wait(500):
                self.worker.terminate()
                self.worker.wait()
            self.worker = None

    def _on_pos_selection_changed(self, active_list):
        self.selected_pos_tags = list(active_list)
        mark_workflow_unsaved(self)
        self.on_settings_changed()

    @Inputs.data
    def set_data(self, data):
        self._stop_workers()
        self.corpus = data
        self.Warning.no_lemmas.clear()
        self.Error.processing_error.clear()
        self.Error.worker_failed.clear()
        if not self.validate_corpus():
            self.apply_btn.setEnabled(False)
            return

        self.log_activity(f"Received {len(self.corpus)} articles.")
        self.pos_worker = PosTagDiscoveryWorker(self.corpus)
        self.pos_worker.finished.connect(self._on_pos_tags_discovered)
        self.pos_worker.error.connect(self._on_pos_tags_error)
        self.pos_worker.start()

    def _on_pos_tags_discovered(self, tags):
        if tags:
            self.Warning.no_lemmas.clear()
            self.Error.missing_upstream.clear()
            self.available_pos_tags = tags
            self.dropdown_pos.set_available_tags(tags)
            self.selected_pos_tags = list(self.dropdown_pos.selected)
            self.log_activity(f"Loaded {len(tags)} POS tags from corpus: {', '.join(tags)}")
            self.commit()
        else:
            self.Error.missing_upstream("Corpus has tagged_content, but no valid POS tags were found. Re-run Lemmatizer with POS TAGGING enabled.")
            self.log_activity("[C-07] No POS tags detected in corpus. Add Lemmatizer with POS TAGGING enabled before cleaning.")
            self._clear_outputs()
            self.apply_btn.setEnabled(False)

    def _on_pos_tags_error(self, message):
        self.log_activity(f"[C-15] POS tag discovery error: {message}")
        self._clear_outputs()
        self.apply_btn.setEnabled(False)
        self.Error.worker_failed(f"POS tag discovery failed: {message}")

    def on_settings_changed(self):
        if not self.corpus:
            return
            
        current_settings = self.get_current_settings()
        if not hasattr(self, '_last_applied_settings') or self._last_applied_settings != current_settings:
            self.apply_btn.setEnabled(True)
            self.apply_btn.setText("APPLY FILTER")
        else:
            self.apply_btn.setEnabled(False)
            self.apply_btn.setText("APPLY FILTER")

    def get_current_settings(self):
        return {
            "use_min_len": self.use_min_len,
            "min_len": self.min_len,
            "use_max_len": self.use_max_len,
            "max_len": self.max_len,
            "apply_bigrams": self.apply_bigrams,
            "selected_pos": sorted(list(self.selected_pos_tags)),
            "keep_original_text": self.keep_original_text,
            "keep_tagged_content": self.keep_tagged_content,
        }

    def commit(self):
        if not self.validate_corpus():
            return

        self._last_applied_settings = self.get_current_settings()
        self.apply_btn.setEnabled(False)
        self.apply_btn.setText("APPLY FILTER")

        if self.worker and self.worker.isRunning():
            self.worker.stop()
            if not self.worker.wait(500):
                self.worker.terminate()
                self.worker.wait()
            self.worker = None

        settings = {
            "selected_pos": list(self.selected_pos_tags),
            "available_pos": list(self.available_pos_tags),
            "apply_bigrams": self.apply_bigrams,
            "use_min_len": self.use_min_len,
            "min_len": self.min_len,
            "use_max_len": self.use_max_len,
            "max_len": self.max_len,
            "keep_original_text": self.keep_original_text,
            "keep_tagged_content": self.keep_tagged_content,
        }

        self.progressBarInit() 
        self.worker = CleanerWorker(self.corpus, settings, self.log_activity)
        self.worker.progress.connect(self.progressBarSet)
        self.worker.finished.connect(self.on_cleaning_finished)
        self.worker.error.connect(self.on_cleaning_error)
        self.worker.start()

    def on_cleaning_finished(self, cleaned_corpus):
        self.Error.processing_error.clear()
        self.Error.worker_failed.clear()
        self.progressBarFinished()
        if cleaned_corpus is not None and len(cleaned_corpus) > 0:
            from Addons.Czech_journals.utils.corpus_checks import corpus_capabilities
            cleaned_cap = corpus_capabilities(cleaned_corpus).get("features", {}).get("cleaned")
            if cleaned_cap is not None and cleaned_cap.sample_size > 0 and cleaned_cap.non_empty_count == 0:
                self.Warning.missing_upstream("Cleaning produced empty 'filtered_content' for all sampled articles; loosen POS or length filters.")
            elif cleaned_cap is not None and cleaned_cap.sample_size > 0 and cleaned_cap.non_empty_count < cleaned_cap.sample_size:
                empty_n = cleaned_cap.sample_size - cleaned_cap.non_empty_count
                self.Warning.missing_upstream(f"{empty_n} of {cleaned_cap.sample_size} sampled articles have empty 'filtered_content' after cleaning.")
        self.Outputs.corpus.send(cleaned_corpus)

    def on_cleaning_error(self, message):
        self.progressBarFinished()
        self.log_activity(f"[C-15] ERROR: {message}")
        self._clear_outputs()
        self.Error.worker_failed(f"Corpus cleaning failed: {message}")
