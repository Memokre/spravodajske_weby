from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QTableWidget, QTableWidgetItem, QHeaderView,
    QLineEdit, QAbstractItemView
)
from AnyQt.QtCore import Qt

from .text_tab import BaseInspectorTab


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
        self.count_lbl.setStyleSheet("color: palette(mid); font-size: 11px;")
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
        self.count_lbl.setStyleSheet("color: palette(mid); font-size: 11px;")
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
            font = it_key.font()
            font.setBold(True)
            it_key.setFont(font)
            it_val = QTableWidgetItem(str(v))
            self.meta_table.setItem(r_idx, 0, it_key)
            self.meta_table.setItem(r_idx, 1, it_val)

    def update_content(self, article_data, corpus_caps):
        if not article_data:
            return
        raw_meta = article_data.get("raw_metadata", {})
        self.all_items = sorted(raw_meta.items())
        self._populate_table(self.all_items)
