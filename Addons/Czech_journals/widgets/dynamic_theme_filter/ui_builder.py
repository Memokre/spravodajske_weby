from AnyQt.QtCore import Qt
from AnyQt.QtWidgets import (
    QHBoxLayout, QLabel, QPushButton,
    QCheckBox, QLineEdit, QTableWidget, QDoubleSpinBox,
    QAbstractItemView, QHeaderView
)
from Orange.widgets import gui

from .core import STATUS_ORDER
from Addons.Czech_journals.widgets.common.style import P, build_card, style_button_secondary


def build_dynamic_theme_filter_ui(widget):
    widget.resize(760, 680)
    if widget.controlArea.layout() is not None:
        widget.controlArea.layout().setContentsMargins(8, 8, 8, 8)

    box_mode, mode_layout = build_card("Filtering Mode", widget.controlArea, padding=8)
    widget.controlArea.layout().addWidget(box_mode)
    status_row = QHBoxLayout()
    widget.status_checks = {}
    for st in STATUS_ORDER:
        chk = QCheckBox(st.capitalize())
        chk.setChecked(st in widget.selected_statuses)
        chk.stateChanged.connect(widget.on_status_check_changed)
        widget.status_checks[st] = chk
        status_row.addWidget(chk)
    status_row.addStretch(1)
    status_row.addWidget(QLabel("Min Novelty:"))
    widget.spin_min_novelty = QDoubleSpinBox()
    widget.spin_min_novelty.setRange(0.0, 1.0)
    widget.spin_min_novelty.setSingleStep(0.05)
    widget.spin_min_novelty.setDecimals(2)
    widget.spin_min_novelty.setValue(widget.min_novelty)
    widget.spin_min_novelty.valueChanged.connect(widget.on_min_novelty_changed)
    status_row.addWidget(widget.spin_min_novelty)
    mode_layout.addLayout(status_row)

    box_themes, themes_layout = build_card("Themes", widget.controlArea, padding=8)
    widget.controlArea.layout().addWidget(box_themes)

    toolbar = QHBoxLayout()
    widget.search_input = QLineEdit()
    widget.search_input.setPlaceholderText("Search themes...")
    widget.search_input.textChanged.connect(widget.filter_visible_themes)
    toolbar.addWidget(widget.search_input)

    widget.btn_all = QPushButton("ALL")
    style_button_secondary(widget.btn_all)
    widget.btn_all.clicked.connect(widget.select_all_themes)
    widget.btn_none = QPushButton("NONE")
    style_button_secondary(widget.btn_none)
    widget.btn_none.clicked.connect(widget.deselect_all_themes)
    toolbar.addWidget(widget.btn_all)
    toolbar.addWidget(widget.btn_none)
    themes_layout.addLayout(toolbar)

    widget.themes_table = QTableWidget(0, 6)
    widget.themes_table.setHorizontalHeaderLabels(["", "Theme", "Status", "Articles", "Sources", "Novelty"])
    widget.themes_table.setSelectionBehavior(QAbstractItemView.SelectRows)
    widget.themes_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    widget.themes_table.setAlternatingRowColors(True)
    widget.themes_table.setSortingEnabled(True)
    widget.themes_table.verticalHeader().setVisible(False)
    header = widget.themes_table.horizontalHeader()
    header.setSectionResizeMode(0, QHeaderView.Fixed)
    widget.themes_table.setColumnWidth(0, 28)
    header.setSectionResizeMode(1, QHeaderView.Stretch)
    for col, width in ((2, 105), (3, 70), (4, 70), (5, 75)):
        header.setSectionResizeMode(col, QHeaderView.Interactive)
        widget.themes_table.setColumnWidth(col, width)
    widget.themes_table.itemChanged.connect(widget.on_theme_item_changed)
    themes_layout.addWidget(widget.themes_table)

    widget.lbl_summary = QLabel("No corpus connected.")
    widget.lbl_summary.setStyleSheet(f"color: {P.SLATE_500}; font-size: 11px; padding: 2px 2px;")
    themes_layout.addWidget(widget.lbl_summary)

    widget.controlArea.layout().addStretch()
    widget.btn_apply = widget.build_action_button("Apply Filter")
    widget.btn_apply.clicked.connect(widget.apply_filter)
    widget.controlArea.layout().addWidget(widget.btn_apply)
