from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QRadioButton, QTextBrowser, QListWidget, QAbstractItemView
)
from Orange.widgets import gui
from Addons.Czech_journals.widgets.common.style import get_global_css, P
from Addons.Czech_journals.widgets.universal_drawer import UniversalDrawer


def build_topic_insights_ui(widget, vis_container_cls):
    widget.resize(1100, 600)

    widget.controlArea.layout().setContentsMargins(8, 8, 8, 8)
    widget.main_h_layout = QHBoxLayout()
    widget.controlArea.layout().addLayout(widget.main_h_layout)

    widget.sidebar = QWidget()
    widget.sidebar_layout = QVBoxLayout()
    widget.sidebar_layout.setContentsMargins(0, 0, 8, 0)
    widget.sidebar.setLayout(widget.sidebar_layout)
    widget.sidebar.setMinimumWidth(250)
    widget.sidebar.setMaximumWidth(350)

    box_mode = gui.widgetBox(widget.sidebar, "View Mode")
    hbox_mode = gui.hBox(box_mode)
    widget.radio_corpus = QRadioButton("CORPUS Level")
    widget.radio_article = QRadioButton("ARTICLE Level")

    if widget.view_mode == "CORPUS":
        widget.radio_corpus.setChecked(True)
    else:
        widget.radio_article.setChecked(True)

    widget.radio_corpus.toggled.connect(widget.on_mode_changed)
    hbox_mode.layout().addWidget(widget.radio_corpus)
    hbox_mode.layout().addWidget(widget.radio_article)

    gui.separator(box_mode)
    gui.spin(box_mode, widget, "top_words_limit", 1, 500, step=1,
             label="Words from model:", callback=widget.on_limit_changed)
    gui.checkBox(box_mode, widget, "use_weighted", "Use weighted counts (probabilities)", callback=widget.on_weighted_changed)
    gui.checkBox(box_mode, widget, "unique_words_only", "Show only unique words", callback=widget.on_unique_words_changed)

    widget.btn_random = QPushButton("Choose Random Article")
    widget.btn_random.setStyleSheet(f"""
        QPushButton {{
            background-color: {P.SLATE_100};
            border: 1px solid {P.SLATE_300};
            border-radius: 4px;
            padding: 8px;
            font-weight: bold;
            color: {P.SLATE_500};
        }}
        QPushButton:hover {{ background-color: {P.SLATE_200}; }}
        QPushButton:disabled {{ color: {P.SLATE_300}; background-color: {P.SLATE_100}; }}
    """)
    widget.btn_random.clicked.connect(widget.choose_random_article)
    widget.btn_random.setEnabled(widget.view_mode == "ARTICLE")
    widget.sidebar_layout.addWidget(widget.btn_random)

    widget.article_list = QListWidget()
    widget.article_list.setSpacing(2)
    widget.article_list.setStyleSheet(f"""
        QListWidget::item {{
            padding: 5px;
            border-bottom: 1px solid {P.SLATE_200};
        }}
        QListWidget::item:selected {{
            background-color: {P.TAG_PER_BG};
            color: {P.INDIGO_800};
            font-weight: bold;
        }}
    """)
    widget.article_list.setWordWrap(True)
    widget.article_list.setSelectionMode(QAbstractItemView.ExtendedSelection)
    widget.article_list.itemSelectionChanged.connect(widget.on_article_selection_changed)
    widget.article_list.setEnabled(widget.view_mode == "ARTICLE")
    widget.sidebar_layout.addWidget(widget.article_list)

    widget.main_h_layout.addWidget(widget.sidebar)

    widget.vis_area = vis_container_cls()
    widget.vis_layout = widget.vis_area.layout

    widget.browser = QTextBrowser()
    widget.browser.setOpenExternalLinks(False)
    widget.browser.setOpenLinks(False)
    widget.browser.anchorClicked.connect(widget.on_anchor_clicked)
    widget.browser.document().setDefaultStyleSheet(get_global_css())
    widget.vis_layout.addWidget(widget.browser)

    widget.drawer = UniversalDrawer(widget.vis_area)
    widget.vis_area.drawer = widget.drawer

    widget.main_h_layout.addWidget(widget.vis_area)
    widget.drawer.hide()
