import os
from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
    QScrollArea, QFrame, QSpinBox, QPushButton
)
from AnyQt.QtCore import Qt
from AnyQt.QtWebEngineWidgets import QWebEngineView
from Orange.widgets import gui
from Addons.Czech_journals.widgets.common.web_utils import BridgeWebPage
from Addons.Czech_journals.widgets.common.style import P, build_card, style_combo, style_button_secondary


def build_overtime_ui(widget):
    widget.resize(1150, 620)
    widget.controlArea.layout().setContentsMargins(8, 8, 8, 8)

    widget.main_h_layout = QHBoxLayout()
    widget.controlArea.layout().addLayout(widget.main_h_layout)

    widget.sidebar = QWidget()
    widget.sidebar_layout = QVBoxLayout()
    widget.sidebar_layout.setContentsMargins(0, 0, 8, 0)
    widget.sidebar_layout.setSpacing(6)
    widget.sidebar.setLayout(widget.sidebar_layout)
    widget.sidebar.setMinimumWidth(275)
    widget.sidebar.setMaximumWidth(310)

    controls_scroll = QScrollArea()
    controls_scroll.setWidgetResizable(True)
    controls_scroll.setFrameShape(QFrame.NoFrame)
    controls_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    controls_body = QWidget()
    controls_layout = QVBoxLayout(controls_body)
    controls_layout.setContentsMargins(0, 0, 4, 0)
    controls_layout.setSpacing(6)
    controls_scroll.setWidget(controls_body)
    widget.sidebar_layout.addWidget(controls_scroll, 1)

    box_target, target_layout = build_card("Timeline Metric", controls_body)
    controls_layout.addWidget(box_target)
    widget.combo_target = QComboBox()
    style_combo(widget.combo_target)
    widget.combo_target.currentIndexChanged.connect(widget._on_target_changed)
    target_layout.addWidget(widget.combo_target)

    widget.y_metric_widget = QWidget()
    y_metric_layout = QHBoxLayout(widget.y_metric_widget)
    y_metric_layout.setContentsMargins(0, 4, 0, 0)
    y_metric_layout.addWidget(QLabel("Y-Axis:"))
    widget.combo_y_metric = QComboBox()
    style_combo(widget.combo_y_metric)
    widget.combo_y_metric.currentIndexChanged.connect(widget._on_y_metric_changed)
    y_metric_layout.addWidget(widget.combo_y_metric, 1)
    target_layout.addWidget(widget.y_metric_widget)

    box_visual, _ = build_card("Visual Type", controls_body)
    controls_layout.addWidget(box_visual)
    gui.radioButtons(
        box_visual, widget, "visual_type",
        btnLabels=["Lines", "Stacked", "Columns"],
        orientation=Qt.Horizontal,
        callback=widget._update_chart
    )

    box_time, _ = build_card("Time Window", controls_body)
    controls_layout.addWidget(box_time)
    gui.radioButtons(
        box_time, widget, "time_mode",
        btnLabels=["Daily", "Weekly"],
        orientation=Qt.Horizontal,
        callback=widget._update_chart
    )

    widget.box_filters, _ = build_card("Configuration", controls_body)
    controls_layout.addWidget(widget.box_filters)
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

    controls_layout.addStretch(1)

    box_legend, legend_card_layout = build_card("Tracked Series", widget.sidebar, padding=8)
    widget.sidebar_layout.addWidget(box_legend, 1)

    legend_btns = QHBoxLayout()
    legend_btns.setContentsMargins(0, 0, 0, 2)
    legend_btns.setSpacing(4)
    legend_btns.addStretch(1)
    widget.btn_series_all = QPushButton("ALL")
    style_button_secondary(widget.btn_series_all)
    widget.btn_series_all.setFixedHeight(22)
    widget.btn_series_all.clicked.connect(widget._select_all_series)
    legend_btns.addWidget(widget.btn_series_all)
    widget.btn_series_none = QPushButton("NONE")
    style_button_secondary(widget.btn_series_none)
    widget.btn_series_none.setFixedHeight(22)
    widget.btn_series_none.clicked.connect(widget._select_none_series)
    legend_btns.addWidget(widget.btn_series_none)
    legend_card_layout.addLayout(legend_btns)

    widget.legend_layout = QVBoxLayout()
    widget.legend_layout.setContentsMargins(0, 0, 0, 0)
    widget.legend_layout.setSpacing(2)
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.NoFrame)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    legend_container = QWidget()
    legend_container.setLayout(widget.legend_layout)
    scroll.setWidget(legend_container)
    legend_card_layout.addWidget(scroll, 1)

    widget.main_h_layout.addWidget(widget.sidebar)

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
    widget.main_h_layout.addWidget(widget.webview)

    widget._update_controls_visibility()
