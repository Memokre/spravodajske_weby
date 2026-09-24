from AnyQt.QtCore import QThread, pyqtSignal
from .core import extract_and_update_settings, evaluate_topic_filter

class TopicExtractWorker(QThread):
    finished = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, corpus, current_settings, topic_memory):
        super().__init__()
        self.corpus = corpus
        self.current_settings = current_settings
        self.topic_memory = topic_memory
        self.is_stopped = False

    def stop(self):
        self.is_stopped = True

    def run(self):
        try:
            res = extract_and_update_settings(
                self.corpus,
                self.current_settings,
                self.topic_memory,
                is_stopped_cb=lambda: self.is_stopped
            )
            if not self.is_stopped:
                self.finished.emit(res)
        except Exception as e:
            if not self.is_stopped:
                self.error.emit(str(e))

class TopicFilterWorker(QThread):
    finished = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, corpus, active_rules, filter_mode, exclude_topicless):
        super().__init__()
        self.corpus = corpus
        self.active_rules = active_rules
        self.filter_mode = filter_mode
        self.exclude_topicless = exclude_topicless
        self.is_stopped = False

    def stop(self):
        self.is_stopped = True

    def run(self):
        try:
            res = evaluate_topic_filter(
                self.corpus,
                self.active_rules,
                self.filter_mode,
                self.exclude_topicless,
                is_stopped_cb=lambda: self.is_stopped
            )
            if not self.is_stopped:
                self.finished.emit(res)
        except Exception as e:
            if not self.is_stopped:
                self.error.emit(str(e))
