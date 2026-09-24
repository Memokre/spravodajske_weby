from AnyQt.QtCore import QThread, pyqtSignal
from Addons.Czech_journals.widgets.common.ner_selector.ner_extractor import extract_corpus_entities
from .data_processor import apply_cleaning_rules

class NERCleanExtractWorker(QThread):
    finished = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, corpus):
        super().__init__()
        self.corpus = corpus
        self.is_stopped = False

    def stop(self):
        self.is_stopped = True

    def run(self):
        try:
            res = extract_corpus_entities(self.corpus, lambda: self.is_stopped)
            if not self.is_stopped:
                self.finished.emit(res)
        except Exception as e:
            if not self.is_stopped:
                self.error.emit(str(e))

class NERCleanApplyWorker(QThread):
    progress = pyqtSignal(float)
    finished = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, corpus, mapping_rules, extracted_entities, min_freq=2):
        super().__init__()
        self.corpus = corpus
        self.mapping_rules = mapping_rules
        self.extracted_entities = extracted_entities
        self.min_freq = min_freq
        self.is_stopped = False

    def stop(self):
        self.is_stopped = True

    def run(self):
        try:
            def _progress(val):
                if not self.is_stopped:
                    self.progress.emit(float(val))

            res = apply_cleaning_rules(
                self.corpus,
                self.mapping_rules,
                self.extracted_entities,
                min_freq=self.min_freq,
                progress_cb=_progress,
                is_stopped_cb=lambda: self.is_stopped
            )
            if not self.is_stopped:
                self.finished.emit(res)
        except Exception as e:
            if not self.is_stopped:
                self.error.emit(str(e))


class NERAutoSuggestWorker(QThread):
    finished = pyqtSignal(str, list)
    error = pyqtSignal(str)

    def __init__(self, suggester, main_ent, threshold=0.45, excluded_lookup=None):
        super().__init__()
        self.suggester = suggester
        self.main_ent = main_ent
        self.threshold = threshold
        self.excluded_lookup = excluded_lookup or set()
        self.is_stopped = False

    def stop(self):
        self.is_stopped = True

    def run(self):
        try:
            if " [" in self.main_ent and self.main_ent.endswith("]"):
                main_name, main_type = self.main_ent.rsplit(" [", 1)
                main_type = main_type[:-1]
            else:
                main_name = self.main_ent
                main_type = "MISC"
            res = self.suggester.suggest_variants(
                main_name,
                main_type,
                threshold=self.threshold,
                excluded_lookup=self.excluded_lookup
            )
            if not self.is_stopped:
                self.finished.emit(self.main_ent, res)
        except Exception as e:
            if not self.is_stopped:
                self.error.emit(str(e))
