import os
from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTextBrowser, QRadioButton, QButtonGroup
)
from AnyQt.QtCore import QUrl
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
                background-color: palette(alternate-base);
                border: 1px dashed palette(mid);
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
        title_lbl.setStyleSheet("font-size: 14px; color: palette(window-text); background: transparent; border: none;")
        subtitle_lbl = QLabel(f"To unlock this analysis, add the <b>{recommended_widget}</b> widget to your canvas.")
        subtitle_lbl.setStyleSheet("font-size: 12px; color: palette(mid); background: transparent; border: none;")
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
        self.browser.setStyleSheet("border: 1px solid palette(mid); border-radius: 6px; background-color: palette(base);")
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
