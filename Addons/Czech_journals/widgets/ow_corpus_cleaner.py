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

class CleanerWorker(QThread):
    progress = pyqtSignal(float)
    finished = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, corpus, settings, logger_callback):
        super().__init__()
        self.corpus = corpus
        self.settings = settings
        self.logger_callback = logger_callback

    def run(self):
        try:
            self.logger_callback(f"Starting corpus cleaning...")
            
            allowed_pos = []
            if self.settings.get("keep_nouns"): allowed_pos.append('NOUN')
            if self.settings.get("keep_verbs"): allowed_pos.append('VERB')
            if self.settings.get("keep_adj"): allowed_pos.append('ADJ')
            if self.settings.get("keep_adv"): allowed_pos.append('ADV')
            if self.settings.get("keep_propn"): allowed_pos.append('PROPN')
            
            
            min_len = self.settings.get("min_len", 0) if self.settings.get("use_min_len") else 0
            max_len = self.settings.get("max_len", 999) if self.settings.get("use_max_len") else 999
            has_pos_filter = any(self.settings.get(k, False) for k in ["keep_nouns", "keep_verbs", "keep_adj", "keep_propn", "keep_adv"])

            new_data_list = []
            total = len(self.corpus)
            
            for i, example in enumerate(self.corpus):
                row_dict = {m.name: example[m] for m in self.corpus.domain.metas}
                
                tagged_json_str = str(row_dict.get('tagged_content', ""))
                original_text = str(row_dict.get('full_content', ""))
                
                final_words = []
                if tagged_json_str and tagged_json_str != "None" and tagged_json_str.strip():
                    try:
                        parsed = json.loads(tagged_json_str)
                        if isinstance(parsed, list):
                            for tok in parsed:
                                if not isinstance(tok, dict): continue
                                target = tok.get('t', '')
                                pos = tok.get('p', '')
                                
                                if has_pos_filter and pos not in allowed_pos:
                                    continue
                                
                                if min_len > 0 and len(target) < min_len:
                                    continue
                                if max_len < 999 and len(target) > max_len:
                                    continue
                                    
                                final_words.append(target)
                    except Exception:
                        final_words = original_text.split()
                else:
                    final_words = original_text.split()
                    
                if self.settings.get("apply_bigrams"):
                    import os
                    bigrams_path = os.path.join(os.path.dirname(__file__), "..", "DATA", "known_bigrams.json")
                    if not hasattr(self, 'known_bigrams'):
                        self.known_bigrams = set()
                        if os.path.exists(bigrams_path):
                            with open(bigrams_path, 'r', encoding='utf-8') as f:
                                self.known_bigrams = set(json.load(f))
                    
                    if self.known_bigrams:
                        res = []
                        idx = 0
                        n = len(final_words)
                        while idx < n:
                            if idx < n - 1:
                                bg = final_words[idx] + "_" + final_words[idx+1]
                                if bg in self.known_bigrams:
                                    res.append(bg)
                                    idx += 2
                                    continue
                            res.append(final_words[idx])
                            idx += 1
                        final_words = res
                        
                filtered_text = " ".join(final_words)
                    
                row_dict['filtered_content'] = filtered_text
                
                for k, v in row_dict.items():
                    if isinstance(v, np.float64): 
                        row_dict[k] = float(v)
                        
                new_data_list.append(row_dict)
                self.progress.emit((i + 1) / total * 100)

            self.logger_callback(f"Cleaning complete. Outputting {len(new_data_list)} cleaned articles.")
            result = funcs.transform_to_corpus(new_data_list)
            self.finished.emit(result)
        except Exception as e:
            self.error.emit(str(e))


class OWCorpusCleaner(CzechJournalsBaseWidget):
    name = "Corpus Cleaner"
    help = "widgets/corpus_cleaner"
    description = "A visual interface for cleaning text, applying POS filters, and lemmatization."
    icon = "icons/corpus_cleaner.svg"
    priority = 20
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
        gui.checkBox(box_filter, self, "apply_bigrams", "Apply Known Bigrams (Model Match)", callback=self.on_settings_changed)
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
            self.apply_btn.setText("APPLY FILTER (Unsaved Changes)")
        else:
            self.apply_btn.setEnabled(False)
            self.apply_btn.setText("APPLY FILTER (Applied)")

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
        self.apply_btn.setText("APPLY FILTER (Applied)")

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
