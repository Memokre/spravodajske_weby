from AnyQt.QtCore import pyqtSignal, QThread
from .data_adapter import (
    extract_topics,
    extract_polarity,
    extract_emotion,
    extract_ner,
    extract_category_column,
)

class DistributionComputeWorker(QThread):
    finished = pyqtSignal(list, str)
    error = pyqtSignal(str)

    def __init__(self, corpus, v_info, target_type, view_mode, sentiment_submode, ner_submode, ner_top_n, ner_filter, inst, title):
        super().__init__()
        self.corpus = corpus
        self.v_info = v_info
        self.target_type = target_type
        self.view_mode = view_mode
        self.sentiment_submode = sentiment_submode
        self.ner_submode = ner_submode
        self.ner_top_n = ner_top_n
        self.ner_filter = ner_filter
        self.inst = inst
        self.title = title
        self.is_stopped = False

    def stop(self):
        self.is_stopped = True

    def run(self):
        try:
            segments = []
            heading = ""
            if self.target_type == "TOPICS":
                segments = extract_topics(self.corpus, self.v_info, self.view_mode, self.inst)
                heading = self.title if self.view_mode == "ARTICLE" else "Corpus Topic Distribution"
            elif self.target_type == "POLARITY":
                segments = extract_polarity(self.corpus, self.v_info, self.view_mode, self.sentiment_submode, self.inst)
                heading = self.title if self.view_mode == "ARTICLE" else f"Corpus Polarity ({'Average' if self.sentiment_submode == 'PROBABILITIES' else 'Dominant'})"
            elif self.target_type == "EMOTION":
                segments = extract_emotion(self.corpus, self.v_info, self.view_mode, self.sentiment_submode, self.inst)
                heading = self.title if self.view_mode == "ARTICLE" else f"Corpus Emotion ({'Average' if self.sentiment_submode == 'PROBABILITIES' else 'Dominant'})"
            elif self.target_type == "NER":
                segments = extract_ner(self.corpus, self.v_info, self.view_mode, self.ner_submode, self.ner_top_n, self.ner_filter, self.inst)
                ner_mode_label = "Categories" if self.ner_submode == "CATEGORIES" else f"Top {self.ner_top_n} Entities"
                heading = self.title if self.view_mode == "ARTICLE" else f"Corpus NER ({ner_mode_label})"
            elif self.target_type in ("THEMES", "SOURCE") or self.target_type.startswith("COL::"):
                segments = extract_category_column(self.corpus, self.v_info, self.target_type, self.view_mode, self.inst)
                col_title = "Dynamic Themes" if self.target_type == "THEMES" else (
                    "News Sources" if self.target_type == "SOURCE" else self.target_type[5:]
                )
                heading = self.title if self.view_mode == "ARTICLE" else f"Corpus {col_title} Distribution"

            if self.is_stopped:
                return
            self.finished.emit(segments, heading)
        except Exception as e:
            if not self.is_stopped:
                self.error.emit(str(e))
