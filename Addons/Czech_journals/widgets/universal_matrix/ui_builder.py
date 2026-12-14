import os
from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QSpinBox
)
from AnyQt.QtCore import Qt
from AnyQt.QtWebEngineWidgets import QWebEngineView
from Orange.widgets import gui
from Addons.Czech_journals.widgets.common.web_utils import BridgeWebPage
from Addons.Czech_journals.widgets.common.style import P


def build_matrix_ui(widget):
    widget.resize(1150, 680)
    widget.controlArea.layout().setContentsMargins(8, 8, 8, 8)

    widget.main_h_layout = QHBoxLayout()
    widget.controlArea.layout().addLayout(widget.main_h_layout)

    widget.sidebar = QWidget()
    widget.sidebar_layout = QVBoxLayout()
    widget.sidebar_layout.setContentsMargins(0, 0, 8, 0)
    widget.sidebar.setLayout(widget.sidebar_layout)
    widget.sidebar.setMinimumWidth(260)
    widget.sidebar.setMaximumWidth(320)

    box_axes = gui.widgetBox(widget.sidebar, "Matrix Dimensions")

    lbl_row = QLabel("Row Dimension (Y):")
    lbl_row.setStyleSheet(f"font-weight: bold; color: {P.SLATE_800}; margin-top: 4px;")
    box_axes.layout().addWidget(lbl_row)

    widget.combo_row = QComboBox()
    widget.combo_row.setStyleSheet("padding: 5px; font-weight: bold;")
    widget.combo_row.currentIndexChanged.connect(widget._on_axis_changed)
    box_axes.layout().addWidget(widget.combo_row)

    lbl_col = QLabel("Column Dimension (X):")
    lbl_col.setStyleSheet(f"font-weight: bold; color: {P.SLATE_800}; margin-top: 8px;")
    box_axes.layout().addWidget(lbl_col)

    widget.combo_col = QComboBox()
    widget.combo_col.setStyleSheet("padding: 5px; font-weight: bold;")
    widget.combo_col.currentIndexChanged.connect(widget._on_axis_changed)
    box_axes.layout().addWidget(widget.combo_col)

    box_metric = gui.widgetBox(widget.sidebar, "Metric")

    lbl_metric = QLabel("Cell Value:")
    lbl_metric.setStyleSheet(f"font-size: 11px; color: {P.SLATE_500};")
    box_metric.layout().addWidget(lbl_metric)

    widget.combo_metric = QComboBox()
    widget.combo_metric.addItem("Absolute Co-occurrences", "COUNT")
    widget.combo_metric.addItem("Row Normalized (%)", "ROW_NORM")
    widget.combo_metric.addItem("Column Normalized (%)", "COL_NORM")
    m_idx = widget.combo_metric.findData(widget.metric_mode)
    if m_idx >= 0:
        widget.combo_metric.setCurrentIndex(m_idx)
    widget.combo_metric.currentIndexChanged.connect(widget._on_params_changed)
    box_metric.layout().addWidget(widget.combo_metric)

    box_limits = gui.widgetBox(widget.sidebar, "Limits & Filtering")

    widget.container_sym_size = QWidget()
    sym_layout = QHBoxLayout(widget.container_sym_size)
    sym_layout.setContentsMargins(0, 0, 0, 0)
    lbl_size = QLabel("Matrix Size:")
    lbl_size.setStyleSheet(f"font-size: 11px; color: {P.SLATE_500};")
    widget.spin_matrix_size = QSpinBox()
    widget.spin_matrix_size.setRange(3, 10000)
    widget.spin_matrix_size.setValue(widget.matrix_size)
    widget.spin_matrix_size.valueChanged.connect(widget._on_params_changed)
    widget.spin_matrix_size.editingFinished.connect(widget._clamp_spin_sizes)
    sym_layout.addWidget(lbl_size)
    sym_layout.addWidget(widget.spin_matrix_size)
    box_limits.layout().addWidget(widget.container_sym_size)

    widget.container_asym_size = QWidget()
    asym_layout = QVBoxLayout(widget.container_asym_size)
    asym_layout.setContentsMargins(0, 0, 0, 0)
    asym_layout.setSpacing(4)

    hbox_row_size = QHBoxLayout()
    lbl_row_size = QLabel("Row Size (Y):")
    lbl_row_size.setStyleSheet(f"font-size: 11px; color: {P.SLATE_500};")
    widget.spin_row_size = QSpinBox()
    widget.spin_row_size.setRange(3, 10000)
    widget.spin_row_size.setValue(widget.row_size)
    widget.spin_row_size.valueChanged.connect(widget._on_params_changed)
    widget.spin_row_size.editingFinished.connect(widget._clamp_spin_sizes)
    hbox_row_size.addWidget(lbl_row_size)
    hbox_row_size.addWidget(widget.spin_row_size)
    asym_layout.addLayout(hbox_row_size)

    hbox_col_size = QHBoxLayout()
    lbl_col_size = QLabel("Col Size (X):")
    lbl_col_size.setStyleSheet(f"font-size: 11px; color: {P.SLATE_500};")
    widget.spin_col_size = QSpinBox()
    widget.spin_col_size.setRange(3, 10000)
    widget.spin_col_size.setValue(widget.col_size)
    widget.spin_col_size.valueChanged.connect(widget._on_params_changed)
    widget.spin_col_size.editingFinished.connect(widget._clamp_spin_sizes)
    hbox_col_size.addWidget(lbl_col_size)
    hbox_col_size.addWidget(widget.spin_col_size)
    asym_layout.addLayout(hbox_col_size)

    box_limits.layout().addWidget(widget.container_asym_size)

    hbox_min = QHBoxLayout()
    lbl_min = QLabel("Min Cell Count:")
    lbl_min.setStyleSheet(f"font-size: 11px; color: {P.SLATE_500};")
    widget.spin_min = QSpinBox()
    widget.spin_min.setRange(1, 1000)
    widget.spin_min.setValue(widget.min_cell_count)
    widget.spin_min.valueChanged.connect(widget._on_params_changed)
    hbox_min.addWidget(lbl_min)
    hbox_min.addWidget(widget.spin_min)
    box_limits.layout().addLayout(hbox_min)

    widget._update_size_visibility()

    widget.sidebar_layout.addStretch()
    widget.main_h_layout.addWidget(widget.sidebar)

    widget.vis_area = QWidget()
    widget.vis_layout = QVBoxLayout(widget.vis_area)
    widget.vis_layout.setContentsMargins(0, 0, 0, 0)

    template_path = os.path.join(os.path.dirname(__file__), "template.html")
    with open(template_path, "r", encoding="utf-8") as f:
        html_content = f.read()

    widget.webview = QWebEngineView()
    widget._page = BridgeWebPage(widget.webview, on_bridge_url=widget._handle_bridge_url)
    widget.webview.setPage(widget._page)
    widget.webview.setHtml(html_content)
    widget.webview.loadFinished.connect(widget._on_load_finished)
    widget.vis_layout.addWidget(widget.webview)

    widget.lbl_empty = QLabel("Connect a Corpus to build cross-tabulation matrix.")
    widget.lbl_empty.setAlignment(Qt.AlignCenter)
    widget.lbl_empty.setStyleSheet(f"color: {P.SLATE_300}; font-size: 14pt;")
    widget.vis_layout.addWidget(widget.lbl_empty)

    widget.main_h_layout.addWidget(widget.vis_area, stretch=1)
    widget.webview.hide()
