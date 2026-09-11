from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame, QScrollArea
)
from AnyQt.QtCore import Qt
from Orange.widgets.widget import OWWidget, Input, Output, Msg
from Orange.widgets import gui
from Orange.widgets.settings import Setting

try:
    from orangecontrib.text.corpus import Corpus
except ImportError:
    Corpus = None

from .sentiment_filter.core import (
    POLARITY_KEYS,
    EMOTION_KEYS,
    extract_sentiment_records,
    evaluate_sentiment_filter
)
from .sentiment_filter.ui_builder import (
    build_polarity_ui_rows,
    build_emotion_ui_rows
)

class OWSentimentFilter(OWWidget):
    name = "Sentiment Filter"
    help = "widgets/sentiment_filter"
    description = "Filter corpus dynamically by article sentiment polarity and emotional tone values."
    icon = "icons/sentiment_filter.svg"
    priority = 62

    class Inputs:
        corpus = Input("Corpus", Corpus) if Corpus else None

    class Outputs:
        matching_corpus = Output("Matches Filter (Corpus)", Corpus) if Corpus else None
        opposite_corpus = Output("Opposite Filter (Corpus)", Corpus) if Corpus else None

    class Warning(OWWidget.Warning):
        no_sentiment = Msg("Input Corpus lacks Sentiment metadata ('Polarity', 'Emotion', or 'sentiment_json'). Run Sentiment Labeler first.")

    want_main_area = False
    resizing_enabled = True

    combination_mode = Setting(0)
    rule_match_mode = Setting(0)
    exclude_unlabeled = Setting(False)
    auto_apply = Setting(True)
    polarity_rules = Setting({}, schema_only=True)
    emotion_rules = Setting({}, schema_only=True)

    def __init__(self):
        super().__init__()
        self.corpus = None
        self.records = []
        self.corpus_stats = {}

        self._ensure_rules_initialized()

        self.resize(860, 640)
        self.controlArea.layout().setContentsMargins(8, 8, 8, 8)

        box_mode = gui.widgetBox(self.controlArea, "Filtering Mode & Logic")

        mode_h = QHBoxLayout()
        gui.radioButtons(
            mode_h, self, "combination_mode",
            btnLabels=["Match BOTH (Polarity AND Emotion)", "Match EITHER (Polarity OR Emotion)"],
            orientation=Qt.Vertical,
            callback=self._on_setting_changed
        )
        gui.radioButtons(
            mode_h, self, "rule_match_mode",
            btnLabels=["Match ANY active rule in group (OR)", "Match ALL active rules in group (AND)"],
            orientation=Qt.Vertical,
            callback=self._on_setting_changed
        )
        box_mode.layout().addLayout(mode_h)

        extra_row = QHBoxLayout()
        gui.checkBox(
            extra_row, self, "exclude_unlabeled",
            label="Exclude unclassified / unlabeled articles",
            callback=self._on_setting_changed
        )
        extra_row.addStretch()

        btn_reset = QPushButton("Reset All Rules")
        btn_reset.setStyleSheet("padding: 3px 10px; font-size: 11px;")
        btn_reset.clicked.connect(self.reset_all_rules)
        extra_row.addWidget(btn_reset)
        box_mode.layout().addLayout(extra_row)

        rules_container = QHBoxLayout()

        box_polarity = gui.widgetBox(self.controlArea, "Sentiment Polarity Rules")
        box_polarity.layout().setContentsMargins(6, 6, 6, 6)
        self.polarity_widget = QWidget()
        self.polarity_layout = QVBoxLayout(self.polarity_widget)
        self.polarity_layout.setContentsMargins(0, 0, 0, 0)
        self.polarity_layout.setAlignment(Qt.AlignTop)
        box_polarity.layout().addWidget(self.polarity_widget)
        rules_container.addWidget(box_polarity, stretch=1)

        box_emotion = gui.widgetBox(self.controlArea, "Emotional Tone Rules")
        box_emotion.layout().setContentsMargins(6, 6, 6, 6)
        self.emotion_widget = QWidget()
        self.emotion_layout = QVBoxLayout(self.emotion_widget)
        self.emotion_layout.setContentsMargins(0, 0, 0, 0)
        self.emotion_layout.setAlignment(Qt.AlignTop)
        box_emotion.layout().addWidget(self.emotion_widget)
        rules_container.addWidget(box_emotion, stretch=1)

        self.controlArea.layout().addLayout(rules_container)

        self.lbl_summary = QLabel("No corpus connected.")
        self.lbl_summary.setStyleSheet("color: #475569; font-size: 11px; padding: 4px; font-weight: bold;")
        self.controlArea.layout().addWidget(self.lbl_summary)

        gui.auto_commit(self.controlArea, self, "auto_apply", "Apply Filter", box=False)

        self.rebuild_ui()

    def _ensure_rules_initialized(self):
        if not isinstance(self.polarity_rules, dict):
            self.polarity_rules = {}
        for k in POLARITY_KEYS:
            if k not in self.polarity_rules:
                self.polarity_rules[k] = {"rule": "none", "min_score": 0.0, "min_prob": 0.50}

        if not isinstance(self.emotion_rules, dict):
            self.emotion_rules = {}
        for k in EMOTION_KEYS:
            if k not in self.emotion_rules:
                self.emotion_rules[k] = {"rule": "none", "min_score": 0.0, "min_prob": 0.50}

    def reset_all_rules(self):
        for k in POLARITY_KEYS:
            self.polarity_rules[k] = {"rule": "none", "min_score": 0.0, "min_prob": 0.50}
        for k in EMOTION_KEYS:
            self.emotion_rules[k] = {"rule": "none", "min_score": 0.0, "min_prob": 0.50}
        self.polarity_rules = dict(self.polarity_rules)
        self.emotion_rules = dict(self.emotion_rules)
        self.rebuild_ui()
        self.commit.deferred()

    def _on_rule_updated(self):
        self.polarity_rules = dict(self.polarity_rules)
        self.emotion_rules = dict(self.emotion_rules)
        if self.auto_apply:
            self.commit.deferred()

    def _on_setting_changed(self):
        if self.auto_apply:
            self.commit.deferred()

    def rebuild_ui(self):
        build_polarity_ui_rows(self)
        build_emotion_ui_rows(self)

    @Inputs.corpus
    def set_corpus(self, corpus):
        self.corpus = corpus
        self.Warning.no_sentiment.clear()

        if not self.corpus or len(self.corpus) == 0:
            self.records = []
            self.corpus_stats = {}
            self.lbl_summary.setText("No corpus connected.")
            self.rebuild_ui()
            self._clear_outputs()
            return

        self.records, self.corpus_stats = extract_sentiment_records(self.corpus)

        has_pol = self.corpus_stats.get("has_polarity_data", False)
        has_emo = self.corpus_stats.get("has_emotion_data", False)

        if not has_pol and not has_emo:
            self.Warning.no_sentiment()

        self.rebuild_ui()
        self.commit.now()

    def _clear_outputs(self):
        if Corpus:
            self.Outputs.matching_corpus.send(None)
            self.Outputs.opposite_corpus.send(None)

    def _send_data(self, data_slice, is_filtered=True):
        if not Corpus or not self.corpus:
            return
        try:
            if not data_slice:
                out_corpus = None
            else:
                out_corpus = Corpus.from_table(self.corpus.domain, self.corpus[data_slice])
            if is_filtered:
                self.Outputs.matching_corpus.send(out_corpus)
            else:
                self.Outputs.opposite_corpus.send(out_corpus)
        except Exception:
            if is_filtered:
                self.Outputs.matching_corpus.send(None)
            else:
                self.Outputs.opposite_corpus.send(None)

    @gui.deferred
    def commit(self):
        if not self.corpus or not self.records:
            self._clear_outputs()
            self.lbl_summary.setText("No corpus connected.")
            return

        matching_indices, opposite_indices = evaluate_sentiment_filter(
            self.records,
            self.polarity_rules,
            self.emotion_rules,
            self.combination_mode,
            self.rule_match_mode,
            self.exclude_unlabeled
        )

        total = len(self.corpus)
        m_cnt = len(matching_indices)
        o_cnt = len(opposite_indices)
        m_pct = (m_cnt / total * 100.0) if total > 0 else 0.0
        o_pct = (o_cnt / total * 100.0) if total > 0 else 0.0

        self.lbl_summary.setText(
            f"Matching: {m_cnt} / {total} ({m_pct:.1f}%)   |   Opposite: {o_cnt} / {total} ({o_pct:.1f}%)"
        )

        self._send_data(matching_indices, is_filtered=True)
        self._send_data(opposite_indices, is_filtered=False)

if __name__ == "__main__":
    from AnyQt.QtWidgets import QApplication
    import sys
    app = QApplication(sys.argv)
    w = OWSentimentFilter()
    w.show()
    sys.exit(app.exec())
