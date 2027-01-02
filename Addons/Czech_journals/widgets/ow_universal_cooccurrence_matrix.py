import os
import json
import urllib.parse
import numpy as np
from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
    QSpinBox, QSizePolicy
)
from AnyQt.QtCore import Qt, QTimer
try:
    from AnyQt.QtWebEngineWidgets import QWebEngineView
except ImportError:
    QWebEngineView = None
from Addons.Czech_journals.widgets.core_ui import CzechJournalsWidgetBase
from Orange.widgets.widget import OWWidget, Input, Output, Msg
from Orange.widgets.settings import Setting
from Orange.widgets import gui
from Orange.data import Table, Domain, ContinuousVariable, StringVariable

from Addons.Czech_journals.utils.signals import Corpus, table_to_corpus

from Addons.Czech_journals.utils.funcs import mark_workflow_unsaved
from .universal_cooccurrence_matrix.matrix_diagram import UniversalMatrixDiagram
from .universal_cooccurrence_matrix.data_processor import (
    detect_matrix_variables,
    get_available_matrix_axes,
    compute_matrix_crosstab,
    count_axis_distinct_values,
)
from .universal_cooccurrence_matrix.workers import MatrixComputeWorker
from .universal_cooccurrence_matrix.ui_builder import build_matrix_ui


class OWUniversalCooccurrenceMatrix(CzechJournalsWidgetBase):
    name = "Universal Co-occurrence Matrix"
    help = "widgets/universal_cooccurrence_matrix"
    description = "Cross-tabulate interactions across topics, entities, sentiment, sources, and dates."
    icon = "icons/universal_cooccurrence_matrix.svg"
    priority = 72
    category = "Czech Journals"

    want_main_area = False
    resizing_enabled = True

    row_axis = Setting("TOPICS", schema_only=True)
    col_axis = Setting("POLARITY", schema_only=True)
    row_custom_col = Setting("", schema_only=True)
    col_custom_col = Setting("", schema_only=True)
    row_sort_mode = Setting("DEFAULT", schema_only=True)
    col_sort_mode = Setting("DEFAULT", schema_only=True)
    metric_mode = Setting("COUNT", schema_only=True)
    matrix_size = Setting(15, schema_only=True)
    row_size = Setting(15, schema_only=True)
    col_size = Setting(15, schema_only=True)
    min_cell_count = Setting(1, schema_only=True)
    selected_by_axes = Setting({}, schema_only=True)

    class Warning(CzechJournalsWidgetBase.Warning):
        insufficient_data = Msg("No valid co-occurrences found for selected axes.")

    class Error(CzechJournalsWidgetBase.Error):
        processing_error = Msg("Matrix computation failed: {}")

    corpus_requirements = {}

    class Inputs:
        data = Input("Data (Corpus / Table)", Table, replaces=["Corpus", "Table"])

    class Outputs:
        selected_corpus = Output("Selected Corpus", Corpus, default=True)
        matrix_table = Output("Matrix Table", Table)

    def __init__(self):
        super().__init__()
        self.corpus = None
        self.v_info = {}
        self.available_axes = []
        self._cell_articles = {}
        self._selected_cells = []
        self._row_max = 10000
        self._col_max = 10000

        self._debounce_timer = QTimer(self)
        self._debounce_timer.setSingleShot(True)
        self._debounce_timer.setInterval(250)
        self._debounce_timer.timeout.connect(self.recompute_matrix)
        self._html_loaded = False
        self._current_payload = None
        self.worker = None

        build_matrix_ui(self)
        self._set_applied()

    def _set_apply_pending(self):
        self.set_action_pending(self.btn_apply, "Recalculate", font_size=12)

    def _set_applied(self):
        self.set_action_applied(self.btn_apply, "Applied", font_size=12)

    def _set_recalculating(self):
        self.set_action_applied(self.btn_apply, "Recalculating...", font_size=12)

    def _on_apply_clicked(self):
        if self.corpus is None or len(self.corpus) == 0:
            return
        self.recompute_matrix()

    def _stop_workers(self):
        self.stop_worker("worker")

    def _update_size_visibility(self):
        is_symmetric = (self.row_axis == self.col_axis)
        self.container_sym_size.setVisible(is_symmetric)
        self.container_asym_size.setVisible(not is_symmetric)
        if hasattr(self, "container_col_size"):
            self.container_col_size.setVisible(not is_symmetric)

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
        if not sorted_cands:
            sorted_cands = list(available_keys)
        r = sorted_cands[0]
        c = sorted_cands[1] if len(sorted_cands) > 1 else sorted_cands[0]
        return r, c

    @Inputs.data
    def set_data(self, data):
        if data is not None and not isinstance(data, Corpus):
            data = table_to_corpus(data)
        self.corpus = data
        if not self.validate_corpus():
            self.available_axes = []
            self.webview.hide()
            self.lbl_empty.setText("Connect a Corpus or Table to build cross-tabulation matrix.")
            self.lbl_empty.show()
            self._current_payload = None
            self._clear_outputs()
            self._set_applied()
            return
        self.v_info = detect_matrix_variables(self.corpus)
        self.available_axes = get_available_matrix_axes(self.v_info, self.corpus)

        existing_col_keys = {k[5:] for k, _ in self.available_axes if k.startswith("COL::")}
        all_vars = list(self.corpus.domain.variables) + list(self.corpus.domain.metas)
        custom_cols = [v.name for v in all_vars if v.name not in existing_col_keys]

        for combo_c, attr_name in ((self.combo_row_custom, "row_custom_col"), (self.combo_col_custom, "col_custom_col")):
            combo_c.blockSignals(True)
            combo_c.clear()
            sel_i = 0
            cur_val = getattr(self, attr_name, "")
            for i, col_name in enumerate(custom_cols):
                combo_c.addItem(col_name, col_name)
                if col_name == cur_val:
                    sel_i = i
            if custom_cols:
                combo_c.setCurrentIndex(sel_i)
                setattr(self, attr_name, custom_cols[sel_i])
            else:
                setattr(self, attr_name, "")
            combo_c.blockSignals(False)

        axis_entries = list(self.available_axes)
        if custom_cols:
            axis_entries.append(("OTHER_CUSTOM", "Other (Custom Column)"))

        self.combo_row.blockSignals(True)
        self.combo_col.blockSignals(True)

        self.combo_row.clear()
        self.combo_col.clear()

        for k, lbl in axis_entries:
            self.combo_row.addItem(lbl, k)
            self.combo_col.addItem(lbl, k)

        available_keys = [k for k, _ in axis_entries]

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

        self._update_custom_axis_visibility()
        self._update_size_visibility()
        self._update_spin_caps()
        self.recompute_matrix()

    def _effective_axis(self, axis, custom_col):
        if axis == "OTHER_CUSTOM" and custom_col:
            return f"COL::{custom_col}"
        return axis

    def _update_custom_axis_visibility(self):
        if hasattr(self, "row_custom_widget"):
            self.row_custom_widget.setVisible(self.row_axis == "OTHER_CUSTOM")
        if hasattr(self, "col_custom_widget"):
            self.col_custom_widget.setVisible(self.col_axis == "OTHER_CUSTOM")

    def _on_custom_axis_changed(self):
        self.row_custom_col = self.combo_row_custom.currentData() or ""
        self.col_custom_col = self.combo_col_custom.currentData() or ""
        mark_workflow_unsaved(self)
        self._update_spin_caps()
        self._set_apply_pending()

    def _update_spin_caps(self):
        eff_row = self._effective_axis(self.row_axis, self.row_custom_col)
        eff_col = self._effective_axis(self.col_axis, self.col_custom_col)
        row_max = count_axis_distinct_values(self.corpus, eff_row, self.v_info)
        col_max = count_axis_distinct_values(self.corpus, eff_col, self.v_info)
        self._row_max = max(3, int(row_max))
        self._col_max = max(3, int(col_max))
        self.spin_row_size.blockSignals(True)
        self.spin_col_size.blockSignals(True)
        self.spin_matrix_size.blockSignals(True)
        self.spin_row_size.setMaximum(max(10000, self._row_max))
        self.spin_col_size.setMaximum(max(10000, self._col_max))
        self.spin_matrix_size.setMaximum(max(10000, self._row_max))
        self.spin_row_size.blockSignals(False)
        self.spin_col_size.blockSignals(False)
        self.spin_matrix_size.blockSignals(False)
        self._clamp_spin_sizes()

    def _clamp_spin_sizes(self):
        self.spin_row_size.blockSignals(True)
        self.spin_col_size.blockSignals(True)
        self.spin_matrix_size.blockSignals(True)
        if self.spin_row_size.value() > self._row_max:
            self.spin_row_size.setValue(self._row_max)
        if self.spin_col_size.value() > self._col_max:
            self.spin_col_size.setValue(self._col_max)
        if self.spin_matrix_size.value() > self._row_max:
            self.spin_matrix_size.setValue(self._row_max)
        self.row_size = self.spin_row_size.value()
        self.col_size = self.spin_col_size.value()
        self.matrix_size = self.spin_matrix_size.value()
        self.spin_row_size.blockSignals(False)
        self.spin_col_size.blockSignals(False)
        self.spin_matrix_size.blockSignals(False)

    def _on_axis_changed(self):
        self.row_axis = self.combo_row.currentData()
        self.col_axis = self.combo_col.currentData()
        self._update_custom_axis_visibility()
        self._update_size_visibility()
        self._update_spin_caps()
        mark_workflow_unsaved(self)
        self._set_apply_pending()

    def _on_params_changed(self):
        self.metric_mode = self.combo_metric.currentData()
        self.matrix_size = self.spin_matrix_size.value()
        self.row_size = self.spin_row_size.value()
        self.col_size = self.spin_col_size.value()
        self.min_cell_count = self.spin_min.value()
        mark_workflow_unsaved(self)
        self._set_apply_pending()

    def recompute_matrix(self):
        self._stop_workers()
        self._clamp_spin_sizes()
        self.Warning.insufficient_data.clear()
        self.Error.processing_error.clear()
        self.Error.worker_failed.clear()
        if not self.validate_corpus():
            self.webview.hide()
            self.lbl_empty.setText("Connect a Corpus to build cross-tabulation matrix.")
            self.lbl_empty.show()
            self._current_payload = None
            return

        if not self.available_axes or len(self.available_axes) < 1:
            self.Warning.missing_upstream("No supported matrix dimensions found in corpus.")
            self.webview.hide()
            self.lbl_empty.setText("No supported matrix dimensions found in corpus.")
            self.lbl_empty.show()
            self._current_payload = None
            self._clear_outputs()
            return

        eff_row = self._effective_axis(self.row_axis, self.row_custom_col)
        eff_col = self._effective_axis(self.col_axis, self.col_custom_col)
        is_symmetric = (eff_row == eff_col)
        n_rows = self.matrix_size if is_symmetric else self.row_size
        n_cols = self.matrix_size if is_symmetric else self.col_size

        self._set_recalculating()
        self.worker = MatrixComputeWorker(
            self.corpus,
            self.v_info,
            eff_row,
            eff_col,
            self.metric_mode,
            n_rows,
            n_cols,
            self.min_cell_count,
            filter_empty=True
        )
        self.worker.finished.connect(self._on_matrix_computed)
        self.worker.error.connect(self._on_worker_error)
        self.worker.start()

    def _on_worker_error(self, err_msg):
        self._clear_outputs()
        self._set_apply_pending()
        self.Error.worker_failed(f"Matrix computation failed: {err_msg}")

    def _axes_key(self):
        return f"{self.row_axis}|{self.col_axis}"

    def _clear_outputs(self):
        self.Outputs.selected_corpus.send(None)
        self.Outputs.matrix_table.send(None)

    def _handle_bridge_url(self, url_str):
        try:
            parsed = urllib.parse.urlparse(url_str)
            if parsed.netloc == "selection":
                params = urllib.parse.parse_qs(parsed.query)
                raw = params.get("cells", ["[]"])[0]
                cells = json.loads(urllib.parse.unquote(raw))
                if isinstance(cells, list):
                    self._on_cells_selection_changed(cells)
        except Exception:
            pass

    def _on_cells_selection_changed(self, cells):
        clean_cells = []
        for item in cells:
            if isinstance(item, (list, tuple)) and len(item) == 2:
                clean_cells.append((int(item[0]), int(item[1])))
        self._selected_cells = clean_cells

        payload = getattr(self, "_current_payload", None)
        if payload:
            rows = payload.get("rows", [])
            cols = payload.get("cols", [])
            saved_pairs = []
            for r_idx, c_idx in clean_cells:
                if 0 <= r_idx < len(rows) and 0 <= c_idx < len(cols):
                    saved_pairs.append([rows[r_idx].get("name", ""), cols[c_idx].get("name", "")])
            updated = dict(self.selected_by_axes or {})
            updated[self._axes_key()] = saved_pairs
            self.selected_by_axes = updated
            mark_workflow_unsaved(self)

        self._emit_outputs()

    def _emit_outputs(self):
        payload = getattr(self, "_current_payload", None)
        if not payload:
            self._clear_outputs()
            return

        rows = payload.get("rows", [])
        cols = payload.get("cols", [])
        matrix = payload.get("matrix", [])
        if not rows or not cols:
            self._clear_outputs()
            return

        seen_cols = {}
        col_vars = []
        for c_meta in cols:
            raw_name = str(c_meta.get("name", ""))
            if raw_name in seen_cols:
                seen_cols[raw_name] += 1
                col_name = f"{raw_name} ({seen_cols[raw_name]})"
            else:
                seen_cols[raw_name] = 1
                col_name = raw_name
            col_vars.append(ContinuousVariable(col_name))

        domain = Domain(attributes=col_vars, metas=[StringVariable("Row")])
        X = np.array([[round(float(v or 0.0), 4) for v in row] for row in matrix], dtype=float)
        M = np.array([[str(r_meta.get("name", ""))] for r_meta in rows], dtype=object)
        self.Outputs.matrix_table.send(Table.from_numpy(domain, X=X, metas=M))

        if not self.corpus or not self._selected_cells:
            self.Outputs.selected_corpus.send(None)
            return

        selected_indices = set()
        for r_idx, c_idx in self._selected_cells:
            for a_idx in self._cell_articles.get((r_idx, c_idx), ()):
                if 0 <= a_idx < len(self.corpus):
                    selected_indices.add(a_idx)

        if selected_indices:
            self.Outputs.selected_corpus.send(table_to_corpus(self.corpus, sorted(selected_indices)))
        else:
            self.Outputs.selected_corpus.send(None)

    def _on_matrix_computed(self, result):
        rows_meta, cols_meta, matrix, raw_counts, cell_articles = result
        self._cell_articles = cell_articles or {}
        if not rows_meta or not cols_meta:
            self.Warning.insufficient_data()
            self.webview.hide()
            self.lbl_empty.setText("No co-occurrences found for selected dimensions.")
            self.lbl_empty.show()
            self._current_payload = None
            self._selected_cells = []
            self._clear_outputs()
            return

        flat = [v for r in matrix for v in r if v is not None]
        max_val = max(flat) if flat else 1.0
        if max_val <= 0:
            max_val = 1.0

        row_name_to_idx = {r.get("name", ""): i for i, r in enumerate(rows_meta)}
        col_name_to_idx = {c.get("name", ""): i for i, c in enumerate(cols_meta)}
        saved_pairs = (self.selected_by_axes or {}).get(self._axes_key(), [])
        resolved_cells = []
        for pair in saved_pairs:
            if isinstance(pair, (list, tuple)) and len(pair) == 2:
                r_i = row_name_to_idx.get(pair[0])
                c_i = col_name_to_idx.get(pair[1])
                if r_i is not None and c_i is not None and (r_i, c_i) in self._cell_articles:
                    resolved_cells.append((r_i, c_i))
        self._selected_cells = resolved_cells

        payload = {
            "rows": rows_meta,
            "cols": cols_meta,
            "matrix": matrix,
            "raw_counts": raw_counts,
            "metric_mode": self.metric_mode,
            "max_val": max_val,
            "selected_cells": [[r, c] for r, c in resolved_cells],
            "row_sort": self.row_sort_mode,
            "col_sort": self.col_sort_mode,
        }
        self._current_payload = payload
        self._populate_sort_dropdowns(rows_meta, cols_meta)

        self.lbl_empty.hide()
        self.webview.show()
        self._set_applied()
        if self._html_loaded:
            self._send_matrix_to_web(payload)
        self._emit_outputs()

    def _populate_sort_dropdowns(self, rows_meta, cols_meta):
        if hasattr(self, "combo_row_sort"):
            self.combo_row_sort.blockSignals(True)
            self.combo_row_sort.clear()
            self.combo_row_sort.addItem("Total (Highest ↓)", "DEFAULT")
            self.combo_row_sort.addItem("Total (Lowest ↑)", "TOTAL_ASC")
            self.combo_row_sort.addItem("Name (A–Z)", "NAME_ASC")
            self.combo_row_sort.addItem("Name (Z–A)", "NAME_DESC")
            for c_i, c_meta in enumerate(cols_meta):
                c_name = c_meta.get("name", f"Col {c_i + 1}")
                self.combo_row_sort.addItem(f"{c_name} (↓)", f"COL_DESC::{c_i}")
                self.combo_row_sort.addItem(f"{c_name} (↑)", f"COL_ASC::{c_i}")
            idx_r = self.combo_row_sort.findData(self.row_sort_mode)
            if idx_r >= 0:
                self.combo_row_sort.setCurrentIndex(idx_r)
            else:
                self.combo_row_sort.setCurrentIndex(0)
                self.row_sort_mode = "DEFAULT"
            self.combo_row_sort.blockSignals(False)

        if hasattr(self, "combo_col_sort"):
            self.combo_col_sort.blockSignals(True)
            self.combo_col_sort.clear()
            self.combo_col_sort.addItem("Total (Highest ↓)", "DEFAULT")
            self.combo_col_sort.addItem("Total (Lowest ↑)", "TOTAL_ASC")
            self.combo_col_sort.addItem("Name (A–Z)", "NAME_ASC")
            self.combo_col_sort.addItem("Name (Z–A)", "NAME_DESC")
            for r_i, r_meta in enumerate(rows_meta):
                r_name = r_meta.get("name", f"Row {r_i + 1}")
                self.combo_col_sort.addItem(f"{r_name} (↓)", f"ROW_DESC::{r_i}")
                self.combo_col_sort.addItem(f"{r_name} (↑)", f"ROW_ASC::{r_i}")
            idx_c = self.combo_col_sort.findData(self.col_sort_mode)
            if idx_c >= 0:
                self.combo_col_sort.setCurrentIndex(idx_c)
            else:
                self.combo_col_sort.setCurrentIndex(0)
                self.col_sort_mode = "DEFAULT"
            self.combo_col_sort.blockSignals(False)

    def _on_sort_changed(self):
        if hasattr(self, "combo_row_sort"):
            self.row_sort_mode = self.combo_row_sort.currentData() or "DEFAULT"
        if hasattr(self, "combo_col_sort"):
            self.col_sort_mode = self.combo_col_sort.currentData() or "DEFAULT"
        mark_workflow_unsaved(self)
        if self._html_loaded:
            r_json = json.dumps(self.row_sort_mode)
            c_json = json.dumps(self.col_sort_mode)
            self.webview.page().runJavaScript(f"if (window.setSort) window.setSort({r_json}, {c_json});")

    def _send_matrix_to_web(self, payload):
        json_data = json.dumps(payload)
        js_code = f"window.updateMatrix({json_data});"
        self.webview.page().runJavaScript(js_code)

    def send_report(self):
        self.report_items("Matrix Settings", [
            ("Row Axis (Y)", self.row_axis),
            ("Column Axis (X)", self.col_axis),
            ("Metric", self.metric_mode),
            ("Articles", len(self.corpus) if self.corpus else 0),
        ])
        payload = getattr(self, "_current_payload", None)
        if not payload:
            return
        rows = payload.get("rows", [])
        cols = payload.get("cols", [])
        matrix = payload.get("matrix", [])
        raw_counts = payload.get("raw_counts", [])
        cells = []
        for r_idx, r_meta in enumerate(rows):
            r_name = r_meta.get("name", str(r_idx)) if isinstance(r_meta, dict) else str(r_meta)
            for c_idx, c_meta in enumerate(cols):
                val = matrix[r_idx][c_idx]
                if val is None or val <= 0:
                    continue
                c_name = c_meta.get("name", str(c_idx)) if isinstance(c_meta, dict) else str(c_meta)
                cnt = raw_counts[r_idx][c_idx] if raw_counts else ""
                cells.append((val, r_name, c_name, cnt))
        cells.sort(key=lambda item: item[0], reverse=True)
        rows_html = [
            f"<tr><td>{r_name}</td><td>{c_name}</td><td>{val:.4f}</td><td>{cnt}</td></tr>"
            for val, r_name, c_name, cnt in cells[:25]
        ]
        if rows_html:
            self.report_raw(
                "<h4>Top Co-occurrences</h4>"
                "<table><thead><tr><th>Row</th><th>Column</th><th>Value</th><th>Count</th></tr></thead>"
                f"<tbody>{''.join(rows_html)}</tbody></table>"
            )
