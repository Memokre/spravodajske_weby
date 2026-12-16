import numpy as np
from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame, QScrollArea
)
from AnyQt.QtCore import Qt
from Orange.widgets.widget import OWWidget, Input, Output, Msg
from Orange.widgets import gui
from Orange.widgets.settings import Setting
from Orange.data import Table, Domain, ContinuousVariable, StringVariable

from Addons.Czech_journals.utils.signals import Corpus, to_corpus_and_table

from Addons.Czech_journals.widgets.core_ui import CzechJournalsWidgetBase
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
from .sentiment_filter.workers import (
    SentimentExtractWorker,
    SentimentFilterWorker
)
from Addons.Czech_journals.widgets.common.style import P

def build_selected_sentiment_table(polarity_rules, emotion_rules, stats=None):
    active_pol = {k: v for k, v in polarity_rules.items() if v.get("rule", "none") != "none"}
    active_emo = {k: v for k, v in emotion_rules.items() if v.get("rule", "none") != "none"}
    if not active_pol and not active_emo:
        return None
    var_cat = StringVariable("Category")
    var_target = StringVariable("Target")
    var_rule = StringVariable("Rule")
    var_thresh = ContinuousVariable("Threshold")
    var_median = ContinuousVariable("Median")
    domain = Domain([var_thresh, var_median], metas=[var_cat, var_target, var_rule])
    all_rules = []
    for k, v in active_pol.items():
        all_rules.append(("Polarity", k, v))
    for k, v in active_emo.items():
        all_rules.append(("Emotion", k, v))
    n = len(all_rules)
    x_data = np.zeros((n, 2), dtype=np.float64)
    metas = np.empty((n, 3), dtype=object)
    pol_stats = stats.get("polarity", {}) if stats else {}
    emo_stats = stats.get("emotion", {}) if stats else {}
    for i, (cat, key, rdata) in enumerate(all_rules):
        rule = rdata.get("rule", "none")
        if rule in ("top", "dominant"):
            top_x = rdata.get("top_x", 1)
            rule_label = f"Top {top_x}"
            thresh_val = float(top_x)
        elif rule == "prob":
            min_prob = rdata.get("min_prob", 0.50)
            rule_label = f"Prob >= {min_prob:.2f}"
            thresh_val = float(min_prob)
        else:
            rule_label = str(rule)
            thresh_val = 0.0
        med_val = 0.0
        if cat == "Polarity" and key in pol_stats:
            med_val = float(pol_stats[key].get("median_prob", 0.0))
        elif cat == "Emotion" and key in emo_stats:
            med_val = float(emo_stats[key].get("median_prob", 0.0))
        x_data[i, 0] = thresh_val
        x_data[i, 1] = med_val
        metas[i, 0] = str(cat)
        metas[i, 1] = str(key).capitalize()
        metas[i, 2] = str(rule_label)
    return Table.from_numpy(domain, x_data, metas=metas)

class OWSentimentFilter(CzechJournalsWidgetBase):
    name = "Sentiment Filter"
    help = "widgets/sentiment_filter"
    description = "Filter corpus dynamically by article sentiment polarity and emotional tone values."
    icon = "icons/sentiment_filter.svg"
    priority = 62
    category = "Czech Journals"

    class Inputs:
        corpus = Input("Corpus", Corpus)

    class Outputs:
        matching_corpus = Output("Matches Filter (Corpus)", Corpus, default=True)
        matching_table = Output("Matches Filter (Table)", Table)
        selected_rules = Output("Selected Rules (Table)", Table)
        opposite_corpus = Output("Unmatched Filter (Corpus)", Corpus, replaces=["Opposite Filter (Corpus)", "Opposite Filter"])
        opposite_table = Output("Unmatched Filter (Table)", Table, replaces=["Opposite Filter (Table)", "Opposite Filter"])

    class Warning(CzechJournalsWidgetBase.Warning):
        no_sentiment = Msg("Input lacks Sentiment metadata ('Polarity', 'Emotion', or 'sentiment_json'). Add a Sentiment Labeler widget before this step.")

    class Error(CzechJournalsWidgetBase.Error):
        processing_error = Msg("Sentiment filtering failed: {}")

    corpus_requirements = {"sentiment": "required"}

    want_main_area = False
    resizing_enabled = True

    combination_mode = Setting(0, schema_only=True)
    polarity_match_mode = Setting(0, schema_only=True)
    emotion_match_mode = Setting(0, schema_only=True)
    rule_match_mode = Setting(0, schema_only=True)
    exclude_unlabeled = Setting(False, schema_only=True)
    polarity_rules = Setting({}, schema_only=True)
    emotion_rules = Setting({}, schema_only=True)

    def __init__(self):
        super().__init__()
        self.corpus = None
        self.records = []
        self.corpus_stats = {}
        self._extract_worker = None
        self._filter_worker = None

        if self.rule_match_mode != 0 and self.polarity_match_mode == 0 and self.emotion_match_mode == 0:
            self.polarity_match_mode = self.rule_match_mode
            self.emotion_match_mode = self.rule_match_mode

        self._ensure_rules_initialized()

        self.resize(880, 560)
        self.controlArea.layout().setContentsMargins(8, 8, 8, 8)

        top_bar = gui.hBox(self.controlArea)
        top_bar.layout().setContentsMargins(4, 2, 4, 6)
        gui.checkBox(
            top_bar, self, "exclude_unlabeled",
            label="Exclude unclassified / unlabeled articles",
            callback=self._on_setting_changed
        )
        top_bar.layout().addStretch()

        btn_reset = QPushButton("Reset All Rules")
        btn_reset.setStyleSheet("padding: 3px 10px; font-size: 11px;")
        btn_reset.clicked.connect(self.reset_all_rules)
        top_bar.layout().addWidget(btn_reset)

        rules_container = QHBoxLayout()
        rules_container.setSpacing(6)

        box_polarity = gui.widgetBox(self.controlArea, "Sentiment Polarity Rules")
        box_polarity.layout().setContentsMargins(6, 6, 6, 6)

        pol_mode_box = gui.hBox(box_polarity)
        pol_mode_box.layout().setContentsMargins(2, 0, 2, 4)
        gui.radioButtons(
            pol_mode_box, self, "polarity_match_mode",
            btnLabels=["Match ANY (OR)", "Match ALL (AND)"],
            orientation=Qt.Horizontal,
            callback=self._on_setting_changed
        )

        self.polarity_widget = QWidget()
        self.polarity_layout = QVBoxLayout(self.polarity_widget)
        self.polarity_layout.setContentsMargins(0, 0, 0, 0)
        self.polarity_layout.setAlignment(Qt.AlignTop)
        box_polarity.layout().addWidget(self.polarity_widget)
        rules_container.addWidget(box_polarity, stretch=1)

        center_container = QWidget()
        center_layout = QVBoxLayout(center_container)
        center_layout.setContentsMargins(0, 0, 0, 0)
        center_layout.setAlignment(Qt.AlignCenter)
        center_container.setFixedWidth(80)

        center_layout.addStretch()
        center_box = gui.widgetBox(center_container, "Logic")
        center_box.layout().setAlignment(Qt.AlignCenter)
        center_box.layout().setContentsMargins(4, 8, 4, 8)
        gui.radioButtons(
            center_box, self, "combination_mode",
            btnLabels=["AND", "OR"],
            orientation=Qt.Vertical,
            callback=self._on_setting_changed
        )
        center_layout.addWidget(center_box)
        center_layout.addStretch()
        rules_container.addWidget(center_container, stretch=0)

        box_emotion = gui.widgetBox(self.controlArea, "Emotional Tone Rules")
        box_emotion.layout().setContentsMargins(6, 6, 6, 6)

        emo_mode_box = gui.hBox(box_emotion)
        emo_mode_box.layout().setContentsMargins(2, 0, 2, 4)
        gui.radioButtons(
            emo_mode_box, self, "emotion_match_mode",
            btnLabels=["Match ANY (OR)", "Match ALL (AND)"],
            orientation=Qt.Horizontal,
            callback=self._on_setting_changed
        )

        self.emotion_widget = QWidget()
        self.emotion_layout = QVBoxLayout(self.emotion_widget)
        self.emotion_layout.setContentsMargins(0, 0, 0, 0)
        self.emotion_layout.setAlignment(Qt.AlignTop)
        box_emotion.layout().addWidget(self.emotion_widget)
        rules_container.addWidget(box_emotion, stretch=1)

        self.controlArea.layout().addLayout(rules_container)

        self.lbl_summary = QLabel("No corpus connected.")
        self.lbl_summary.setStyleSheet(f"color: {P.SLATE_500}; font-size: 11px; padding: 4px; font-weight: bold;")
        self.controlArea.layout().addWidget(self.lbl_summary)

        self.controlArea.layout().addStretch()
        self.apply_btn = self.build_action_button("Apply Filter")
        self.apply_btn.clicked.connect(self.commit)
        self.controlArea.layout().addWidget(self.apply_btn)

        self._set_applied()
        self.rebuild_ui()

    def _set_apply_pending(self):
        self.set_action_pending(self.apply_btn, "Apply Filter", font_size=12)

    def _set_applied(self):
        self.set_action_applied(self.apply_btn, "Applied", font_size=12)

    def _ensure_rules_initialized(self):
        if not isinstance(self.polarity_rules, dict):
            self.polarity_rules = {}
        for k in POLARITY_KEYS:
            if k not in self.polarity_rules:
                self.polarity_rules[k] = {"rule": "none", "top_x": 1, "min_prob": 0.50}
            else:
                if "top_x" not in self.polarity_rules[k]:
                    self.polarity_rules[k]["top_x"] = 1
                if "min_prob" not in self.polarity_rules[k]:
                    self.polarity_rules[k]["min_prob"] = 0.50

        if not isinstance(self.emotion_rules, dict):
            self.emotion_rules = {}
        for k in EMOTION_KEYS:
            if k not in self.emotion_rules:
                self.emotion_rules[k] = {"rule": "none", "top_x": 1, "min_prob": 0.50}
            else:
                if "top_x" not in self.emotion_rules[k]:
                    self.emotion_rules[k]["top_x"] = 1
                if "min_prob" not in self.emotion_rules[k]:
                    self.emotion_rules[k]["min_prob"] = 0.50

    def reset_all_rules(self):
        pol_stats = self.corpus_stats.get("polarity", {}) if self.corpus_stats else {}
        for k in POLARITY_KEYS:
            med_val = pol_stats.get(k, {}).get("median_prob", 0.50)
            self.polarity_rules[k] = {"rule": "none", "top_x": 1, "min_prob": med_val}
        emo_stats = self.corpus_stats.get("emotion", {}) if self.corpus_stats else {}
        for k in EMOTION_KEYS:
            med_val = emo_stats.get(k, {}).get("median_prob", 0.50)
            self.emotion_rules[k] = {"rule": "none", "top_x": 1, "min_prob": med_val}
        self.polarity_rules = dict(self.polarity_rules)
        self.emotion_rules = dict(self.emotion_rules)
        self.rebuild_ui()
        self.commit()

    def _on_rule_updated(self):
        self.polarity_rules = dict(self.polarity_rules)
        self.emotion_rules = dict(self.emotion_rules)
        self._set_apply_pending()

    def _on_setting_changed(self):
        self._set_apply_pending()

    def rebuild_ui(self):
        build_polarity_ui_rows(self)
        build_emotion_ui_rows(self)

    def _stop_workers(self):
        if self._extract_worker and self._extract_worker.isRunning():
            self._extract_worker.stop()
            if not self._extract_worker.wait(500):
                self._extract_worker.terminate()
                self._extract_worker.wait()
            self._extract_worker = None
        if self._filter_worker and self._filter_worker.isRunning():
            self._filter_worker.stop()
            if not self._filter_worker.wait(500):
                self._filter_worker.terminate()
                self._filter_worker.wait()
            self._filter_worker = None

    @Inputs.corpus
    def set_corpus(self, corpus):
        self._stop_workers()
        self.corpus = corpus
        self.Warning.no_sentiment.clear()
        self.Error.processing_error.clear()
        self.Error.worker_failed.clear()

        if not self.validate_corpus():
            self.records = []
            self.corpus_stats = {}
            self.lbl_summary.setText("Connect a Corpus enriched by Sentiment Labeler." if corpus is None else "Invalid or empty Sentiment metadata.")
            self.rebuild_ui()
            self._set_applied()
            return

        self._extract_worker = SentimentExtractWorker(self.corpus)
        self._extract_worker.finished.connect(self._on_extract_finished)
        self._extract_worker.error.connect(self._on_worker_error)
        self._extract_worker.start()

    def _on_worker_error(self, err_msg):
        self._clear_outputs()
        self._set_applied()
        self.Error.worker_failed(f"Sentiment filtering failed: {err_msg}")

    def _on_extract_finished(self, res):
        records, stats = res
        self.records = records
        self.corpus_stats = stats

        has_pol = self.corpus_stats.get("has_polarity_data", False)
        has_emo = self.corpus_stats.get("has_emotion_data", False)

        if not has_pol and not has_emo:
            self.Error.missing_upstream("Corpus has Sentiment columns, but no valid Polarity or Emotion values were found.")
            self.records = []
            self.lbl_summary.setText("Missing Sentiment metadata. Add Sentiment Labeler before this step.")
            self.rebuild_ui()
            self._set_applied()
            self._clear_outputs()
            return
        self.Warning.no_sentiment.clear()

        pol_stats = stats.get("polarity", {})
        for k in POLARITY_KEYS:
            if self.polarity_rules.get(k, {}).get("rule", "none") == "none":
                med_val = pol_stats.get(k, {}).get("median_prob", 0.50)
                self.polarity_rules[k]["min_prob"] = med_val
                self.polarity_rules[k]["top_x"] = 1

        emo_stats = stats.get("emotion", {})
        for k in EMOTION_KEYS:
            if self.emotion_rules.get(k, {}).get("rule", "none") == "none":
                med_val = emo_stats.get(k, {}).get("median_prob", 0.50)
                self.emotion_rules[k]["min_prob"] = med_val
                self.emotion_rules[k]["top_x"] = 1

        self.polarity_rules = dict(self.polarity_rules)
        self.emotion_rules = dict(self.emotion_rules)

        self.rebuild_ui()
        self.commit()

    def _clear_outputs(self):
        self.Outputs.matching_corpus.send(None)
        self.Outputs.matching_table.send(None)
        self.Outputs.opposite_corpus.send(None)
        self.Outputs.opposite_table.send(None)
        self.Outputs.selected_rules.send(None)

    def _send_data(self, data_slice, is_filtered=True):
        if not self.corpus:
            return
        try:
            out_corpus, out_table = to_corpus_and_table(self.corpus, data_slice, empty_as_table=True)
            if is_filtered:
                self.Outputs.matching_corpus.send(out_corpus)
                self.Outputs.matching_table.send(out_table)
            else:
                self.Outputs.opposite_corpus.send(out_corpus)
                self.Outputs.opposite_table.send(out_table)
        except Exception:
            if is_filtered:
                self.Outputs.matching_corpus.send(None)
                self.Outputs.matching_table.send(None)
            else:
                self.Outputs.opposite_corpus.send(None)
                self.Outputs.opposite_table.send(None)

    def commit(self):
        if not self.corpus or not self.records:
            self._clear_outputs()
            self.lbl_summary.setText("Connect a Corpus enriched by Sentiment Labeler.")
            self._set_applied()
            return

        self._set_applied()

        if self._filter_worker and self._filter_worker.isRunning():
            self._filter_worker.stop()
            if not self._filter_worker.wait(300):
                self._filter_worker.terminate()
                self._filter_worker.wait()
            self._filter_worker = None

        self._filter_worker = SentimentFilterWorker(
            self.records,
            self.polarity_rules,
            self.emotion_rules,
            self.combination_mode,
            self.polarity_match_mode,
            self.emotion_match_mode,
            self.exclude_unlabeled
        )
        self._filter_worker.finished.connect(self._on_filter_finished)
        self._filter_worker.error.connect(self._on_worker_error)
        self._filter_worker.start()

    def _on_filter_finished(self, res):
        matching_indices, opposite_indices = res
        total = len(self.corpus) if self.corpus else 0
        m_cnt = len(matching_indices)
        o_cnt = len(opposite_indices)
        m_pct = (m_cnt / total * 100.0) if total > 0 else 0.0
        o_pct = (o_cnt / total * 100.0) if total > 0 else 0.0

        self.lbl_summary.setText(
            f"Matching: {m_cnt} / {total} ({m_pct:.1f}%)   |   Opposite: {o_cnt} / {total} ({o_pct:.1f}%)"
        )

        self._send_data(matching_indices, is_filtered=True)
        self._send_data(opposite_indices, is_filtered=False)
        rules_table = build_selected_sentiment_table(self.polarity_rules, self.emotion_rules, self.corpus_stats)
        self.Outputs.selected_rules.send(rules_table)
        self._set_applied()

        has_active_pol = any(r.get("rule", "none") != "none" for r in self.polarity_rules.values())
        has_active_emo = any(r.get("rule", "none") != "none" for r in self.emotion_rules.values())
        if not has_active_pol and not has_active_emo and not self.exclude_unlabeled:
            self.Warning.missing_upstream("No active sentiment rules; all articles pass as unmatched.")
        else:
            self.Warning.missing_upstream.clear()

if __name__ == "__main__":
    from AnyQt.QtWidgets import QApplication
    import sys
    app = QApplication(sys.argv)
    w = OWSentimentFilter()
    w.show()
    sys.exit(app.exec())
