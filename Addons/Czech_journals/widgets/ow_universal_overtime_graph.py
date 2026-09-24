import os
import json
from AnyQt.QtWidgets import (
    QVBoxLayout, QHBoxLayout, QScrollArea, QFrame, QLabel, QWidget,
    QComboBox, QSpinBox
)
from AnyQt.QtCore import Qt, QTimer
from AnyQt.QtWebEngineWidgets import QWebEngineView
from Orange.widgets.widget import OWWidget, Input, Msg
from Orange.widgets.settings import Setting
from Orange.widgets import gui

try:
    from orangecontrib.text.corpus import Corpus
except ImportError:
    Corpus = None

from .universal_overtime_graph.data_processor import (
    detect_timeline_variables,
    get_available_timeline_targets,
    process_universal_timeline
)
from .universal_overtime_graph.workers import TimelineComputeWorker

class OWUniversalOverTimeGraph(OWWidget):
    name = "Universal Over Time Visual"
    help = "widgets/universal_overtime_graph"
    description = "Visualize trends over time across topics, sentiment, entities, and sources."
    icon = "icons/topic_trends.svg"
    priority = 74
    category = "Czech Journals"

    want_main_area = False
    resizing_enabled = True

    target_type = Setting("TOPICS")
    visual_type = Setting(0)
    time_mode = Setting(1)
    use_dominant_topic = Setting(True)
    normalize_series = Setting(True)
    remove_empty = Setting(True)
    min_occurrence = Setting(1)
    ner_filter = Setting("ALL")
    ner_top_n = Setting(8)

    class Warning(OWWidget.Warning):
        no_date = Msg("Input Corpus lacks a recognized date column (e.g. 'date_published', 'date').")
        no_data = Msg("No valid data available for selected target over time.")

    class Inputs:
        corpus = Input("Corpus", Corpus) if Corpus else None

    def __init__(self):
        super().__init__()
        self.corpus = None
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

        box_visual = gui.widgetBox(self.sidebar, "Visual Type")
        gui.radioButtons(
            box_visual, self, "visual_type",
            btnLabels=["Lines", "Columns"],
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

    def _update_controls_visibility(self):
        is_topic = (self.target_type == "TOPICS")
        is_ner = (self.target_type == "NER")
        self.check_dominant.setVisible(is_topic)
        self.ner_extra_widget.setVisible(is_ner)

    def _on_load_finished(self, ok):
        if ok:
            self._html_loaded = True
            self._update_chart()

    @Inputs.corpus
    def set_corpus(self, corpus):
        self.corpus = corpus
        self.v_info = detect_timeline_variables(self.corpus)
        self.available_targets = get_available_timeline_targets(self.v_info)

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

        self._update_controls_visibility()
        self._reprocess_data()

    def _on_target_changed(self, idx):
        if idx < 0:
            return
        self.target_type = self.combo_target.currentData()
        self._update_controls_visibility()
        self._reprocess_data()

    def _debounce_reprocess(self):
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
            "ner_top_n": self.ner_top_n
        }

        self.worker = TimelineComputeWorker(
            self.corpus,
            self.v_info,
            self.target_type,
            target_opts,
            normalize=self.normalize_series,
            remove_empty=self.remove_empty,
            min_occurrence=self.min_occurrence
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

    def _update_chart(self):
        if not self._html_loaded or not hasattr(self, "chart_data"):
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

        json_data = json.dumps(self.chart_data)
        mode_str = "weekly" if self.time_mode == 1 else "daily"
        visual_str = "columns" if self.visual_type == 1 else "lines"
        self.webview.page().runJavaScript(f"if (window.updateData) window.updateData({json_data}, '{mode_str}', '{visual_str}');")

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
