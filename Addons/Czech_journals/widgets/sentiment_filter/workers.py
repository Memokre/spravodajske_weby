from AnyQt.QtCore import QThread, pyqtSignal
from .core import extract_sentiment_records, evaluate_sentiment_filter

class SentimentExtractWorker(QThread):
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
            res = extract_sentiment_records(self.corpus, lambda: self.is_stopped)
            if not self.is_stopped:
                self.finished.emit(res)
        except Exception as e:
            if not self.is_stopped:
                self.error.emit(str(e))

class SentimentFilterWorker(QThread):
    finished = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, records, polarity_rules, emotion_rules, combination_mode, polarity_match_mode, emotion_match_mode, exclude_unlabeled):
        super().__init__()
        self.records = records
        self.polarity_rules = polarity_rules
        self.emotion_rules = emotion_rules
        self.combination_mode = combination_mode
        self.polarity_match_mode = polarity_match_mode
        self.emotion_match_mode = emotion_match_mode
        self.exclude_unlabeled = exclude_unlabeled
        self.is_stopped = False

    def stop(self):
        self.is_stopped = True

    def run(self):
        try:
            res = evaluate_sentiment_filter(
                self.records,
                self.polarity_rules,
                self.emotion_rules,
                self.combination_mode,
                self.polarity_match_mode,
                self.emotion_match_mode,
                self.exclude_unlabeled,
                is_stopped_cb=lambda: self.is_stopped
            )
            if not self.is_stopped:
                self.finished.emit(res)
        except Exception as e:
            if not self.is_stopped:
                self.error.emit(str(e))
