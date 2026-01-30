import sys
from AnyQt.QtCore import pyqtSignal, QThread
from Orange.widgets import gui
from Orange.widgets.widget import OWWidget, Input, Output
from Orange.widgets.settings import Setting
from Addons.Czech_journals.widgets.corpus_cleaner.main_tab import MainTab

TRY_CORPUS = False
try:
    from orangecontrib.text.corpus import Corpus
    TRY_CORPUS = True
except ImportError:
    pass

class CleanerWorker(QThread):
    progress = pyqtSignal(float)
    finished = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, corpus, settings, main_tab_ref):
        super().__init__()
        self.corpus = corpus
        self.settings = settings
        self.main_tab = main_tab_ref

    def run(self):
        try:
            result = self.main_tab.perform_cleaning_logic(self.corpus, self.settings, self.progress.emit)
            self.finished.emit(result)
        except Exception as e:
            self.error.emit(str(e))

class OWCorpusCleaner(OWWidget):
    name = "Czech Corpus Cleaner"
    description = "Cleans Czech text using Stanza lemmatization."
    icon = "icons/corpus_cleaner.svg"
    priority = 20
    category = "Czech Journals"
    help = "widgets/corpus_cleaner"
    
    want_main_area = False
    width = 750 
    height = 280

    # UI Settings
    do_lemmatize = Setting(True)
    case_transform = Setting(0) # 0 = Lower, 1 = Upper
    
    # Filter Settings
    keep_nouns = Setting(True)
    keep_verbs = Setting(True)
    keep_adj = Setting(True)
    keep_propn = Setting(True)
    keep_adv = Setting(False)
    
    # Constraints
    min_len_active = Setting(True)
    min_length = Setting(3) 
    max_len_active = Setting(False)
    max_length = Setting(20)
    
    # Update Check
    check_updates = Setting(False)

    class Inputs:
        data = Input("Corpus", Corpus) if TRY_CORPUS else None

    class Outputs:
        sample = Output("Corpus", Corpus) if TRY_CORPUS else None

    def __init__(self):
        super().__init__()
        
        # --- SAFEGUARDS ---
        # 1. Type safety for lengths
        try: self.min_length = int(self.min_length)
        except: self.min_length = 3
        try: self.max_length = int(self.max_length)
        except: self.max_length = 20
            
        # 2. Logic safety for Case Transform
        # If user had 'Keep Original' (index 2) saved, force reset to Lowercase (0)
        if self.case_transform > 1:
            self.case_transform = 0
        # ------------------

        self.corpus = None
        self.worker = None
        
        self.main_tab = MainTab(self)
        self.controlArea.layout().addWidget(self.main_tab)

    @Inputs.data
    def set_data(self, data):
        self.corpus = data
        if data is not None:
            self.start_cleaning()
        else:
            self.Outputs.sample.send(None)

    def start_cleaning(self):
        if self.corpus is None: return
        
        if self.main_tab:
            self.main_tab.mark_clean()

        if self.worker and self.worker.isRunning():
            self.worker.terminate()
            self.worker.wait()

        settings = {
            "do_lemmatize": self.do_lemmatize,
            "case_transform": self.case_transform,
            "keep_nouns": self.keep_nouns,
            "keep_verbs": self.keep_verbs,
            "keep_adj": self.keep_adj,
            "keep_propn": self.keep_propn,
            "keep_adv": self.keep_adv,
            "min_len_active": self.min_len_active,
            "min_length": self.min_length,
            "max_len_active": self.max_len_active, 
            "max_length": self.max_length,
            "check_updates": self.check_updates
        }

        self.progressBarInit() 
        self.worker = CleanerWorker(self.corpus, settings, self.main_tab)
        self.worker.progress.connect(self.progressBarSet)
        self.worker.finished.connect(self.on_cleaning_finished)
        self.worker.error.connect(self.on_cleaning_error)
        self.worker.start()

    def on_cleaning_finished(self, cleaned_corpus):
        self.progressBarFinished()
        self.Outputs.sample.send(cleaned_corpus)

    def on_cleaning_error(self, message):
        self.progressBarFinished()
        print(f"Cleaning Error: {message}")