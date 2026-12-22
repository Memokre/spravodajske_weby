from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QTableWidget, QTableWidgetItem, QHeaderView,
    QProgressBar, QGroupBox, QAbstractItemView
)
from AnyQt.QtCore import Qt

from .text_tab import BaseInspectorTab
from Addons.Czech_journals.widgets.common.style import P


class SentimentTab(BaseInspectorTab):
    def __init__(self, parent_widget):
        super().__init__(parent_widget)
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(12, 12, 12, 12)
        self.layout.setSpacing(12)

        self.content_widget = QWidget()
        self.content_layout = QVBoxLayout(self.content_widget)
        self.content_layout.setContentsMargins(0, 0, 0, 0)
        self.content_layout.setSpacing(12)

        self.polarity_box = QGroupBox("Document Sentiment Polarity")
        pol_layout = QVBoxLayout(self.polarity_box)
        self.pol_label = QLabel("Polarity: -")
        self.pol_label.setStyleSheet("font-size: 15px; font-weight: bold;")
        pol_layout.addWidget(self.pol_label)

        self.pol_progress = QProgressBar()
        self.pol_progress.setRange(0, 100)
        self.pol_progress.setTextVisible(True)
        pol_layout.addWidget(self.pol_progress)
        self.content_layout.addWidget(self.polarity_box)

        self.emotion_box = QGroupBox("Document Emotional Breakdown")
        self.emo_layout = QVBoxLayout(self.emotion_box)
        self.emo_widgets = {}
        emotions = ["joy", "sadness", "anger", "fear", "disgust", "neutral"]
        for emo in emotions:
            row = QHBoxLayout()
            lbl = QLabel(emo.capitalize())
            lbl.setFixedWidth(80)
            pbar = QProgressBar()
            pbar.setRange(0, 100)
            row.addWidget(lbl)
            row.addWidget(pbar)
            self.emo_layout.addLayout(row)
            self.emo_widgets[emo] = pbar
        self.content_layout.addWidget(self.emotion_box)

        self.entity_sent_box = QGroupBox("Aspect-based Entity Sentiment")
        es_layout = QVBoxLayout(self.entity_sent_box)
        self.es_table = QTableWidget()
        self.es_table.setColumnCount(4)
        self.es_table.setHorizontalHeaderLabels(["Entity", "Mentions", "Average Polarity", "Score Gauge"])
        self.es_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.es_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.es_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.es_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.es_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        es_layout.addWidget(self.es_table)
        self.content_layout.addWidget(self.entity_sent_box, 1)

        self.layout.addWidget(self.content_widget, 1)
        self.missing_banner = self.make_missing_banner("sentiment", "Sentiment & Emotion Analysis", "Sentiment Labeler")
        self.layout.addWidget(self.missing_banner)
        self.missing_banner.hide()

    def update_content(self, article_data, corpus_caps):
        if not article_data:
            return
        caps = article_data.get("capabilities", {})
        has_sentiment = caps.get("sentiment", False)
        has_es = caps.get("entity_sentiment", False)

        if not has_sentiment and not has_es:
            self.content_widget.hide()
            self.missing_banner.show()
            return

        self.missing_banner.hide()
        self.content_widget.show()

        sent = article_data.get("sentiment", {})
        pol_lbl = sent.get("polarity", "neutral").capitalize()
        pol_score = sent.get("polarity_score", 0.0)
        score_pct = int(pol_score * 100) if pol_score > 0 else 0

        color_hex = P.GREEN_700 if pol_lbl.lower() == "positive" else (P.RED_700 if pol_lbl.lower() == "negative" else P.SLATE_500)
        self.pol_label.setText(f"Polarity: <span style='color: {color_hex};'>{pol_lbl}</span> ({score_pct}% confidence)")
        self.pol_progress.setValue(score_pct)

        emo_probs = sent.get("emotion_probs", {})
        emo_label = sent.get("emotion", "")
        for emo, pbar in self.emo_widgets.items():
            prob = emo_probs.get(emo, 0.0)
            if prob == 0.0 and emo == emo_label:
                prob = sent.get("emotion_score", 0.0)
            pbar.setValue(int(prob * 100))

        es_dict = article_data.get("entity_sentiment", {})
        self.es_table.setRowCount(len(es_dict))
        for r_idx, (ename, s_info) in enumerate(sorted(es_dict.items())):
            avg = s_info.get("avg", 0.0)
            cnt = s_info.get("count", 1)

            it_name = QTableWidgetItem(ename)
            it_cnt = QTableWidgetItem(str(cnt))
            it_cnt.setTextAlignment(Qt.AlignCenter)

            it_avg = QTableWidgetItem(f"{avg:+.2f}")
            it_avg.setTextAlignment(Qt.AlignCenter)
            if avg > 0.05:
                it_avg.setForeground(Qt.darkGreen)
            elif avg < -0.05:
                it_avg.setForeground(Qt.red)

            gauge_str = "+ Positive" if avg > 0.05 else ("- Negative" if avg < -0.05 else "Neutral")
            it_gauge = QTableWidgetItem(gauge_str)
            it_gauge.setTextAlignment(Qt.AlignCenter)

            self.es_table.setItem(r_idx, 0, it_name)
            self.es_table.setItem(r_idx, 1, it_cnt)
            self.es_table.setItem(r_idx, 2, it_avg)
            self.es_table.setItem(r_idx, 3, it_gauge)


class TopicsTab(BaseInspectorTab):
    def __init__(self, parent_widget):
        super().__init__(parent_widget)
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(12, 12, 12, 12)
        self.layout.setSpacing(12)

        self.content_widget = QWidget()
        self.content_layout = QVBoxLayout(self.content_widget)
        self.content_layout.setContentsMargins(0, 0, 0, 0)
        self.content_layout.setSpacing(12)

        self.primary_box = QGroupBox("Primary Topic Assignment")
        prim_layout = QVBoxLayout(self.primary_box)
        self.prim_label = QLabel("Primary Topic: -")
        self.prim_label.setStyleSheet(f"font-size: 16px; font-weight: bold; color: {P.GREEN_700};")
        prim_layout.addWidget(self.prim_label)

        self.prim_progress = QProgressBar()
        self.prim_progress.setRange(0, 100)
        self.prim_progress.setTextVisible(True)
        prim_layout.addWidget(self.prim_progress)
        self.content_layout.addWidget(self.primary_box)

        self.all_box = QGroupBox("All Associated Topics & Weights")
        all_layout = QVBoxLayout(self.all_box)
        self.topic_table = QTableWidget()
        self.topic_table.setColumnCount(3)
        self.topic_table.setHorizontalHeaderLabels(["Topic Name", "Probability / Weight", "Confidence Meter"])
        self.topic_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.topic_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.topic_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.topic_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        all_layout.addWidget(self.topic_table)
        self.content_layout.addWidget(self.all_box, 1)

        self.layout.addWidget(self.content_widget, 1)
        self.missing_banner = self.make_missing_banner("topics", "Topic Modeling", "Topic Map Labeler")
        self.layout.addWidget(self.missing_banner)
        self.missing_banner.hide()

    def update_content(self, article_data, corpus_caps):
        if not article_data:
            return
        caps = article_data.get("capabilities", {})
        if not caps.get("topics", False):
            self.content_widget.hide()
            self.missing_banner.show()
            return

        self.missing_banner.hide()
        self.content_widget.show()

        prim_name = article_data.get("primary_topic") or "Unassigned"
        prim_score = article_data.get("primary_score", 0.0)
        prim_pct = int(prim_score * 100) if prim_score > 0 else (100 if prim_name != "Unassigned" else 0)

        self.prim_label.setText(f"Primary Topic: <b>{prim_name}</b>")
        self.prim_progress.setValue(prim_pct)

        topics = article_data.get("topics", [])
        self.topic_table.setUpdatesEnabled(False)
        self.topic_table.blockSignals(True)
        try:
            self.topic_table.setRowCount(len(topics))
            for r_idx, t_item in enumerate(topics):
                t_name = t_item.get("name", "")
                t_score = t_item.get("score", 0.0)
                t_pct = int(t_score * 100)

                it_name = QTableWidgetItem(t_name)
                it_score = QTableWidgetItem(f"{t_score:.3f}" if t_score > 0 else "-")
                it_score.setTextAlignment(Qt.AlignCenter)

                pbar = QProgressBar()
                pbar.setRange(0, 100)
                pbar.setValue(t_pct)

                self.topic_table.setItem(r_idx, 0, it_name)
                self.topic_table.setItem(r_idx, 1, it_score)
                self.topic_table.setCellWidget(r_idx, 2, pbar)
        finally:
            self.topic_table.blockSignals(False)
            self.topic_table.setUpdatesEnabled(True)
