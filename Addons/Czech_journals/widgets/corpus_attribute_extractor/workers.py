from AnyQt.QtCore import QThread, pyqtSignal
from .parser import parse_corpus
from .extractor import build_expanded_table, build_catalog_table, build_wide_table, filter_table_columns

class AttributeParseWorker(QThread):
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
            parsed = parse_corpus(self.corpus, lambda: self.is_stopped)
            if not self.is_stopped and parsed is not None:
                self.finished.emit(parsed)
        except Exception as e:
            if not self.is_stopped:
                self.error.emit(str(e))

class AttributeTableWorker(QThread):
    finished = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, corpus, parsed_data, granularity_mode, selected_targets, index_key, selected_columns):
        super().__init__()
        self.corpus = corpus
        self.parsed_data = parsed_data
        self.granularity_mode = granularity_mode
        self.selected_targets = selected_targets
        self.index_key = index_key
        self.selected_columns = selected_columns
        self.is_stopped = False

    def stop(self):
        self.is_stopped = True

    def run(self):
        try:
            articles = self.parsed_data.get("articles", [])
            unique_entities = self.parsed_data.get("unique_entities", {})
            unique_topics = self.parsed_data.get("unique_topics", {})
            unique_sentiments = self.parsed_data.get("unique_sentiments", {})
            mode = self.granularity_mode
            if self.is_stopped:
                return
            if mode == 0:
                table = build_expanded_table(self.corpus, articles, self.selected_targets, lambda: self.is_stopped)
            elif mode == 1:
                table = build_catalog_table(unique_entities, unique_topics, unique_sentiments, self.selected_targets, lambda: self.is_stopped)
            else:
                table = build_wide_table(self.corpus, articles, unique_topics, unique_sentiments, self.selected_targets, self.index_key, lambda: self.is_stopped)
            if self.is_stopped:
                return
            filtered_table = filter_table_columns(table, self.selected_columns)
            if not self.is_stopped:
                self.finished.emit(filtered_table)
        except Exception as e:
            if not self.is_stopped:
                self.error.emit(str(e))
