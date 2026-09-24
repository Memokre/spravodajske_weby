from AnyQt.QtCore import QThread, pyqtSignal
from Addons.Czech_journals.widgets.common.ner_selector.ner_extractor import (
    extract_corpus_entities,
    filter_corpus_by_entities
)

class EntityExtractWorker(QThread):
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

class EntityFilterWorker(QThread):
    finished = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, corpus, article_entity_sets, selected_entity_names, filter_entity_lists=False):
        super().__init__()
        self.corpus = corpus
        self.article_entity_sets = article_entity_sets
        self.selected_entity_names = selected_entity_names
        self.filter_entity_lists = filter_entity_lists
        self.is_stopped = False

    def stop(self):
        self.is_stopped = True

    def run(self):
        try:
            res = filter_corpus_by_entities(
                self.corpus,
                self.article_entity_sets,
                self.selected_entity_names,
                filter_entity_lists=self.filter_entity_lists,
                is_stopped_cb=lambda: self.is_stopped
            )
            if not self.is_stopped:
                self.finished.emit(res)
        except Exception as e:
            if not self.is_stopped:
                self.error.emit(str(e))
