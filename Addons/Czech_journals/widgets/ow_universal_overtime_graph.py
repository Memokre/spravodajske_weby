import os
import json
import urllib.parse
import numpy as np
from AnyQt.QtWidgets import (
    QVBoxLayout, QHBoxLayout, QScrollArea, QFrame, QLabel, QWidget,
    QComboBox, QSpinBox
)
from AnyQt.QtCore import Qt, QTimer
from AnyQt.QtWebEngineWidgets import QWebEngineView, QWebEnginePage
from Orange.widgets.widget import OWWidget, Input, Output, Msg
from Orange.widgets.settings import Setting
from Orange.widgets import gui
from Orange.data import Table, Domain, ContinuousVariable, StringVariable

try:
    from orangecontrib.text.corpus import Corpus
except ImportError:
    Corpus = None

from Addons.Czech_journals.utils.funcs import mark_workflow_unsaved
from .universal_overtime_graph.data_processor import (
    detect_timeline_variables,
    get_available_timeline_targets,
    process_universal_timeline
)
from .universal_overtime_graph.workers import TimelineComputeWorker


class _OverTimeWebPage(QWebEnginePage):
    def __init__(self, parent=None, on_bridge_url=None):
        super().__init__(parent)
        self._on_bridge_url = on_bridge_url

    def acceptNavigationRequest(self, url, nav_type, is_main_frame):
        url_str = url.toString()
        if url_str.startswith("bridge://"):
            if self._on_bridge_url:
                self._on_bridge_url(url_str)
            return False
        return super().acceptNavigationRequest(url, nav_type, is_main_frame)

class OWUniversalOverTimeGraph(OWWidget):
    name = "Universal Over Time Visual"
    help = "widgets/universal_overtime_graph"
    description = "Visualize trends over time across topics, sentiment, entities, and sources."
    icon = "icons/topic_trends.svg"
    priority = 74
    category = "Czech Journals"

    want_main_area = False
    resizing_enabled = True

    target_type = Setting("TOPICS", schema_only=True)
    y_metric = Setting("AUTO", schema_only=True)
    visual_type = Setting(0, schema_only=True)
    time_mode = Setting(1, schema_only=True)
    use_dominant_topic = Setting(True, schema_only=True)
    normalize_series = Setting(True, schema_only=True)
    remove_empty = Setting(True, schema_only=True)
    min_occurrence = Setting(1, schema_only=True)
    top_filter_mode = Setting("ALL", schema_only=True)
    top_filter_val = Setting(15, schema_only=True)
    ner_filter = Setting("ALL", schema_only=True)
    ner_top_n = Setting(8, schema_only=True)
    selected_offsets_daily = Setting([], schema_only=True)
    selected_offsets_weekly = Setting([], schema_only=True)

    class Warning(OWWidget.Warning):
        no_date = Msg("Input Corpus lacks a recognized date column (e.g. 'date_published', 'date').")
        no_data = Msg("No valid data available for selected target over time.")

    class Inputs:
        corpus = Input("Corpus", Corpus if Corpus else Table)
        table = Input("Table", Table)

    class Outputs:
        selected_corpus = Output("Selected Corpus", Table, default=True)
        timeline_table = Output("Timeline Table", Table)

    def __init__(self):
        super().__init__()
        self.corpus = None
        self._corpus_input = None
        self._table_input = None
        self._last_input_kind = None
        self.v_info = {}
        self.available_targets = []
        self._html_loaded = False
        self.selected_series_id = None
        self.chart_data = {"topics": [], "daily": [], "weekly": []}

        self._debounce_timer = QTimer(self)
        self._debounce_timer.setSingleShot(True)
        self._debounce_timer.setInterval(250)
        self._debounce_timer.timeout.connect(self._reprocess_data)
        self.worker = None

        self.resize(1150, 620)
        self.controlArea.layout().setContentsMargins(8, 8, 8, 8)

        self.main_h_layout = QHBoxLayout()
        self.controlArea.layout().addLayout(self.main_h_layout)

        self.sidebar = QWidget()
        self.sidebar_layout = QVBoxLayout()
        self.sidebar_layout.setContentsMargins(0, 0, 8, 0)
        self.sidebar.setLayout(self.sidebar_layout)
        self.sidebar.setMinimumWidth(260)
        self.sidebar.setMaximumWidth(340)

        box_target = gui.widgetBox(self.sidebar, "Timeline Metric")
        self.combo_target = QComboBox()
        self.combo_target.setStyleSheet("""
            QComboBox {
                padding: 6px;
                border: 1px solid #cbd5e1;
                border-radius: 4px;
                background: white;
                font-weight: bold;
                color: #1e293b;
            }
        """)
        self.combo_target.currentIndexChanged.connect(self._on_target_changed)
        box_target.layout().addWidget(self.combo_target)

        self.y_metric_widget = QWidget()
        y_metric_layout = QHBoxLayout(self.y_metric_widget)
        y_metric_layout.setContentsMargins(0, 4, 0, 0)
        y_metric_layout.addWidget(QLabel("Y-Axis:"))
        self.combo_y_metric = QComboBox()
        self.combo_y_metric.currentIndexChanged.connect(self._on_y_metric_changed)
        y_metric_layout.addWidget(self.combo_y_metric, 1)
        box_target.layout().addWidget(self.y_metric_widget)

        box_visual = gui.widgetBox(self.sidebar, "Visual Type")
        gui.radioButtons(
            box_visual, self, "visual_type",
            btnLabels=["Lines", "Stacked", "Columns"],
            orientation=Qt.Horizontal,
            callback=self._update_chart
        )

        box_time = gui.widgetBox(self.sidebar, "Time Window")
        gui.radioButtons(
            box_time, self, "time_mode",
            btnLabels=["Daily", "Weekly"],
            orientation=Qt.Horizontal,
            callback=self._update_chart
        )

        self.box_filters = gui.widgetBox(self.sidebar, "Configuration")
        gui.checkBox(
            self.box_filters, self, "normalize_series",
            "Normalize to 100%",
            callback=self._debounce_reprocess
        )
        gui.checkBox(
            self.box_filters, self, "remove_empty",
            "Remove empty frames",
            callback=self._debounce_reprocess
        )

        self.check_dominant = gui.checkBox(
            self.box_filters, self, "use_dominant_topic",
            "Use dominant topic label",
            callback=self._debounce_reprocess
        )

        self.ner_extra_widget = QWidget()
        ner_extra_layout = QVBoxLayout(self.ner_extra_widget)
        ner_extra_layout.setContentsMargins(0, 4, 0, 0)
        ner_extra_layout.setSpacing(4)

        hbox_top_n = QHBoxLayout()
        lbl_top_n = QLabel("Top Entities:")
        lbl_top_n.setStyleSheet("font-size: 11px; color: #475569;")
        self.spin_top_n = QSpinBox()
        self.spin_top_n.setRange(3, 25)
        self.spin_top_n.setValue(self.ner_top_n)
        self.spin_top_n.valueChanged.connect(self._on_ner_settings_changed)
        hbox_top_n.addWidget(lbl_top_n)
        hbox_top_n.addWidget(self.spin_top_n)
        ner_extra_layout.addLayout(hbox_top_n)

        hbox_filter = QHBoxLayout()
        lbl_filter = QLabel("Entity Filter:")
        lbl_filter.setStyleSheet("font-size: 11px; color: #475569;")
        self.combo_ner_filter = QComboBox()
        self.combo_ner_filter.addItem("All Categories", "ALL")
        self.combo_ner_filter.addItem("Persons (PER)", "Person")
        self.combo_ner_filter.addItem("Organizations (ORG)", "Organization")
        self.combo_ner_filter.addItem("Locations (LOC)", "Location")
        self.combo_ner_filter.addItem("Misc (MISC)", "Misc")
        filter_idx = self.combo_ner_filter.findData(self.ner_filter)
        if filter_idx >= 0:
            self.combo_ner_filter.setCurrentIndex(filter_idx)
        self.combo_ner_filter.currentIndexChanged.connect(self._on_ner_settings_changed)
        hbox_filter.addWidget(lbl_filter)
        hbox_filter.addWidget(self.combo_ner_filter)
        ner_extra_layout.addLayout(hbox_filter)

        self.box_filters.layout().addWidget(self.ner_extra_widget)

        gui.spin(
            self.box_filters, self, "min_occurrence",
            minv=1, maxv=1000, step=1,
            label="Min occurrences:",
            callback=self._debounce_reprocess
        )

        top_row = QHBoxLayout()
        top_row.addWidget(QLabel("Show:"))
        self.combo_top_mode = QComboBox()
        self.combo_top_mode.addItem("All", "ALL")
        self.combo_top_mode.addItem("Top N", "TOP_N")
        self.combo_top_mode.addItem("Top %", "TOP_PCT")
        idx_tm = self.combo_top_mode.findData(self.top_filter_mode)
        if idx_tm >= 0:
            self.combo_top_mode.setCurrentIndex(idx_tm)
        self.combo_top_mode.currentIndexChanged.connect(self._on_top_filter_changed)
        top_row.addWidget(self.combo_top_mode, 1)

        self.spin_top_filter = QSpinBox()
        self.spin_top_filter.setRange(1, 500)
        self.spin_top_filter.setValue(int(self.top_filter_val))
        self.spin_top_filter.valueChanged.connect(self._on_top_filter_changed)
        top_row.addWidget(self.spin_top_filter)
        self.box_filters.layout().addLayout(top_row)
        self._update_top_filter_controls()

        box_legend = gui.widgetBox(self.sidebar, "Tracked Series")
        self.legend_layout = QVBoxLayout()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        legend_container = QWidget()
        legend_container.setLayout(self.legend_layout)
        scroll.setWidget(legend_container)
        box_legend.layout().addWidget(scroll)

        self.main_h_layout.addWidget(self.sidebar)

        template_path = os.path.join(os.path.dirname(__file__), "universal_overtime_graph", "template.html")
        with open(template_path, "r", encoding="utf-8") as f:
            html_content = f.read()

        self.webview = QWebEngineView()
        self._page = _OverTimeWebPage(self.webview, on_bridge_url=self._handle_bridge_url)
        self.webview.setPage(self._page)
        self.webview.setHtml(html_content)
        self.webview.loadFinished.connect(self._on_load_finished)
        self.main_h_layout.addWidget(self.webview)

        self._update_controls_visibility()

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

    def _populate_y_metric_options(self):
        if not hasattr(self, "combo_y_metric"):
            return
        options = []
        if self.target_type == "THEMES":
            if self.v_info.get("awareness_score") is not None:
                options.append(("awareness_score", "Awareness Score"))
            if self.v_info.get("strength_ratio") is not None:
                options.append(("strength_ratio", "Strength Ratio (Score / Max)"))
            if self.v_info.get("max_awareness") is not None:
                options.append(("max_awareness", "Peak Awareness"))
            if self.v_info.get("main_mentions") is not None:
                options.append(("main_mentions", "Main Articles"))
            if self.v_info.get("main_mentions") is not None and self.v_info.get("partial_mentions") is not None:
                options.append(("total_mentions", "Total Articles (Main + Partial)"))
            if self.v_info.get("unique_sources") is not None:
                options.append(("unique_sources", "Unique Sources"))
            if not options:
                options.append(("count", "Article Count"))

        self.combo_y_metric.blockSignals(True)
        self.combo_y_metric.clear()
        sel_idx = 0
        for i, (key, lbl) in enumerate(options):
            self.combo_y_metric.addItem(lbl, key)
            if key == self.y_metric:
                sel_idx = i
        if options:
            self.combo_y_metric.setCurrentIndex(sel_idx)
            self.y_metric = options[sel_idx][0]
        else:
            self.y_metric = "AUTO"
        self.combo_y_metric.blockSignals(False)

    def _update_controls_visibility(self):
        is_topic = (self.target_type == "TOPICS")
        is_ner = (self.target_type == "NER")
        is_themes = (self.target_type == "THEMES")
        self.check_dominant.setVisible(is_topic)
        self.ner_extra_widget.setVisible(is_ner)
        self.y_metric_widget.setVisible(is_themes)

    def _on_load_finished(self, ok):
        if ok:
            self._html_loaded = True
            self._update_chart()

    def _apply_active_input(self):
        if self._last_input_kind == "table" and self._table_input is not None:
            active = self._table_input
        elif self._last_input_kind == "corpus" and self._corpus_input is not None:
            active = self._corpus_input
        elif self._table_input is not None:
            active = self._table_input
        else:
            active = self._corpus_input

        self.corpus = active
        self.v_info = detect_timeline_variables(self.corpus)
        self.available_targets = get_available_timeline_targets(self.v_info, self.corpus)

        self.combo_target.blockSignals(True)
        self.combo_target.clear()
        selected_idx = 0
        for i, (key, label) in enumerate(self.available_targets):
            self.combo_target.addItem(label, key)
            if key == self.target_type:
                selected_idx = i
        if self.available_targets:
            self.combo_target.setCurrentIndex(selected_idx)
            self.target_type = self.available_targets[selected_idx][0]
        self.combo_target.blockSignals(False)

        self._populate_y_metric_options()
        self._update_controls_visibility()
        self._reprocess_data()

    @Inputs.corpus
    def set_corpus(self, corpus):
        self._corpus_input = corpus
        if corpus is not None:
            self._last_input_kind = "corpus"
        elif self._table_input is not None:
            self._last_input_kind = "table"
        self._apply_active_input()

    @Inputs.table
    def set_table(self, table):
        self._table_input = table
        if table is not None:
            self._last_input_kind = "table"
        elif self._corpus_input is not None:
            self._last_input_kind = "corpus"
        self._apply_active_input()

    def _on_target_changed(self, idx):
        if idx < 0:
            return
        self.target_type = self.combo_target.currentData()
        self._populate_y_metric_options()
        self._update_controls_visibility()
        self._reprocess_data()

    def _on_y_metric_changed(self, idx):
        if idx < 0:
            return
        self.y_metric = self.combo_y_metric.currentData()
        self._debounce_timer.start()

    def _debounce_reprocess(self):
        self._debounce_timer.start()

    def _update_top_filter_controls(self):
        mode = self.combo_top_mode.currentData() if hasattr(self, "combo_top_mode") else "ALL"
        if hasattr(self, "spin_top_filter"):
            self.spin_top_filter.setEnabled(mode != "ALL")
            self.spin_top_filter.setMaximum(100 if mode == "TOP_PCT" else 500)
            self.spin_top_filter.setSuffix("%" if mode == "TOP_PCT" else "")

    def _on_top_filter_changed(self):
        self.top_filter_mode = self.combo_top_mode.currentData()
        self.top_filter_val = self.spin_top_filter.value()
        self._update_top_filter_controls()
        self._debounce_timer.start()

    def _on_ner_settings_changed(self):
        self.ner_top_n = self.spin_top_n.value()
        self.ner_filter = self.combo_ner_filter.currentData()
        self._debounce_timer.start()

    def _reprocess_data(self):
        self._stop_workers()
        self.Warning.clear()
        if not self.corpus:
            self.chart_data = {"topics": [], "daily": [], "weekly": []}
            self._update_chart()
            return

        if not self.v_info.get("date"):
            self.Warning.no_date()
            self.chart_data = {"topics": [], "daily": [], "weekly": []}
            self._update_chart()
            return

        target_opts = {
            "use_dominant": self.use_dominant_topic,
            "ner_filter": self.ner_filter,
            "ner_top_n": self.ner_top_n,
            "y_metric": self.y_metric,
        }

        self.worker = TimelineComputeWorker(
            self.corpus,
            self.v_info,
            self.target_type,
            target_opts,
            normalize=self.normalize_series,
            remove_empty=self.remove_empty,
            min_occurrence=self.min_occurrence,
            top_filter_mode=self.top_filter_mode,
            top_filter_val=self.top_filter_val,
        )
        self.worker.finished.connect(self._on_timeline_computed)
        self.worker.error.connect(self._on_timeline_error)
        self.worker.start()

    def _on_timeline_error(self, err_msg):
        self.Warning.no_data()
        self.chart_data = {"topics": [], "daily": [], "weekly": []}
        self._update_chart()

    def _on_timeline_computed(self, chart_data):
        self.chart_data = chart_data
        if not self.chart_data.get("topics"):
            self.Warning.no_data()
        self._update_chart()

    def _get_active_mode_key(self):
        return "weekly" if self.time_mode == 1 else "daily"

    def _get_real_bucket_count(self, points):
        if not points:
            return 0
        count = len(points)
        if count > 1:
            last = points[-1]
            if last.get("article_count", 0) == 0 and last.get("total", 0) == 0:
                count -= 1
        return count

    def _resolve_saved_indices(self):
        mode_key = self._get_active_mode_key()
        points = self.chart_data.get(mode_key, []) if isinstance(self.chart_data, dict) else []
        real_count = self._get_real_bucket_count(points)
        if real_count <= 0:
            return []
        saved = self.selected_offsets_weekly if mode_key == "weekly" else self.selected_offsets_daily
        resolved = []
        for off in saved or []:
            idx = real_count - 1 - int(off)
            if 0 <= idx < real_count:
                resolved.append(idx)
        return sorted(set(resolved))

    def _handle_bridge_url(self, url_str):
        try:
            parsed = urllib.parse.urlparse(url_str)
            if parsed.netloc == "selection":
                params = urllib.parse.parse_qs(parsed.query)
                raw = params.get("indices", ["[]"])[0]
                indices = json.loads(urllib.parse.unquote(raw))
                if isinstance(indices, list):
                    self._on_date_selection_changed(indices)
        except Exception:
            pass

    def _on_date_selection_changed(self, indices):
        mode_key = self._get_active_mode_key()
        points = self.chart_data.get(mode_key, []) if isinstance(self.chart_data, dict) else []
        real_count = self._get_real_bucket_count(points)
        offsets = sorted({
            real_count - 1 - int(idx)
            for idx in indices
            if 0 <= int(idx) < real_count
        })
        if mode_key == "weekly":
            self.selected_offsets_weekly = offsets
        else:
            self.selected_offsets_daily = offsets
        mark_workflow_unsaved(self)
        self._emit_outputs(sorted({int(idx) for idx in indices if 0 <= int(idx) < len(points)}))

    def _clear_outputs(self):
        if Corpus and self.Outputs.selected_corpus:
            self.Outputs.selected_corpus.send(None)
        self.Outputs.timeline_table.send(None)

    def _emit_outputs(self, selected_indices):
        mode_key = self._get_active_mode_key()
        points = self.chart_data.get(mode_key, []) if isinstance(self.chart_data, dict) else []
        topics = self.chart_data.get("topics", []) if isinstance(self.chart_data, dict) else []
        real_count = self._get_real_bucket_count(points)
        real_points = points[:real_count]

        if not real_points or not topics:
            self._clear_outputs()
            return

        sel_set = set(selected_indices or [])

        series_ids = [t["id"] for t in topics]
        seen_names = {}
        series_attrs = []
        for t in topics:
            raw_name = str(t.get("name", t["id"]))
            if raw_name in seen_names:
                seen_names[raw_name] += 1
                col_name = f"{raw_name} ({seen_names[raw_name]})"
            else:
                seen_names[raw_name] = 1
                col_name = raw_name
            series_attrs.append(ContinuousVariable(col_name))

        domain = Domain(
            attributes=[ContinuousVariable("Total"), ContinuousVariable("Articles")] + series_attrs,
            metas=[StringVariable("Time"), StringVariable("Selected")],
        )

        data_rows = []
        meta_rows = []
        for idx, pt in enumerate(real_points):
            time_label = str(pt.get("time", "")).replace("\n", " ")
            is_sel = "Yes" if idx in sel_set else "No"
            total_val = float(pt.get("true_total", pt.get("total", 0.0)))
            art_cnt = float(pt.get("article_count", 0))
            vals = pt.get("values", {})
            row_nums = [round(total_val, 4), art_cnt] + [round(float(vals.get(sid, 0.0)), 4) for sid in series_ids]
            data_rows.append(row_nums)
            meta_rows.append([time_label, is_sel])

        timeline_tbl = Table.from_numpy(
            domain,
            np.array(data_rows, dtype=float),
            metas=np.array(meta_rows, dtype=object),
        )
        self.Outputs.timeline_table.send(timeline_tbl)

        if not Corpus or not self.Outputs.selected_corpus:
            return
        if not self.corpus or not sel_set:
            self.Outputs.selected_corpus.send(None)
            return

        selected_art_indices = set()
        for idx in sel_set:
            if 0 <= idx < len(real_points):
                for a_idx in real_points[idx].get("article_indices", []):
                    if 0 <= a_idx < len(self.corpus):
                        selected_art_indices.add(a_idx)

        if selected_art_indices:
            self.Outputs.selected_corpus.send(self.corpus[sorted(selected_art_indices)])
        else:
            self.Outputs.selected_corpus.send(None)

    def _build_web_payload(self):
        def strip_indices(arr):
            cleaned = []
            for pt in arr:
                copy_pt = {k: v for k, v in pt.items() if k != "article_indices"}
                cleaned.append(copy_pt)
            return cleaned

        return {
            "topics": self.chart_data.get("topics", []),
            "daily": strip_indices(self.chart_data.get("daily", [])),
            "weekly": strip_indices(self.chart_data.get("weekly", [])),
        }

    def _update_chart(self):
        if not hasattr(self, "chart_data"):
            return

        resolved_indices = self._resolve_saved_indices()
        self._emit_outputs(resolved_indices)

        if not self._html_loaded:
            return

        self._clear_legend()
        series_list = self.chart_data.get("topics", [])

        for s in series_list:
            s_id = s["id"]
            row = QWidget()
            row.setCursor(Qt.PointingHandCursor)
            is_selected = (self.selected_series_id == s_id)
            if is_selected:
                row.setStyleSheet("QWidget { background-color: #e2e8f0; border: 1px solid #cbd5e1; border-radius: 4px; }")
            else:
                row.setStyleSheet("QWidget:hover { background-color: #f1f5f9; border-radius: 4px; }")

            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(6, 4, 6, 4)

            color_box = QLabel()
            color_box.setFixedSize(12, 12)
            color_box.setStyleSheet(f"background-color: {s['color']}; border-radius: 6px;")
            row_layout.addWidget(color_box)

            label = QLabel(s["name"])
            label.setToolTip(s["name"])
            label_weight = "bold" if is_selected else "normal"
            label.setStyleSheet(f"font-weight: {label_weight}; font-size: 11px; color: #1e293b; background: transparent;")
            row_layout.addWidget(label)
            row_layout.addStretch()

            def make_click_handler(sid):
                return lambda event: self._on_series_clicked(sid)

            row.mousePressEvent = make_click_handler(s_id)
            self.legend_layout.addWidget(row)

        self.legend_layout.addStretch()

        json_data = json.dumps(self._build_web_payload())
        json_sel = json.dumps(resolved_indices)
        mode_str = "weekly" if self.time_mode == 1 else "daily"
        visual_modes = ("lines", "stacked", "columns")
        v_idx = max(0, min(len(visual_modes) - 1, int(self.visual_type)))
        visual_str = visual_modes[v_idx]
        self.webview.page().runJavaScript(
            f"if (window.updateData) window.updateData({json_data}, '{mode_str}', '{visual_str}', {json_sel});"
        )

    def _on_series_clicked(self, series_id):
        if self.selected_series_id == series_id:
            self.selected_series_id = None
        else:
            self.selected_series_id = series_id
        self._update_chart()
        self.webview.page().runJavaScript(f"if (window.highlightTopic) window.highlightTopic('{series_id}');")

    def _clear_legend(self):
        while self.legend_layout.count():
            item = self.legend_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def send_report(self):
        time_label = "Weekly" if self.time_mode == 1 else "Daily"
        visual_labels = ("Lines", "Stacked", "Columns")
        v_idx = max(0, min(len(visual_labels) - 1, int(self.visual_type)))
        visual_label = visual_labels[v_idx]
        chart_data = getattr(self, "chart_data", None) or {}
        series = chart_data.get("topics", [])
        buckets = chart_data.get("weekly" if self.time_mode == 1 else "daily", [])
        self.report_items("Over Time Settings", [
            ("Target", self.target_type),
            ("Visual Type", visual_label),
            ("Time Window", time_label),
            ("Normalized", "Yes" if self.normalize_series else "No"),
            ("Articles", len(self.corpus) if self.corpus else 0),
            ("Time Buckets", len(buckets)),
            ("Active Series", len(series)),
        ])
        if series:
            names = ", ".join(s.get("name", "") for s in series[:30])
            self.report_items("Series", [("Tracked Items", names)])
