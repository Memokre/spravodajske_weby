import os
from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QSpinBox
)
from AnyQt.QtCore import Qt
from AnyQt.QtWebEngineWidgets import QWebEngineView
from Orange.widgets import gui
from Addons.Czech_journals.widgets.common.web_utils import BridgeWebPage
from Addons.Czech_journals.widgets.common.style import P, build_card, style_combo


def build_matrix_ui(widget):
    widget.resize(1150, 680)
    widget.controlArea.layout().setContentsMargins(8, 8, 8, 8)

    widget.main_h_layout = QHBoxLayout()
    widget.controlArea.layout().addLayout(widget.main_h_layout)

    widget.sidebar = QWidget()
    widget.sidebar_layout = QVBoxLayout()
    widget.sidebar_layout.setContentsMargins(0, 0, 8, 0)
    widget.sidebar.setLayout(widget.sidebar_layout)
    widget.sidebar.setMinimumWidth(275)
    widget.sidebar.setMaximumWidth(305)

    box_row, row_layout = build_card("Row Projection (Y)", widget.sidebar)
    widget.sidebar_layout.addWidget(box_row)

    widget.combo_row = QComboBox()
    style_combo(widget.combo_row)
    widget.combo_row.currentIndexChanged.connect(widget._on_axis_changed)
    row_layout.addWidget(widget.combo_row)

    widget.row_custom_widget = QWidget()
    row_custom_lay = QHBoxLayout(widget.row_custom_widget)
    row_custom_lay.setContentsMargins(0, 2, 0, 0)
    row_custom_lay.addWidget(QLabel("Column:"))
    widget.combo_row_custom = QComboBox()
    style_combo(widget.combo_row_custom)
    widget.combo_row_custom.currentIndexChanged.connect(widget._on_custom_axis_changed)
    row_custom_lay.addWidget(widget.combo_row_custom, 1)
    widget.row_custom_widget.hide()
    row_layout.addWidget(widget.row_custom_widget)

    widget.container_row_size = QWidget()
    hbox_row_size = QHBoxLayout(widget.container_row_size)
    hbox_row_size.setContentsMargins(0, 2, 0, 0)
    lbl_row_size = QLabel("Size (Y):")
    lbl_row_size.setStyleSheet(f"font-size: 11px; color: {P.SLATE_500};")
    widget.spin_row_size = QSpinBox()
    widget.spin_row_size.setRange(3, 10000)
    widget.spin_row_size.setValue(widget.row_size)
    widget.spin_row_size.valueChanged.connect(widget._on_params_changed)
    widget.spin_row_size.editingFinished.connect(widget._clamp_spin_sizes)
    hbox_row_size.addWidget(lbl_row_size)
    hbox_row_size.addWidget(widget.spin_row_size, 1)
    row_layout.addWidget(widget.container_row_size)

    hbox_row_sort = QHBoxLayout()
    lbl_row_sort = QLabel("Sort:")
    lbl_row_sort.setStyleSheet(f"font-size: 11px; color: {P.SLATE_500};")
    widget.combo_row_sort = QComboBox()
    style_combo(widget.combo_row_sort)
    widget.combo_row_sort.currentIndexChanged.connect(widget._on_sort_changed)
    hbox_row_sort.addWidget(lbl_row_sort)
    hbox_row_sort.addWidget(widget.combo_row_sort, 1)
    row_layout.addLayout(hbox_row_sort)

    box_col, col_layout = build_card("Column Projection (X)", widget.sidebar)
    widget.sidebar_layout.addWidget(box_col)

    widget.combo_col = QComboBox()
    style_combo(widget.combo_col)
    widget.combo_col.currentIndexChanged.connect(widget._on_axis_changed)
    col_layout.addWidget(widget.combo_col)

    widget.col_custom_widget = QWidget()
    col_custom_lay = QHBoxLayout(widget.col_custom_widget)
    col_custom_lay.setContentsMargins(0, 2, 0, 0)
    col_custom_lay.addWidget(QLabel("Column:"))
    widget.combo_col_custom = QComboBox()
    style_combo(widget.combo_col_custom)
    widget.combo_col_custom.currentIndexChanged.connect(widget._on_custom_axis_changed)
    col_custom_lay.addWidget(widget.combo_col_custom, 1)
    widget.col_custom_widget.hide()
    col_layout.addWidget(widget.col_custom_widget)

    widget.container_col_size = QWidget()
    hbox_col_size = QHBoxLayout(widget.container_col_size)
    hbox_col_size.setContentsMargins(0, 2, 0, 0)
    lbl_col_size = QLabel("Size (X):")
    lbl_col_size.setStyleSheet(f"font-size: 11px; color: {P.SLATE_500};")
    widget.spin_col_size = QSpinBox()
    widget.spin_col_size.setRange(3, 10000)
    widget.spin_col_size.setValue(widget.col_size)
    widget.spin_col_size.valueChanged.connect(widget._on_params_changed)
    widget.spin_col_size.editingFinished.connect(widget._clamp_spin_sizes)
    hbox_col_size.addWidget(lbl_col_size)
    hbox_col_size.addWidget(widget.spin_col_size, 1)
    col_layout.addWidget(widget.container_col_size)

    hbox_col_sort = QHBoxLayout()
    lbl_col_sort = QLabel("Sort:")
    lbl_col_sort.setStyleSheet(f"font-size: 11px; color: {P.SLATE_500};")
    widget.combo_col_sort = QComboBox()
    style_combo(widget.combo_col_sort)
    widget.combo_col_sort.currentIndexChanged.connect(widget._on_sort_changed)
    hbox_col_sort.addWidget(lbl_col_sort)
    hbox_col_sort.addWidget(widget.combo_col_sort, 1)
    col_layout.addLayout(hbox_col_sort)

    box_metric, metric_layout = build_card("Metric & Filtering", widget.sidebar)
    widget.sidebar_layout.addWidget(box_metric)

    lbl_metric = QLabel("Cell Value:")
    lbl_metric.setStyleSheet(f"font-size: 11px; color: {P.SLATE_500};")
    metric_layout.addWidget(lbl_metric)

    widget.combo_metric = QComboBox()
    widget.combo_metric.addItem("Absolute Co-occurrences", "COUNT")
    widget.combo_metric.addItem("Row Normalized (%)", "ROW_NORM")
    widget.combo_metric.addItem("Column Normalized (%)", "COL_NORM")
    style_combo(widget.combo_metric)
    m_idx = widget.combo_metric.findData(widget.metric_mode)
    if m_idx >= 0:
        widget.combo_metric.setCurrentIndex(m_idx)
    widget.combo_metric.currentIndexChanged.connect(widget._on_params_changed)
    metric_layout.addWidget(widget.combo_metric)

    widget.container_sym_size = QWidget()
    sym_layout = QHBoxLayout(widget.container_sym_size)
    sym_layout.setContentsMargins(0, 2, 0, 0)
    lbl_size = QLabel("Matrix Size:")
    lbl_size.setStyleSheet(f"font-size: 11px; color: {P.SLATE_500};")
    widget.spin_matrix_size = QSpinBox()
    widget.spin_matrix_size.setRange(3, 10000)
    widget.spin_matrix_size.setValue(widget.matrix_size)
    widget.spin_matrix_size.valueChanged.connect(widget._on_params_changed)
    widget.spin_matrix_size.editingFinished.connect(widget._clamp_spin_sizes)
    sym_layout.addWidget(lbl_size)
    sym_layout.addWidget(widget.spin_matrix_size, 1)
    metric_layout.addWidget(widget.container_sym_size)

    widget.container_asym_size = widget.container_row_size

    hbox_min = QHBoxLayout()
    lbl_min = QLabel("Min Cell Count:")
    lbl_min.setStyleSheet(f"font-size: 11px; color: {P.SLATE_500};")
    widget.spin_min = QSpinBox()
    widget.spin_min.setRange(1, 1000)
    widget.spin_min.setValue(widget.min_cell_count)
    widget.spin_min.valueChanged.connect(widget._on_params_changed)
    hbox_min.addWidget(lbl_min)
    hbox_min.addWidget(widget.spin_min, 1)
    metric_layout.addLayout(hbox_min)

    widget._update_size_visibility()

    widget.btn_apply = widget.build_action_button("Recalculate")
    widget.btn_apply.clicked.connect(widget._on_apply_clicked)
    widget.sidebar_layout.addWidget(widget.btn_apply)

    widget.sidebar_layout.addStretch()
    widget.main_h_layout.addWidget(widget.sidebar)

    widget.vis_area = QWidget()
    widget.vis_layout = QVBoxLayout(widget.vis_area)
    widget.vis_layout.setContentsMargins(0, 0, 0, 0)

    template_path = os.path.join(os.path.dirname(__file__), "template.html")
    if os.path.exists(template_path):
        with open(template_path, "r", encoding="utf-8") as f:
            html_content = f.read()
    else:
        html_content = "<html><body><p>Template missing: template.html</p></body></html>"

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
