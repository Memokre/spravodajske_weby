from AnyQt.QtCore import QThread, pyqtSignal
from .ner_extractor import extract_corpus_entities


class CorpusEntityExtractWorker(QThread):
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
