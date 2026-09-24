import os
import json
from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
    QSpinBox, QSizePolicy
)
from AnyQt.QtCore import Qt, QTimer
from AnyQt.QtWebEngineWidgets import QWebEngineView
from Orange.widgets.widget import OWWidget, Input, Msg
from Orange.widgets.settings import Setting
from Orange.widgets import gui

try:
    from orangecontrib.text.corpus import Corpus
except ImportError:
    from Orange.data import Table as Corpus

from .universal_matrix.matrix_diagram import UniversalMatrixDiagram
from .universal_matrix.data_processor import (
    detect_matrix_variables,
    get_available_matrix_axes,
    compute_matrix_crosstab
)
from .universal_matrix.workers import MatrixComputeWorker

class OWUniversalMatrix(OWWidget):
    name = "Universal Co-occurrence Matrix"
    help = "widgets/universal_matrix"
    description = "Cross-tabulate interactions across topics, entities, sentiment, sources, and dates."
    icon = "icons/universal_matrix.svg"
    priority = 72
    category = "Czech Journals"

    want_main_area = False
    resizing_enabled = True

    row_axis = Setting("TOPICS")
    col_axis = Setting("POLARITY")
    metric_mode = Setting("COUNT")
    matrix_size = Setting(15)
    row_size = Setting(15)
    col_size = Setting(15)
    min_cell_count = Setting(1)

    class Warning(OWWidget.Warning):
        insufficient_data = Msg("No valid co-occurrences found for selected axes.")

    class Inputs:
        data = Input("Corpus", Corpus)

    def __init__(self):
        super().__init__()
        self.corpus = None
        self.v_info = {}
        self.available_axes = []

        self._debounce_timer = QTimer(self)
        self._debounce_timer.setSingleShot(True)
        self._debounce_timer.setInterval(250)
        self._debounce_timer.timeout.connect(self.recompute_matrix)
        self._html_loaded = False
        self._current_payload = None
        self.worker = None

        self.resize(1150, 680)
        self.controlArea.layout().setContentsMargins(8, 8, 8, 8)

        self.main_h_layout = QHBoxLayout()
        self.controlArea.layout().addLayout(self.main_h_layout)

        self.sidebar = QWidget()
        self.sidebar_layout = QVBoxLayout()
        self.sidebar_layout.setContentsMargins(0, 0, 8, 0)
        self.sidebar.setLayout(self.sidebar_layout)
        self.sidebar.setMinimumWidth(260)
        self.sidebar.setMaximumWidth(320)

        box_axes = gui.widgetBox(self.sidebar, "Matrix Dimensions")

        lbl_row = QLabel("Row Dimension (Y):")
        lbl_row.setStyleSheet("font-weight: bold; color: #1e293b; margin-top: 4px;")
        box_axes.layout().addWidget(lbl_row)

        self.combo_row = QComboBox()
        self.combo_row.setStyleSheet("padding: 5px; font-weight: bold;")
        self.combo_row.currentIndexChanged.connect(self._on_axis_changed)
        box_axes.layout().addWidget(self.combo_row)

        lbl_col = QLabel("Column Dimension (X):")
        lbl_col.setStyleSheet("font-weight: bold; color: #1e293b; margin-top: 8px;")
        box_axes.layout().addWidget(lbl_col)

        self.combo_col = QComboBox()
        self.combo_col.setStyleSheet("padding: 5px; font-weight: bold;")
        self.combo_col.currentIndexChanged.connect(self._on_axis_changed)
        box_axes.layout().addWidget(self.combo_col)

        box_metric = gui.widgetBox(self.sidebar, "Metric")

        lbl_metric = QLabel("Cell Value:")
        lbl_metric.setStyleSheet("font-size: 11px; color: #475569;")
        box_metric.layout().addWidget(lbl_metric)

        self.combo_metric = QComboBox()
        self.combo_metric.addItem("Absolute Co-occurrences", "COUNT")
        self.combo_metric.addItem("Row Normalized (%)", "ROW_NORM")
        self.combo_metric.addItem("Column Normalized (%)", "COL_NORM")
        m_idx = self.combo_metric.findData(self.metric_mode)
        if m_idx >= 0:
            self.combo_metric.setCurrentIndex(m_idx)
        self.combo_metric.currentIndexChanged.connect(self._on_params_changed)
        box_metric.layout().addWidget(self.combo_metric)

        box_limits = gui.widgetBox(self.sidebar, "Limits & Filtering")

        self.container_sym_size = QWidget()
        sym_layout = QHBoxLayout(self.container_sym_size)
        sym_layout.setContentsMargins(0, 0, 0, 0)
        lbl_size = QLabel("Matrix Size:")
        lbl_size.setStyleSheet("font-size: 11px; color: #475569;")
        self.spin_matrix_size = QSpinBox()
        self.spin_matrix_size.setRange(3, 40)
        self.spin_matrix_size.setValue(self.matrix_size)
        self.spin_matrix_size.valueChanged.connect(self._on_params_changed)
        sym_layout.addWidget(lbl_size)
        sym_layout.addWidget(self.spin_matrix_size)
        box_limits.layout().addWidget(self.container_sym_size)

        self.container_asym_size = QWidget()
        asym_layout = QVBoxLayout(self.container_asym_size)
        asym_layout.setContentsMargins(0, 0, 0, 0)
        asym_layout.setSpacing(4)

        hbox_row_size = QHBoxLayout()
        lbl_row_size = QLabel("Row Size (Y):")
        lbl_row_size.setStyleSheet("font-size: 11px; color: #475569;")
        self.spin_row_size = QSpinBox()
        self.spin_row_size.setRange(3, 40)
        self.spin_row_size.setValue(self.row_size)
        self.spin_row_size.valueChanged.connect(self._on_params_changed)
        hbox_row_size.addWidget(lbl_row_size)
        hbox_row_size.addWidget(self.spin_row_size)
        asym_layout.addLayout(hbox_row_size)

        hbox_col_size = QHBoxLayout()
        lbl_col_size = QLabel("Col Size (X):")
        lbl_col_size.setStyleSheet("font-size: 11px; color: #475569;")
        self.spin_col_size = QSpinBox()
        self.spin_col_size.setRange(3, 40)
        self.spin_col_size.setValue(self.col_size)
        self.spin_col_size.valueChanged.connect(self._on_params_changed)
        hbox_col_size.addWidget(lbl_col_size)
        hbox_col_size.addWidget(self.spin_col_size)
        asym_layout.addLayout(hbox_col_size)

        box_limits.layout().addWidget(self.container_asym_size)

        hbox_min = QHBoxLayout()
        lbl_min = QLabel("Min Cell Count:")
        lbl_min.setStyleSheet("font-size: 11px; color: #475569;")
        self.spin_min = QSpinBox()
        self.spin_min.setRange(1, 1000)
        self.spin_min.setValue(self.min_cell_count)
        self.spin_min.valueChanged.connect(self._on_params_changed)
        hbox_min.addWidget(lbl_min)
        hbox_min.addWidget(self.spin_min)
        box_limits.layout().addLayout(hbox_min)

        self._update_size_visibility()

        self.sidebar_layout.addStretch()
        self.main_h_layout.addWidget(self.sidebar)

        self.vis_area = QWidget()
        self.vis_layout = QVBoxLayout(self.vis_area)
        self.vis_layout.setContentsMargins(0, 0, 0, 0)

        template_path = os.path.join(os.path.dirname(__file__), "universal_matrix", "template.html")
        with open(template_path, "r", encoding="utf-8") as f:
            html_content = f.read()

        self.webview = QWebEngineView()
        self.webview.setHtml(html_content)
        self.webview.loadFinished.connect(self._on_load_finished)
        self.vis_layout.addWidget(self.webview)

        self.lbl_empty = QLabel("Connect a Corpus to build cross-tabulation matrix.")
        self.lbl_empty.setAlignment(Qt.AlignCenter)
        self.lbl_empty.setStyleSheet("color: #94a3b8; font-size: 14pt;")
        self.vis_layout.addWidget(self.lbl_empty)

        self.main_h_layout.addWidget(self.vis_area, stretch=1)
        self.webview.hide()

    def _stop_workers(self):
        if self.worker and self.worker.isRunning():
            self.worker.stop()
            if not self.worker.wait(500):
                self.worker.terminate()
                self.worker.wait()
            self.worker = None

    def onDeleteWidget(self):
        self._stop_workers()
        super().onDeleteWidget()

    def _update_size_visibility(self):
        is_symmetric = (self.row_axis == self.col_axis)
        self.container_sym_size.setVisible(is_symmetric)
        self.container_asym_size.setVisible(not is_symmetric)

    def _on_load_finished(self, ok):
        if ok:
            self._html_loaded = True
            if self._current_payload is not None:
                self._send_matrix_to_web(self._current_payload)

    def _pick_safe_default_axes(self, available_keys):
        if not available_keys:
            return None, None

        cardinality_rank = [
            "POLARITY",
            "EMOTION",
            "SOURCE",
            "MONTH",
            "TOPICS",
            "NER_LOC",
            "NER_ORG",
            "NER_PER",
            "NER_ALL"
        ]

        if "TOPICS" in available_keys:
            r = "TOPICS"
            other_candidates = [k for k in cardinality_rank if k in available_keys and k != "TOPICS"]
            c = other_candidates[0] if other_candidates else "TOPICS"
            return r, c

        sorted_cands = [k for k in cardinality_rank if k in available_keys]
        r = sorted_cands[0]
        c = sorted_cands[1] if len(sorted_cands) > 1 else sorted_cands[0]
        return r, c

    @Inputs.data
    def set_data(self, data):
        self.corpus = data
        self.v_info = detect_matrix_variables(self.corpus)
        self.available_axes = get_available_matrix_axes(self.v_info)

        self.combo_row.blockSignals(True)
        self.combo_col.blockSignals(True)

        self.combo_row.clear()
        self.combo_col.clear()

        for k, lbl in self.available_axes:
            self.combo_row.addItem(lbl, k)
            self.combo_col.addItem(lbl, k)

        available_keys = [k for k, _ in self.available_axes]

        if self.row_axis not in available_keys or self.col_axis not in available_keys:
            def_row, def_col = self._pick_safe_default_axes(available_keys)
            if def_row:
                self.row_axis = def_row
            if def_col:
                self.col_axis = def_col

        row_idx = self.combo_row.findData(self.row_axis)
        if row_idx >= 0:
            self.combo_row.setCurrentIndex(row_idx)
        elif self.combo_row.count() > 0:
            self.combo_row.setCurrentIndex(0)
            self.row_axis = self.combo_row.currentData()

        col_idx = self.combo_col.findData(self.col_axis)
        if col_idx >= 0:
            self.combo_col.setCurrentIndex(col_idx)
        elif self.combo_col.count() > 1:
            self.combo_col.setCurrentIndex(1)
            self.col_axis = self.combo_col.currentData()
        elif self.combo_col.count() > 0:
            self.combo_col.setCurrentIndex(0)
            self.col_axis = self.combo_col.currentData()

        self.combo_row.blockSignals(False)
        self.combo_col.blockSignals(False)

        self._update_size_visibility()
        self.recompute_matrix()

    def _on_axis_changed(self):
        self.row_axis = self.combo_row.currentData()
        self.col_axis = self.combo_col.currentData()
        self._update_size_visibility()
        self._debounce_timer.start()

    def _on_params_changed(self):
        self.metric_mode = self.combo_metric.currentData()
        self.matrix_size = self.spin_matrix_size.value()
        self.row_size = self.spin_row_size.value()
        self.col_size = self.spin_col_size.value()
        self.min_cell_count = self.spin_min.value()
        self._debounce_timer.start()

    def recompute_matrix(self):
        self._stop_workers()
        self.Warning.clear()
        if not self.corpus or len(self.corpus) == 0:
            self.webview.hide()
            self.lbl_empty.setText("Connect a Corpus to build cross-tabulation matrix.")
            self.lbl_empty.show()
            self._current_payload = None
            return

        if not self.available_axes or len(self.available_axes) < 1:
            self.webview.hide()
            self.lbl_empty.setText("No supported matrix dimensions found in corpus.")
            self.lbl_empty.show()
            self._current_payload = None
            return

        is_symmetric = (self.row_axis == self.col_axis)
        n_rows = self.matrix_size if is_symmetric else self.row_size
        n_cols = self.matrix_size if is_symmetric else self.col_size

        self.worker = MatrixComputeWorker(
            self.corpus,
            self.v_info,
            self.row_axis,
            self.col_axis,
            self.metric_mode,
            n_rows,
            n_cols,
            self.min_cell_count,
            filter_empty=True
        )
        self.worker.finished.connect(self._on_matrix_computed)
        self.worker.start()

    def _on_matrix_computed(self, result):
        rows_meta, cols_meta, matrix, raw_counts = result
        if not rows_meta or not cols_meta:
            self.Warning.insufficient_data()
            self.webview.hide()
            self.lbl_empty.setText("No co-occurrences found for selected dimensions.")
            self.lbl_empty.show()
            self._current_payload = None
            return

        flat = [v for r in matrix for v in r if v is not None]
        max_val = max(flat) if flat else 1.0
        if max_val <= 0:
            max_val = 1.0

        payload = {
            "rows": rows_meta,
            "cols": cols_meta,
            "matrix": matrix,
            "raw_counts": raw_counts,
            "metric_mode": self.metric_mode,
            "max_val": max_val
        }
        self._current_payload = payload

        self.lbl_empty.hide()
        self.webview.show()
        if self._html_loaded:
            self._send_matrix_to_web(payload)

    def _send_matrix_to_web(self, payload):
        json_data = json.dumps(payload)
        js_code = f"window.updateMatrix({json_data});"
        self.webview.page().runJavaScript(js_code)
