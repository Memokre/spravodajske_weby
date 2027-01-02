import os
import json
import urllib.parse
import numpy as np
from AnyQt.QtWidgets import (
    QVBoxLayout, QHBoxLayout, QScrollArea, QFrame, QLabel, QWidget,
    QComboBox, QSpinBox, QCheckBox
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

from Addons.Czech_journals.utils.signals import Corpus, to_corpus_and_table

from Addons.Czech_journals.utils.funcs import mark_workflow_unsaved
from .universal_over_time_visual.data_processor import (
    detect_timeline_variables,
    get_available_timeline_targets,
    process_universal_timeline
)
from .universal_over_time_visual.workers import TimelineComputeWorker
from .universal_over_time_visual.ui_builder import build_overtime_ui
from Addons.Czech_journals.widgets.common.style import P


class OWUniversalOverTimeVisual(CzechJournalsWidgetBase):
    name = "Universal Over Time Visual"
    help = "widgets/universal_over_time_visual"
    description = "Visualize trends over time across topics, sentiment, entities, and sources."
    icon = "icons/topic_trends.svg"
    priority = 74
    category = "Czech Journals"

    want_main_area = False
    resizing_enabled = True

    target_type = Setting("TOPICS", schema_only=True)
    custom_col = Setting("", schema_only=True)
    y_metric = Setting("AUTO", schema_only=True)
    visual_type = Setting(0, schema_only=True)
    time_mode = Setting(1, schema_only=True)
    time_granularity = Setting("1w", schema_only=True)
    range_mode = Setting("ALL", schema_only=True)
    range_n = Setting(14, schema_only=True)
    range_from = Setting("", schema_only=True)
    range_to = Setting("", schema_only=True)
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

    class Warning(CzechJournalsWidgetBase.Warning):
        no_date = Msg("Input Corpus lacks a recognized date column (e.g. 'date_published', 'date').")
        no_data = Msg("No valid data available for selected target over time.")

    corpus_requirements = {"date": "required", "check_configdata": False}

    class Inputs:
        data = Input("Data (Corpus / Table)", Table, replaces=["Corpus", "Table"])

    class Outputs:
        selected_corpus = Output("Selected Corpus (Corpus)", Corpus, default=True)
        timeline_table = Output("Timeline Table", Table)

    def __init__(self):
        super().__init__()
        self.corpus = None
        self.v_info = {}
        self.available_targets = []
        self._html_loaded = False
        self.selected_series_id = None
        self._hidden_series_ids = set()
        self.chart_data = {"topics": [], "daily": [], "weekly": []}

        self._debounce_timer = QTimer(self)
        self._debounce_timer.setSingleShot(True)
        self._debounce_timer.setInterval(250)
        self._debounce_timer.timeout.connect(self._reprocess_data)
        self.worker = None

        build_overtime_ui(self)

    def _stop_workers(self):
        self.stop_worker("worker")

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

    @Inputs.data
    def set_data(self, data):
        if data is not None and not isinstance(data, Corpus):
            data, _ = to_corpus_and_table(data)
        self.corpus = data
        if not self.validate_corpus():
            self.available_targets = []
            self.chart_data = {"topics": [], "daily": [], "weekly": []}
            self._update_chart()
            return
        self.v_info = detect_timeline_variables(self.corpus)
        self.available_targets = get_available_timeline_targets(self.v_info, self.corpus)
        from Addons.Czech_journals.utils.corpus import count_distinct_ner_entities
        ner_max = count_distinct_ner_entities(self.corpus, self.v_info)
        self.spin_top_n.blockSignals(True)
        self.spin_top_n.setMaximum(ner_max)
        self.ner_top_n = self.spin_top_n.value()
        self.spin_top_n.blockSignals(False)

        existing_col_keys = {k[5:] for k, _ in self.available_targets if k.startswith("COL::")}
        all_vars = list(self.corpus.domain.variables) + list(self.corpus.domain.metas)
        custom_cols = [v.name for v in all_vars if v.name not in existing_col_keys]

        self.combo_custom_col.blockSignals(True)
        self.combo_custom_col.clear()
        custom_idx = 0
        for i, col_name in enumerate(custom_cols):
            self.combo_custom_col.addItem(col_name, col_name)
            if col_name == self.custom_col:
                custom_idx = i
        if custom_cols:
            self.combo_custom_col.setCurrentIndex(custom_idx)
            self.custom_col = custom_cols[custom_idx]
        else:
            self.custom_col = ""
        self.combo_custom_col.blockSignals(False)

        target_entries = list(self.available_targets)
        if custom_cols:
            target_entries.append(("OTHER_CUSTOM", "Other (Custom Column)"))

        self.combo_target.blockSignals(True)
        self.combo_target.clear()
        selected_idx = 0
        for i, (key, label) in enumerate(target_entries):
            self.combo_target.addItem(label, key)
            if key == self.target_type:
                selected_idx = i
        if target_entries:
            self.combo_target.setCurrentIndex(selected_idx)
            self.target_type = target_entries[selected_idx][0]
        self.combo_target.blockSignals(False)

        if hasattr(self, "custom_col_widget"):
            self.custom_col_widget.setVisible(self.target_type == "OTHER_CUSTOM")

        self._refresh_available_timeframes()
        self._populate_y_metric_options()
        self._update_controls_visibility()
        self._reprocess_data()

    def _refresh_available_timeframes(self):
        if not hasattr(self, "combo_time"):
            return
        has_time = False
        min_dt = None
        max_dt = None
        date_var = self.v_info.get("date") if self.v_info else None
        if self.corpus is not None and date_var is not None:
            from Addons.Czech_journals.utils.corpus import parse_date_value
            for row in self.corpus:
                dt = parse_date_value(row[date_var])
                if dt is None:
                    continue
                if dt.hour != 0 or dt.minute != 0:
                    has_time = True
                if min_dt is None or dt < min_dt:
                    min_dt = dt
                if max_dt is None or dt > max_dt:
                    max_dt = dt
        span_days = (max_dt - min_dt).days if (min_dt is not None and max_dt is not None) else 0

        options = []
        if has_time:
            options.extend([
                ("1 Hour", "1h"),
                ("4 Hours", "4h"),
                ("12 Hours", "12h"),
            ])
        options.append(("Daily", "1d"))
        if span_days >= 7:
            options.append(("Weekly", "1w"))
        if span_days >= 28:
            options.append(("Monthly", "1m"))

        self.combo_time.blockSignals(True)
        self.combo_time.clear()
        sel_idx = -1
        for i, (label, key) in enumerate(options):
            self.combo_time.addItem(label, key)
            if key == self.time_granularity:
                sel_idx = i
        if sel_idx < 0:
            default_key = "1d" if any(k == "1d" for _, k in options) else options[0][1]
            sel_idx = next((i for i, (_, k) in enumerate(options) if k == default_key), 0)
        self.combo_time.setCurrentIndex(sel_idx)
        self.time_granularity = options[sel_idx][1]
        self.time_mode = 1 if self.time_granularity == "1w" else 0
        self.combo_time.blockSignals(False)

        if min_dt is not None and max_dt is not None and hasattr(self, "date_from") and hasattr(self, "date_to"):
            from AnyQt.QtCore import QDate
            if not self.range_from:
                self.date_from.blockSignals(True)
                self.date_from.setDate(QDate(min_dt.year, min_dt.month, min_dt.day))
                self.range_from = self.date_from.date().toString("yyyy-MM-dd")
                self.date_from.blockSignals(False)
            if not self.range_to:
                self.date_to.blockSignals(True)
                self.date_to.setDate(QDate(max_dt.year, max_dt.month, max_dt.day))
                self.range_to = self.date_to.date().toString("yyyy-MM-dd")
                self.date_to.blockSignals(False)

    def _on_visual_type_changed(self, idx):
        if idx < 0:
            return
        self.visual_type = int(self.combo_visual.currentData())
        mark_workflow_unsaved(self)
        self._update_chart()

    def _update_range_controls(self):
        mode = self.range_mode
        if hasattr(self, "spin_range_n"):
            self.spin_range_n.setVisible(mode in ("LAST_FRAMES", "LAST_DAYS", "LAST_WEEKS"))
        if hasattr(self, "custom_range_widget"):
            self.custom_range_widget.setVisible(mode == "CUSTOM")

    def _on_range_changed(self):
        if hasattr(self, "combo_range"):
            self.range_mode = self.combo_range.currentData() or "ALL"
        if hasattr(self, "spin_range_n"):
            self.range_n = int(self.spin_range_n.value())
        if hasattr(self, "date_from"):
            self.range_from = self.date_from.date().toString("yyyy-MM-dd")
        if hasattr(self, "date_to"):
            self.range_to = self.date_to.date().toString("yyyy-MM-dd")
        self._update_range_controls()
        mark_workflow_unsaved(self)
        self._debounce_timer.start()

    def _on_time_granularity_changed(self, idx):
        if idx < 0:
            return
        self.time_granularity = self.combo_time.currentData() or "1w"
        self.time_mode = 1 if self.time_granularity == "1w" else 0
        mark_workflow_unsaved(self)
        self._debounce_timer.start()

    def _on_target_changed(self, idx):
        if idx < 0:
            return
        self.target_type = self.combo_target.currentData()
        if hasattr(self, "custom_col_widget"):
            self.custom_col_widget.setVisible(self.target_type == "OTHER_CUSTOM")
        self._populate_y_metric_options()
        self._update_controls_visibility()
        self._reprocess_data()

    def _on_custom_col_changed(self, idx):
        if idx < 0:
            return
        self.custom_col = self.combo_custom_col.currentData() or ""
        mark_workflow_unsaved(self)
        if self.target_type == "OTHER_CUSTOM":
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
        self.Warning.no_date.clear()
        self.Warning.no_data.clear()
        self.Error.worker_failed.clear()
        if not self.validate_corpus():
            self.chart_data = {"topics": [], "daily": [], "weekly": []}
            self._update_chart()
            return

        target_opts = {
            "use_dominant": self.use_dominant_topic,
            "ner_filter": self.ner_filter,
            "ner_top_n": self.ner_top_n,
            "y_metric": self.y_metric,
        }

        effective_target = f"COL::{self.custom_col}" if self.target_type == "OTHER_CUSTOM" else self.target_type
        self.worker = TimelineComputeWorker(
            self.corpus,
            self.v_info,
            effective_target,
            target_opts,
            normalize=self.normalize_series,
            remove_empty=self.remove_empty,
            min_occurrence=self.min_occurrence,
            top_filter_mode=self.top_filter_mode,
            top_filter_val=self.top_filter_val,
            time_granularity=self.time_granularity,
            range_mode=self.range_mode,
            range_n=self.range_n,
            range_from=self.range_from,
            range_to=self.range_to,
        )
        self.worker.finished.connect(self._on_timeline_computed)
        self.worker.error.connect(self._on_timeline_error)
        self.worker.start()

    def _on_timeline_error(self, err_msg):
        self.Error.worker_failed(f"Timeline computation failed: {err_msg}")
        self.chart_data = {"topics": [], "daily": [], "weekly": []}
        self._update_chart()
        self._clear_outputs()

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

        if not self.Outputs.selected_corpus:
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
            out_corpus, _ = to_corpus_and_table(self.corpus, sorted(selected_art_indices))
            self.Outputs.selected_corpus.send(out_corpus)
        else:
            self.Outputs.selected_corpus.send(None)

    def _select_all_series(self):
        self._hidden_series_ids.clear()
        self._update_chart()

    def _select_none_series(self):
        if hasattr(self, "chart_data"):
            self._hidden_series_ids = {s["id"] for s in self.chart_data.get("topics", [])}
        self._update_chart()

    def _on_series_visibility_toggled(self, s_id, checked):
        if checked:
            self._hidden_series_ids.discard(s_id)
        else:
            self._hidden_series_ids.add(s_id)
        self._update_chart()

    def _build_web_payload(self):
        all_topics = self.chart_data.get("topics", [])
        visible_topics = [s for s in all_topics if s["id"] not in self._hidden_series_ids]
        visible_ids = {s["id"] for s in visible_topics}
        norm = bool(self.normalize_series)

        def filter_arr(arr):
            cleaned = []
            for pt in arr:
                raw_vals = pt.get("values", {})
                vals = {k: v for k, v in raw_vals.items() if k in visible_ids}
                total = sum(vals.values())
                copy_pt = {k: v for k, v in pt.items() if k != "article_indices"}
                if norm and total > 0:
                    copy_pt["values"] = {k: (v / total * 100.0) for k, v in vals.items()}
                    copy_pt["total"] = 100.0
                else:
                    copy_pt["values"] = vals
                    copy_pt["total"] = total
                cleaned.append(copy_pt)
            return cleaned

        return {
            "topics": visible_topics,
            "daily": filter_arr(self.chart_data.get("daily", [])),
            "weekly": filter_arr(self.chart_data.get("weekly", [])),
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
            row.setFocusPolicy(Qt.StrongFocus)
            row.setAccessibleName(s["name"])
            is_selected = (self.selected_series_id == s_id)
            if is_selected:
                row.setStyleSheet(f"QWidget {{ background-color: {P.SLATE_200}; border: 1px solid {P.SLATE_300}; border-radius: 4px; }}")
            else:
                row.setStyleSheet(f"QWidget:hover {{ background-color: {P.SLATE_100}; border-radius: 4px; }}")

            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(4, 3, 4, 3)
            row_layout.setSpacing(6)

            chk = QCheckBox()
            chk.setChecked(s_id not in self._hidden_series_ids)
            chk.toggled.connect(lambda checked, sid=s_id: self._on_series_visibility_toggled(sid, checked))
            row_layout.addWidget(chk)

            color_box = QLabel()
            color_box.setFixedSize(10, 10)
            color_box.setStyleSheet(f"background-color: {s['color']}; border-radius: 5px;")
            row_layout.addWidget(color_box)

            label = QLabel(s["name"])
            label.setToolTip(s["name"])
            label_weight = "bold" if is_selected else "normal"
            label.setStyleSheet(f"font-weight: {label_weight}; font-size: 11px; color: {P.SLATE_800}; background: transparent;")
            row_layout.addWidget(label, 1)

            def make_click_handler(sid):
                return lambda event: self._on_series_clicked(sid)

            def make_key_handler(sid):
                def _on_key(event):
                    if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
                        self._on_series_clicked(sid)
                    else:
                        QWidget.keyPressEvent(row, event)
                return _on_key

            row.mousePressEvent = make_click_handler(s_id)
            row.keyPressEvent = make_key_handler(s_id)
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
