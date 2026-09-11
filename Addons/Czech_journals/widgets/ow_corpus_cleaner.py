import sys
import json
import numpy as np
from AnyQt.QtCore import pyqtSignal, QThread, Qt
from AnyQt.QtWidgets import QMessageBox, QGroupBox, QVBoxLayout, QHBoxLayout

from Orange.widgets import gui
from Orange.widgets.widget import Input, Output
from Orange.widgets.settings import Setting

from Addons.Czech_journals.widgets.core_ui import CzechJournalsBaseWidget
from Addons.Czech_journals.utils import funcs

TRY_CORPUS = False
try:
    from orangecontrib.text.corpus import Corpus
    from Orange.data import Table
    TRY_CORPUS = True
except ImportError:
    pass

from Addons.Czech_journals.widgets.corpus_cleaner.cleaner_worker import CleanerWorker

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

    
    keep_nouns = Setting(True)
    keep_verbs = Setting(True)
    keep_adj = Setting(True)
    keep_propn = Setting(True)
    keep_adv = Setting(False)
    keep_ner = Setting(True)
    apply_bigrams = Setting(False)
    
    use_min_len = Setting(True)
    min_len = Setting(3) 
    use_max_len = Setting(False)
    max_len = Setting(20)

    class Inputs:
        data = Input("Corpus", Corpus) if TRY_CORPUS else None

    class Outputs:
        corpus = Output("Corpus", Corpus) if TRY_CORPUS else None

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
        gui.checkBox(box_filter, self, "keep_nouns", "Nouns (NOUN)", callback=self.on_settings_changed)
        gui.checkBox(box_filter, self, "keep_verbs", "Verbs (VERB)", callback=self.on_settings_changed)
        gui.checkBox(box_filter, self, "keep_adj", "Adjectives (ADJ)", callback=self.on_settings_changed)
        gui.checkBox(box_filter, self, "keep_adv", "Adverbs (ADV)", callback=self.on_settings_changed)
        gui.checkBox(box_filter, self, "keep_propn", "Proper Nouns (PROPN)", callback=self.on_settings_changed)

        self.controls_layout.addSpacing(20)
        self.apply_btn = self.build_action_button("APPLY FILTER")
        self.apply_btn.setEnabled(False)
        self.apply_btn.clicked.connect(self.commit)
        self.controls_layout.addWidget(self.apply_btn)
        self.controls_layout.addStretch()

        self.log_activity("Cleaner initialized.")

    @Inputs.data
    def set_data(self, data):
        self.corpus = data
        if self.corpus:
            self.log_activity(f"Received {len(self.corpus)} articles.")
            self.commit()
        else:
            self.log_activity("Data disconnected.")
            self.Outputs.corpus.send(None)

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
            "keep_nouns": self.keep_nouns,
            "keep_verbs": self.keep_verbs,
            "keep_adj": self.keep_adj,
            "keep_adv": self.keep_adv,
            "keep_propn": self.keep_propn
        }

    def commit(self):
        if self.corpus is None:
            self.Outputs.corpus.send(None)
            return

        self._last_applied_settings = self.get_current_settings()
        self.apply_btn.setEnabled(False)
        self.apply_btn.setText("APPLY FILTER")

        if self.worker and self.worker.isRunning():
            self.worker.terminate()
            self.worker.wait()

        settings = {
            "keep_nouns": self.keep_nouns,
            "keep_verbs": self.keep_verbs,
            "keep_adj": self.keep_adj,
            "keep_adv": self.keep_adv,
            "keep_propn": self.keep_propn,
            "keep_ner": self.keep_ner,
            "use_min_len": self.use_min_len,
            "min_len": self.min_len,
            "use_max_len": self.use_max_len,
            "max_len": self.max_len,
        }

        self.progressBarInit() 
        self.worker = CleanerWorker(self.corpus, settings, self.log_activity)
        self.worker.progress.connect(self.progressBarSet)
        self.worker.finished.connect(self.on_cleaning_finished)
        self.worker.error.connect(self.on_cleaning_error)
        self.worker.start()

    def on_cleaning_finished(self, cleaned_corpus):
        self.progressBarFinished()
        self.Outputs.corpus.send(cleaned_corpus)

    def on_cleaning_error(self, message):
        self.progressBarFinished()
        self.log_activity(f"ERROR: {message}")
        QMessageBox.critical(self, "Cleaning Error", f"An error occurred during text cleaning:\n\n{message}")
