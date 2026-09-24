import os
from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTextBrowser, QTableWidget, QTableWidgetItem, QHeaderView,
    QProgressBar, QGroupBox, QRadioButton, QButtonGroup, QLineEdit,
    QAbstractItemView
)
from AnyQt.QtCore import Qt, QUrl
from AnyQt.QtGui import QDesktopServices, QIcon, QTextDocument

from .missing_help import show_missing_feature_dialog
from .html_renderer import render_article_html

class BaseInspectorTab(QWidget):
    def __init__(self, parent_widget):
        super().__init__()
        self.parent_widget = parent_widget

    def make_missing_banner(self, feature_key, title, recommended_widget):
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(16, 20, 16, 20)
        layout.setSpacing(10)

        card = QWidget()
        card.setStyleSheet("""
            QWidget {
                background-color: #f8fafc;
                border: 1px dashed #cbd5e1;
                border-radius: 8px;
            }
        """)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(20, 24, 20, 24)
        card_layout.setSpacing(12)

        header_row = QHBoxLayout()
        icon_lbl = QLabel("!")
        icon_lbl.setStyleSheet("font-size: 20px; font-weight: bold; color: #b45309; background: transparent; border: none;")
        header_row.addWidget(icon_lbl)

        txt_col = QVBoxLayout()
        title_lbl = QLabel(f"<b>{title} is not available in this corpus</b>")
        title_lbl.setStyleSheet("font-size: 14px; color: #1e293b; background: transparent; border: none;")
        subtitle_lbl = QLabel(f"To unlock this analysis, add the <b>{recommended_widget}</b> widget to your canvas.")
        subtitle_lbl.setStyleSheet("font-size: 12px; color: #64748b; background: transparent; border: none;")
        txt_col.addWidget(title_lbl)
        txt_col.addWidget(subtitle_lbl)
        header_row.addLayout(txt_col)
        header_row.addStretch()

        help_btn = QPushButton("Why & How to Add")
        help_btn.setStyleSheet("""
            QPushButton {
                background-color: #0284c7;
                color: white;
                font-weight: bold;
                font-size: 12px;
                padding: 6px 14px;
                border-radius: 4px;
                border: none;
            }
            QPushButton:hover {
                background-color: #0369a1;
            }
        """)
        help_btn.clicked.connect(lambda: show_missing_feature_dialog(self, feature_key))
        header_row.addWidget(help_btn)

        card_layout.addLayout(header_row)
        layout.addWidget(card)
        layout.addStretch()
        return container

class ArticleTextTab(BaseInspectorTab):
    def __init__(self, parent_widget):
        super().__init__(parent_widget)
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(8, 8, 8, 8)
        self.layout.setSpacing(6)

        ctrl_bar = QHBoxLayout()
        ctrl_bar.setContentsMargins(4, 2, 4, 4)

        mode_lbl = QLabel("<b>Display Mode:</b>")
        ctrl_bar.addWidget(mode_lbl)

        self.btn_group = QButtonGroup(self)
        self.rb_entities = QRadioButton("Entity Highlights")
        self.rb_raw = QRadioButton("Raw Text")
        self.rb_filtered = QRadioButton("Filtered / Cleaned")
        self.rb_entities.setChecked(True)

        self.btn_group.addButton(self.rb_entities, 0)
        self.btn_group.addButton(self.rb_raw, 1)
        self.btn_group.addButton(self.rb_filtered, 2)

        ctrl_bar.addWidget(self.rb_entities)
        ctrl_bar.addWidget(self.rb_raw)
        ctrl_bar.addWidget(self.rb_filtered)
        ctrl_bar.addStretch()

        self.btn_group.buttonClicked.connect(self._on_mode_changed)
        self.layout.addLayout(ctrl_bar)

        self.browser = QTextBrowser()
        self.browser.setOpenLinks(False)
        self.browser.anchorClicked.connect(self._on_anchor_clicked)
        self.browser.setStyleSheet("border: 1px solid #e2e8f0; border-radius: 6px; background-color: #ffffff;")
        self.layout.addWidget(self.browser, 1)

        self.current_article = None
        self.corpus_caps = {}
        self._register_resources()

    def _register_resources(self):
        icon_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "icons", "link_external.svg")
        if os.path.exists(icon_path):
            pixmap = QIcon(icon_path).pixmap(14, 14)
            self.browser.document().addResource(QTextDocument.ImageResource, QUrl("icon://link"), pixmap)

    def _on_mode_changed(self):
        self.update_content(self.current_article, self.corpus_caps)

    def _on_anchor_clicked(self, url):
        url_str = url.toString()
        if url_str.startswith("help:"):
            feature_key = url_str.split(":", 1)[1]
            show_missing_feature_dialog(self, feature_key)
        elif url_str.startswith("action:"):
            from .controller import handle_link_clicked
            handle_link_clicked(self.parent_widget, url)
        else:
            QDesktopServices.openUrl(url)

    def update_content(self, article_data, corpus_caps):
        self.current_article = article_data
        self.corpus_caps = corpus_caps
        if not article_data:
            self.browser.setHtml("<p style='padding: 20px; color: #94a3b8;'>No article selected.</p>")
            return

        mode = "entities"
        if self.rb_raw.isChecked():
            mode = "raw"
        elif self.rb_filtered.isChecked():
            mode = "filtered"

        self._register_resources()
        html_content = render_article_html(article_data, corpus_caps, view_mode=mode)
        self.browser.setHtml(html_content)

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

        color_hex = "#15803d" if pol_lbl.lower() == "positive" else ("#b91c1c" if pol_lbl.lower() == "negative" else "#64748b")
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
        self.prim_label.setStyleSheet("font-size: 16px; font-weight: bold; color: #0f766e;")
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

class TokensTab(BaseInspectorTab):
    def __init__(self, parent_widget):
        super().__init__(parent_widget)
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(12, 12, 12, 12)
        self.layout.setSpacing(8)

        self.content_widget = QWidget()
        self.content_layout = QVBoxLayout(self.content_widget)
        self.content_layout.setContentsMargins(0, 0, 0, 0)
        self.content_layout.setSpacing(8)

        top_row = QHBoxLayout()
        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText("Filter tokens by word, lemma, or POS tag...")
        self.search_box.textChanged.connect(self._on_search_changed)
        top_row.addWidget(self.search_box)

        self.count_lbl = QLabel("0 tokens")
        self.count_lbl.setStyleSheet("color: #64748b; font-size: 11px;")
        top_row.addWidget(self.count_lbl)
        self.content_layout.addLayout(top_row)

        self.token_table = QTableWidget()
        self.token_table.setColumnCount(4)
        self.token_table.setHorizontalHeaderLabels(["Index", "Surface Word", "Base Lemma", "Universal POS"])
        self.token_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.token_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.token_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.token_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.token_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.content_layout.addWidget(self.token_table, 1)

        self.layout.addWidget(self.content_widget, 1)
        self.missing_banner = self.make_missing_banner("lemmas", "Lemmatization & Morphological Tags", "Lemmatizer")
        self.layout.addWidget(self.missing_banner)
        self.missing_banner.hide()

        self.all_tokens = []

    def _on_search_changed(self):
        query = self.search_box.text().strip().lower()
        if not query:
            filtered = self.all_tokens
        else:
            filtered = [
                tok for tok in self.all_tokens
                if query in tok.get("word", "").lower()
                or query in tok.get("lemma", "").lower()
                or query in tok.get("pos", "").lower()
            ]
        self._populate_table(filtered)

    def _populate_table(self, tokens_list):
        self.token_table.setRowCount(len(tokens_list))
        self.count_lbl.setText(f"{len(tokens_list)} of {len(self.all_tokens)} tokens")
        for r_idx, tok in enumerate(tokens_list):
            it_idx = QTableWidgetItem(str(r_idx + 1))
            it_idx.setTextAlignment(Qt.AlignCenter)
            it_word = QTableWidgetItem(tok.get("word", ""))
            it_lemma = QTableWidgetItem(tok.get("lemma", ""))
            it_pos = QTableWidgetItem(tok.get("pos", ""))
            it_pos.setTextAlignment(Qt.AlignCenter)

            self.token_table.setItem(r_idx, 0, it_idx)
            self.token_table.setItem(r_idx, 1, it_word)
            self.token_table.setItem(r_idx, 2, it_lemma)
            self.token_table.setItem(r_idx, 3, it_pos)

    def update_content(self, article_data, corpus_caps):
        if not article_data:
            return
        caps = article_data.get("capabilities", {})
        if not caps.get("lemmas", False):
            self.content_widget.hide()
            self.missing_banner.show()
            return

        self.missing_banner.hide()
        self.content_widget.show()
        self.all_tokens = article_data.get("tokens", [])
        self._populate_table(self.all_tokens)

class MetadataTab(QWidget):
    def __init__(self, parent_widget):
        super().__init__()
        self.parent_widget = parent_widget
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(12, 12, 12, 12)
        self.layout.setSpacing(8)

        top_row = QHBoxLayout()
        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText("Filter attributes by name or value...")
        self.search_box.textChanged.connect(self._on_search_changed)
        top_row.addWidget(self.search_box)

        self.count_lbl = QLabel("0 attributes")
        self.count_lbl.setStyleSheet("color: #64748b; font-size: 11px;")
        top_row.addWidget(self.count_lbl)
        self.layout.addLayout(top_row)

        self.meta_table = QTableWidget()
        self.meta_table.setColumnCount(2)
        self.meta_table.setHorizontalHeaderLabels(["Attribute / Variable Name", "Value"])
        self.meta_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.meta_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.meta_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.layout.addWidget(self.meta_table, 1)

        self.all_items = []

    def _on_search_changed(self):
        query = self.search_box.text().strip().lower()
        if not query:
            filtered = self.all_items
        else:
            filtered = [
                (k, v) for k, v in self.all_items
                if query in k.lower() or query in str(v).lower()
            ]
        self._populate_table(filtered)

    def _populate_table(self, items):
        self.meta_table.setRowCount(len(items))
        self.count_lbl.setText(f"{len(items)} of {len(self.all_items)} attributes")
        for r_idx, (k, v) in enumerate(items):
            it_key = QTableWidgetItem(k)
            it_key.setStyleSheet("font-weight: bold; color: #0f172a;")
            it_val = QTableWidgetItem(str(v))
            self.meta_table.setItem(r_idx, 0, it_key)
            self.meta_table.setItem(r_idx, 1, it_val)

    def update_content(self, article_data, corpus_caps):
        if not article_data:
            return
        raw_meta = article_data.get("raw_metadata", {})
        self.all_items = sorted(raw_meta.items())
        self._populate_table(self.all_items)
