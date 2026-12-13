import os
from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
    QScrollArea, QFrame, QSpinBox
)
from AnyQt.QtCore import Qt
from AnyQt.QtWebEngineWidgets import QWebEngineView
from Orange.widgets import gui
from Addons.Czech_journals.widgets.common.web_utils import BridgeWebPage
from Addons.Czech_journals.widgets.common.style import P


def build_overtime_ui(widget):
    widget.resize(1150, 620)
    widget.controlArea.layout().setContentsMargins(8, 8, 8, 8)

    widget.main_h_layout = QHBoxLayout()
    widget.controlArea.layout().addLayout(widget.main_h_layout)

    widget.sidebar = QWidget()
    widget.sidebar_layout = QVBoxLayout()
    widget.sidebar_layout.setContentsMargins(0, 0, 8, 0)
    widget.sidebar.setLayout(widget.sidebar_layout)
    widget.sidebar.setMinimumWidth(260)
    widget.sidebar.setMaximumWidth(340)

    box_target = gui.widgetBox(widget.sidebar, "Timeline Metric")
    widget.combo_target = QComboBox()
    widget.combo_target.setStyleSheet(f"""
        QComboBox {{
            padding: 6px;
            border: 1px solid {P.SLATE_300};
            border-radius: 4px;
            background: white;
            font-weight: bold;
            color: {P.SLATE_800};
        }}
    """)
    widget.combo_target.currentIndexChanged.connect(widget._on_target_changed)
    box_target.layout().addWidget(widget.combo_target)

    widget.y_metric_widget = QWidget()
    y_metric_layout = QHBoxLayout(widget.y_metric_widget)
    y_metric_layout.setContentsMargins(0, 4, 0, 0)
    y_metric_layout.addWidget(QLabel("Y-Axis:"))
    widget.combo_y_metric = QComboBox()
    widget.combo_y_metric.currentIndexChanged.connect(widget._on_y_metric_changed)
    y_metric_layout.addWidget(widget.combo_y_metric, 1)
    box_target.layout().addWidget(widget.y_metric_widget)

    box_visual = gui.widgetBox(widget.sidebar, "Visual Type")
    gui.radioButtons(
        box_visual, widget, "visual_type",
        btnLabels=["Lines", "Stacked", "Columns"],
        orientation=Qt.Horizontal,
        callback=widget._update_chart
    )

    box_time = gui.widgetBox(widget.sidebar, "Time Window")
    gui.radioButtons(
        box_time, widget, "time_mode",
        btnLabels=["Daily", "Weekly"],
        orientation=Qt.Horizontal,
        callback=widget._update_chart
    )

    widget.box_filters = gui.widgetBox(widget.sidebar, "Configuration")
    gui.checkBox(
        widget.box_filters, widget, "normalize_series",
        "Normalize to 100%",
        callback=widget._debounce_reprocess
    )
    gui.checkBox(
        widget.box_filters, widget, "remove_empty",
        "Remove empty frames",
        callback=widget._debounce_reprocess
    )

    widget.check_dominant = gui.checkBox(
        widget.box_filters, widget, "use_dominant_topic",
        "Use dominant topic label",
        callback=widget._debounce_reprocess
    )

    widget.ner_extra_widget = QWidget()
    ner_extra_layout = QVBoxLayout(widget.ner_extra_widget)
    ner_extra_layout.setContentsMargins(0, 4, 0, 0)
    ner_extra_layout.setSpacing(4)

    hbox_top_n = QHBoxLayout()
    lbl_top_n = QLabel("Top Entities:")
    lbl_top_n.setStyleSheet(f"font-size: 11px; color: {P.SLATE_500};")
    widget.spin_top_n = QSpinBox()
    widget.spin_top_n.setRange(3, 10000)
    widget.spin_top_n.setValue(widget.ner_top_n)
    widget.spin_top_n.valueChanged.connect(widget._on_ner_settings_changed)
    hbox_top_n.addWidget(lbl_top_n)
    hbox_top_n.addWidget(widget.spin_top_n)
    ner_extra_layout.addLayout(hbox_top_n)

    hbox_filter = QHBoxLayout()
    lbl_filter = QLabel("Entity Filter:")
    lbl_filter.setStyleSheet(f"font-size: 11px; color: {P.SLATE_500};")
    widget.combo_ner_filter = QComboBox()
    widget.combo_ner_filter.addItem("All Categories", "ALL")
    widget.combo_ner_filter.addItem("Persons (PER)", "Person")
    widget.combo_ner_filter.addItem("Organizations (ORG)", "Organization")
    widget.combo_ner_filter.addItem("Locations (LOC)", "Location")
    widget.combo_ner_filter.addItem("Misc (MISC)", "Misc")
    filter_idx = widget.combo_ner_filter.findData(widget.ner_filter)
    if filter_idx >= 0:
        widget.combo_ner_filter.setCurrentIndex(filter_idx)
    widget.combo_ner_filter.currentIndexChanged.connect(widget._on_ner_settings_changed)
    hbox_filter.addWidget(lbl_filter)
    hbox_filter.addWidget(widget.combo_ner_filter)
    ner_extra_layout.addLayout(hbox_filter)

    widget.box_filters.layout().addWidget(widget.ner_extra_widget)

    gui.spin(
        widget.box_filters, widget, "min_occurrence",
        minv=1, maxv=1000, step=1,
        label="Min occurrences:",
        callback=widget._debounce_reprocess
    )

    top_row = QHBoxLayout()
    top_row.addWidget(QLabel("Show:"))
    widget.combo_top_mode = QComboBox()
    widget.combo_top_mode.addItem("All", "ALL")
    widget.combo_top_mode.addItem("Top N", "TOP_N")
    widget.combo_top_mode.addItem("Top %", "TOP_PCT")
    idx_tm = widget.combo_top_mode.findData(widget.top_filter_mode)
    if idx_tm >= 0:
        widget.combo_top_mode.setCurrentIndex(idx_tm)
    widget.combo_top_mode.currentIndexChanged.connect(widget._on_top_filter_changed)
    top_row.addWidget(widget.combo_top_mode, 1)

    widget.spin_top_filter = QSpinBox()
    widget.spin_top_filter.setRange(1, 500)
    widget.spin_top_filter.setValue(int(widget.top_filter_val))
    widget.spin_top_filter.valueChanged.connect(widget._on_top_filter_changed)
    top_row.addWidget(widget.spin_top_filter)
    widget.box_filters.layout().addLayout(top_row)
    widget._update_top_filter_controls()

    box_legend = gui.widgetBox(widget.sidebar, "Tracked Series")
    widget.legend_layout = QVBoxLayout()
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.NoFrame)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    legend_container = QWidget()
    legend_container.setLayout(widget.legend_layout)
    scroll.setWidget(legend_container)
    box_legend.layout().addWidget(scroll)

    widget.main_h_layout.addWidget(widget.sidebar)

    template_path = os.path.join(os.path.dirname(__file__), "template.html")
    with open(template_path, "r", encoding="utf-8") as f:
        html_content = f.read()

    widget.webview = QWebEngineView()
    widget._page = BridgeWebPage(widget.webview, on_bridge_url=widget._handle_bridge_url)
    widget.webview.setPage(widget._page)
    widget.webview.setHtml(html_content)
    widget.webview.loadFinished.connect(widget._on_load_finished)
    widget.main_h_layout.addWidget(widget.webview)

    widget._update_controls_visibility()
