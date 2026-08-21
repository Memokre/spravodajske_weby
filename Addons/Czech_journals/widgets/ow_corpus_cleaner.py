import sys
import json
import numpy as np
from AnyQt.QtCore import pyqtSignal, QThread, Qt
from AnyQt.QtWidgets import QMessageBox, QGroupBox, QVBoxLayout, QHBoxLayout

from Orange.widgets import gui
from Orange.widgets.widget import Input, Output
from Orange.widgets.settings import Setting

from Addons.Czech_journals.widgets.core_ui import CzechJournalsBaseWidget
from Addons.Czech_journals import funcs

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
            
            use_lower = self.settings.get("use_lower", True)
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
                    
                filtered_text = " ".join(final_words)
                if self.settings.get("use_original"):
                    pass
                elif use_lower:
                    filtered_text = filtered_text.lower()
                else:
                    filtered_text = filtered_text.upper()
                    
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
    name = "Czech Corpus Cleaner"
    description = "A visual interface for cleaning text, applying POS filters, and lemmatization."
    icon = "corpus_cleaner/icons/filter.svg"
    priority = 100
    category = "Czech Journals"
    
    want_main_area = False
    width = 750 
    height = 400

    case_transform = Setting(1) # 0=Original, 1=Lower, 2=Upper
    
    keep_nouns = Setting(True)
    keep_verbs = Setting(True)
    keep_adj = Setting(True)
    keep_propn = Setting(True)
    keep_adv = Setting(False)
    
    use_min_len = Setting(True)
    min_len = Setting(3) 
    use_max_len = Setting(False)
    max_len = Setting(20)

    class Inputs:
        data = Input("Corpus", Corpus) if TRY_CORPUS else None

    class Outputs:
        corpus = Output("Corpus", Corpus) if TRY_CORPUS else None
        data = Output("Data", Table) if TRY_CORPUS else None

    def __init__(self):
        super().__init__()
        self.corpus = None
        self.worker = None

        # Build UI
        box_text = gui.widgetBox(self.controls_panel, "Text Processing")
        gui.radioButtons(
            box_text, self, "case_transform", btnLabels=["Original", "lowercase", "UPPERCASE"],
            callback=self.on_settings_changed
        )
        
        gui.separator(box_text)
        gui.checkBox(box_text, self, "use_min_len", "Min Word Length", callback=self.on_settings_changed)
        gui.spin(box_text, self, "min_len", 1, 20, callback=self.on_settings_changed)
        gui.checkBox(box_text, self, "use_max_len", "Max Word Length", callback=self.on_settings_changed)
        gui.spin(box_text, self, "max_len", 1, 100, callback=self.on_settings_changed)

        box_filter = gui.widgetBox(self.controls_panel, "Filter Words (POS)")
        gui.checkBox(box_filter, self, "keep_nouns", "Nouns (NOUN)", callback=self.on_settings_changed)
        gui.checkBox(box_filter, self, "keep_verbs", "Verbs (VERB)", callback=self.on_settings_changed)
        gui.checkBox(box_filter, self, "keep_adj", "Adjectives (ADJ)", callback=self.on_settings_changed)
        gui.checkBox(box_filter, self, "keep_adv", "Adverbs (ADV)", callback=self.on_settings_changed)
        gui.checkBox(box_filter, self, "keep_propn", "Proper Nouns (PROPN)", callback=self.on_settings_changed)

        self.controls_layout.addSpacing(20)
        self.apply_btn = self.build_action_button("APPLY FILTER", "#FF9800")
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
            self.Outputs.data.send(None)

    def on_settings_changed(self):
        if self.corpus:
            self.commit()

    def commit(self):
        if self.corpus is None:
            self.Outputs.corpus.send(None)
            self.Outputs.data.send(None)
            return

        if self.worker and self.worker.isRunning():
            self.worker.terminate()
            self.worker.wait()

        settings = {
            "use_original": self.case_transform == 0,
            "use_lower": self.case_transform == 1,
            "keep_nouns": self.keep_nouns,
            "keep_verbs": self.keep_verbs,
            "keep_adj": self.keep_adj,
            "keep_adv": self.keep_adv,
            "keep_propn": self.keep_propn,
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
        self.Outputs.data.send(cleaned_corpus)

    def on_cleaning_error(self, message):
        self.progressBarFinished()
        self.log_activity(f"ERROR: {message}")
        QMessageBox.critical(self, "Cleaning Error", f"An error occurred during text cleaning:\n\n{message}")