from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QTableWidget, QHeaderView, QSplitter, QTabWidget,
    QAbstractItemView, QPushButton, QListWidget, QTextBrowser, QComboBox
)
from AnyQt.QtCore import Qt
from Orange.widgets import gui

from .html_renderer import register_html_resources
from .tabs import (
    ArticleTextTab,
    SentimentTab,
    TopicsTab,
    TokensTab,
    MetadataTab
)
from Addons.Czech_journals.widgets.common.style import (
    P, hover_color, build_card, style_combo, style_tab_widget,
    style_button_secondary, make_gear_icon
)

def build_ui(widget):
    widget.controlArea.layout().setContentsMargins(8, 8, 8, 8)
    widget.main_h_layout = QHBoxLayout()
    widget.controlArea.layout().addLayout(widget.main_h_layout)

    widget.sidebar = QWidget()
    widget.sidebar_layout = QVBoxLayout()
    widget.sidebar_layout.setContentsMargins(0, 0, 8, 0)
    widget.sidebar.setLayout(widget.sidebar_layout)
    widget.sidebar.setMinimumWidth(260)
    widget.sidebar.setMaximumWidth(340)

    sort_row = QHBoxLayout()
    sort_row.setContentsMargins(0, 0, 0, 2)
    sort_row.setSpacing(6)
    lbl_sort = QLabel("Sort:")
    lbl_sort.setStyleSheet(f"font-size: 11px; color: {P.SLATE_500}; font-weight: bold;")
    sort_row.addWidget(lbl_sort)
    widget.combo_sort = QComboBox()
    style_combo(widget.combo_sort)
    for label, key in (
        ("Default", "default"),
        ("Title (A–Z)", "title_asc"),
        ("Title (Z–A)", "title_desc"),
        ("Newest", "newest"),
        ("Oldest", "oldest"),
        ("Longest", "longest"),
        ("Shortest", "shortest"),
        ("Sentiment (Pos → Neg)", "sent_pos"),
        ("Sentiment (Neg → Pos)", "sent_neg"),
    ):
        widget.combo_sort.addItem(label, key)
    s_idx = widget.combo_sort.findData(getattr(widget, "sort_mode", "default"))
    if s_idx >= 0:
        widget.combo_sort.setCurrentIndex(s_idx)
    widget.combo_sort.currentIndexChanged.connect(widget._on_sort_changed)
    sort_row.addWidget(widget.combo_sort, 1)
    widget.sidebar_layout.addLayout(sort_row)

    widget.chk_similar = gui.checkBox(
        widget.sidebar,
        widget,
        "show_similar_articles",
        label="Show similar articles",
        callback=widget._on_similar_toggled,
    )
    widget.chk_similar.setEnabled(False)
    widget.chk_similar.setToolTip("Requires Cluster_ID from Article Similarity.")

    widget.article_list = QListWidget()
    widget.article_list.setSelectionMode(QAbstractItemView.ExtendedSelection)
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
    widget.article_list.currentRowChanged.connect(widget._on_article_selected)
    widget.article_list.itemSelectionChanged.connect(widget._on_selection_changed)
    widget.sidebar_layout.addWidget(widget.article_list, stretch=2)

    widget.similar_panel = QWidget()
    sim_panel_layout = QVBoxLayout(widget.similar_panel)
    sim_panel_layout.setContentsMargins(0, 4, 0, 0)
    sim_panel_layout.setSpacing(3)
    widget.lbl_similar = QLabel("Similar Articles (0)")
    widget.lbl_similar.setStyleSheet(f"font-size: 11px; font-weight: bold; color: {P.INDIGO_800};")
    sim_panel_layout.addWidget(widget.lbl_similar)
    widget.similar_list = QListWidget()
    widget.similar_list.setSpacing(2)
    widget.similar_list.setStyleSheet(widget.article_list.styleSheet())
    widget.similar_list.currentRowChanged.connect(widget._on_similar_selected)
    sim_panel_layout.addWidget(widget.similar_list, stretch=1)
    widget.similar_panel.setVisible(False)
    widget.sidebar_layout.addWidget(widget.similar_panel, stretch=1)

    bottom_bar = QHBoxLayout()
    bottom_bar.setContentsMargins(0, 2, 0, 0)
    bottom_bar.setSpacing(6)

    widget.btn_random = QPushButton("Choose Random Article")
    widget.btn_random.setStyleSheet(f"""
        QPushButton {{
            background-color: {P.INFO};
            color: white;
            font-size: 9.5pt;
            font-weight: bold;
            padding: 7px 10px;
            border: none;
            border-radius: 6px;
        }}
        QPushButton:hover {{
            background-color: {hover_color(P.INFO)};
        }}
        QPushButton:pressed {{
            background-color: {hover_color(P.INFO, 0.24)};
        }}
        QPushButton:disabled {{
            background-color: {P.SLATE_300};
            color: {P.SLATE_100};
        }}
    """)
    widget.btn_random.setCursor(Qt.PointingHandCursor)
    widget.btn_random.setFixedHeight(32)
    widget.btn_random.setEnabled(False)
    widget.btn_random.clicked.connect(widget._select_random)
    bottom_bar.addWidget(widget.btn_random, stretch=1)

    widget.btn_field_settings = QPushButton("")
    widget.btn_field_settings.setIcon(make_gear_icon(P.SLATE_800, size=16))
    style_button_secondary(widget.btn_field_settings)
    widget.btn_field_settings.setFixedSize(32, 32)
    widget.btn_field_settings.setToolTip("Map incoming corpus columns to article preview fields")
    widget.btn_field_settings.setEnabled(False)
    widget.btn_field_settings.clicked.connect(widget._open_field_mapping_dialog)
    bottom_bar.addWidget(widget.btn_field_settings)

    widget.sidebar_layout.addLayout(bottom_bar)

    right_panel = QWidget()
    right_layout = QVBoxLayout(right_panel)
    right_layout.setContentsMargins(0, 0, 0, 0)
    right_layout.setSpacing(6)

    widget.article_view = QTextBrowser()
    widget.article_view.setReadOnly(True)
    widget.article_view.setOpenLinks(False)
    widget.article_view.anchorClicked.connect(widget._on_link_clicked)
    widget.article_view.setStyleSheet(
        f"QTextBrowser {{ border: 1px solid {P.SLATE_200}; border-radius: 4px;"
        f" background: {P.WHITE}; font-family: 'Segoe UI', Arial, sans-serif;"
        " font-size: 13px; padding: 8px; }"
    )
    widget.article_view.setPlaceholderText("Select an article from the list on the left.")
    register_html_resources(widget.article_view.document())
    right_layout.addWidget(widget.article_view, stretch=1)

    widget.main_h_layout.addWidget(widget.sidebar, stretch=1)
    widget.main_h_layout.addWidget(right_panel, stretch=3)

def build_article_insights_ui(widget):
    widget.resize(1300, 800)
    widget.controlArea.layout().setContentsMargins(6, 6, 6, 6)

    widget.splitter = QSplitter(Qt.Horizontal)
    widget.controlArea.layout().addWidget(widget.splitter)

    widget.left_panel = QWidget()
    widget.left_panel.setMinimumWidth(320)
    widget.left_panel.setMaximumWidth(450)
    widget.left_layout = QVBoxLayout(widget.left_panel)
    widget.left_layout.setContentsMargins(0, 0, 4, 0)
    widget.left_layout.setSpacing(8)

    search_box, search_layout = build_card("Search Articles", widget.left_panel, padding=8)
    widget.left_layout.addWidget(search_box)
    widget.search_input = QLineEdit()
    widget.search_input.setPlaceholderText("Search title, author, text...")
    widget.search_input.setText(widget.search_query)
    widget.search_input.textChanged.connect(widget._on_search_text_changed)
    search_layout.addWidget(widget.search_input)

    filter_box, _ = build_card("Annotation Filter", widget.left_panel, padding=8)
    widget.left_layout.addWidget(filter_box)
    gui.checkBox(filter_box, widget, "filter_has_ner", "Has Named Entities", callback=widget._apply_filters)
    gui.checkBox(filter_box, widget, "filter_has_sentiment", "Has Sentiment / Emotion", callback=widget._apply_filters)
    gui.checkBox(filter_box, widget, "filter_has_topics", "Has Assigned Topics", callback=widget._apply_filters)

    widget.caps_strip = QWidget()
    widget.caps_layout = QHBoxLayout(widget.caps_strip)
    widget.caps_layout.setContentsMargins(2, 2, 2, 2)
    widget.caps_layout.setSpacing(4)
    widget.left_layout.addWidget(widget.caps_strip)

    list_box, list_layout = build_card("Article List", widget.left_panel, padding=8)
    widget.left_layout.addWidget(list_box, 1)
    widget.article_table = QTableWidget()
    widget.article_table.setColumnCount(3)
    widget.article_table.setHorizontalHeaderLabels(["#", "Title", "Date"])
    widget.article_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
    widget.article_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
    widget.article_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
    widget.article_table.setSelectionBehavior(QAbstractItemView.SelectRows)
    widget.article_table.setSelectionMode(QAbstractItemView.SingleSelection)
    widget.article_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    widget.article_table.itemSelectionChanged.connect(widget._on_table_selection_changed)
    list_layout.addWidget(widget.article_table, 1)

    widget.count_label = QLabel("No corpus connected.")
    widget.count_label.setStyleSheet(f"color: {P.SLATE_500}; font-size: 11px;")
    list_layout.addWidget(widget.count_label)

    widget.splitter.addWidget(widget.left_panel)

    widget.right_panel = QWidget()
    widget.right_layout = QVBoxLayout(widget.right_panel)
    widget.right_layout.setContentsMargins(4, 0, 0, 0)
    widget.right_layout.setSpacing(4)

    widget.tabs = QTabWidget()
    style_tab_widget(widget.tabs)
    widget.tab_text = ArticleTextTab(widget)
    widget.tab_sentiment = SentimentTab(widget)
    widget.tab_topics = TopicsTab(widget)
    widget.tab_tokens = TokensTab(widget)
    widget.tab_metadata = MetadataTab(widget)

    widget.tabs.addTab(widget.tab_text, "Article & Entities")
    widget.tabs.addTab(widget.tab_sentiment, "Sentiment & Emotion")
    widget.tabs.addTab(widget.tab_topics, "Topics")
    widget.tabs.addTab(widget.tab_tokens, "Tokens & Morphology")
    widget.tabs.addTab(widget.tab_metadata, "All Metadata")

    widget.right_layout.addWidget(widget.tabs, 1)
    widget.splitter.addWidget(widget.right_panel)
    widget.splitter.setSizes([360, 940])
