from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QTableView, QAbstractItemView, QLineEdit, QListWidget, QComboBox
)
from Orange.widgets import gui
from Addons.Czech_journals.widgets.common.style import build_card, style_combo, style_button_secondary
from Addons.Czech_journals.widgets.corpus_attribute_extractor.models import FastTablePreviewModel


LIST_QSS = """
    QListWidget { border: 1px solid palette(mid); border-radius: 4px; background: palette(base); }
    QListWidget::item { border-bottom: 1px solid palette(midlight); }
"""

PREVIEW_TABLE_QSS = """
    QTableView { border: 1px solid palette(mid); border-radius: 6px; background-color: palette(base); gridline-color: palette(midlight); font-size: 11px; }
    QHeaderView::section { background-color: palette(button); color: palette(button-text); font-weight: bold; border: 1px solid palette(mid); padding: 5px; font-size: 11px; }
"""


def build_attribute_extractor_ui(widget):
    widget.resize(1140, 680)
    widget.controlArea.layout().setContentsMargins(6, 6, 6, 6)

    widget.main_h_layout = QHBoxLayout()
    widget.controlArea.layout().addLayout(widget.main_h_layout)

    widget.sidebar = QWidget()
    widget.sidebar.setFixedWidth(295)
    widget.sidebar_layout = QVBoxLayout()
    widget.sidebar_layout.setContentsMargins(0, 0, 6, 0)
    widget.sidebar_layout.setSpacing(6)
    widget.sidebar.setLayout(widget.sidebar_layout)

    box_target, target_layout = build_card("Target Content", widget.sidebar)
    widget.sidebar_layout.addWidget(box_target)
    widget.target_list_widget = QListWidget()
    widget.target_list_widget.setMinimumHeight(120)
    widget.target_list_widget.setSpacing(1)
    widget.target_list_widget.setStyleSheet(LIST_QSS)
    widget.target_list_widget.itemClicked.connect(widget._on_target_item_clicked)
    target_layout.addWidget(widget.target_list_widget, 1)
    widget._render_target_list()

    box_mode, _ = build_card("Output Granularity", widget.sidebar)
    widget.sidebar_layout.addWidget(box_mode)
    cb_gran = gui.comboBox(
        box_mode,
        widget,
        "granularity_mode",
        items=[
            "Expanded Mentions (1 row per occurrence)",
            "Aggregated Catalog (Unique items)",
            "Wide Document Table (1 row per article)",
        ],
        callback=widget._on_mode_changed,
    )
    style_combo(cb_gran)

    box_index, index_layout = build_card("Primary Index", widget.sidebar)
    widget.sidebar_layout.addWidget(box_index)
    widget.cb_index_key = QComboBox()
    widget.cb_index_key.addItem("Auto / URL")
    style_combo(widget.cb_index_key)
    widget.cb_index_key.currentTextChanged.connect(widget._on_index_key_changed)
    index_layout.addWidget(widget.cb_index_key)

    box_columns, cols_layout = build_card("Exportable Attributes", widget.sidebar)
    widget.sidebar_layout.addWidget(box_columns)

    filter_row = QHBoxLayout()
    widget.txt_col_search = QLineEdit()
    widget.txt_col_search.setPlaceholderText("Filter attributes...")
    widget.txt_col_search.setStyleSheet("padding: 3px 6px; font-size: 11px; border: 1px solid palette(mid); border-radius: 4px;")
    widget.txt_col_search.textChanged.connect(widget._on_col_search_changed)
    filter_row.addWidget(widget.txt_col_search, 1)

    btn_select_all = QPushButton("All")
    style_button_secondary(btn_select_all)
    btn_select_all.clicked.connect(widget._select_all_columns)
    filter_row.addWidget(btn_select_all)

    btn_clear_all = QPushButton("Clear")
    style_button_secondary(btn_clear_all)
    btn_clear_all.clicked.connect(widget._clear_all_columns)
    filter_row.addWidget(btn_clear_all)
    cols_layout.addLayout(filter_row)

    widget.col_list_widget = QListWidget()
    widget.col_list_widget.setMinimumHeight(140)
    widget.col_list_widget.setSpacing(1)
    widget.col_list_widget.setStyleSheet(LIST_QSS)
    widget.col_list_widget.itemClicked.connect(widget._on_col_item_clicked)
    cols_layout.addWidget(widget.col_list_widget, 1)

    widget.sidebar_layout.setStretchFactor(box_target, 1)
    widget.sidebar_layout.setStretchFactor(box_columns, 1)

    widget.apply_btn = widget.build_action_button("Extract Attributes")
    widget.apply_btn.clicked.connect(widget.commit)
    widget.sidebar_layout.addWidget(widget.apply_btn)

    widget._set_applied()
    widget.main_h_layout.addWidget(widget.sidebar, 0)

    widget.right_container = QWidget()
    widget.right_layout = QVBoxLayout()
    widget.right_layout.setContentsMargins(0, 0, 0, 0)
    widget.right_container.setLayout(widget.right_layout)

    box_preview, preview_layout = build_card("Data Preview (Top 15 Rows)", widget.right_container)
    widget.right_layout.addWidget(box_preview, 1)
    widget.preview_model = FastTablePreviewModel()
    widget.preview_table = QTableView()
    widget.preview_table.setModel(widget.preview_model)
    widget.preview_table.setAlternatingRowColors(True)
    widget.preview_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    widget.preview_table.setSelectionBehavior(QAbstractItemView.SelectRows)
    widget.preview_table.horizontalHeader().setStretchLastSection(True)
    widget.preview_table.horizontalHeader().setDefaultSectionSize(120)
    widget.preview_table.setStyleSheet(PREVIEW_TABLE_QSS)
    preview_layout.addWidget(widget.preview_table, 1)

    widget.main_h_layout.addWidget(widget.right_container, 1)
