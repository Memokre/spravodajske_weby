import os
from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
    QScrollArea, QFrame, QSpinBox, QPushButton, QDateEdit
)
from AnyQt.QtCore import Qt, QDate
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

    widget.custom_col_widget = QWidget()
    custom_col_layout = QHBoxLayout(widget.custom_col_widget)
    custom_col_layout.setContentsMargins(0, 4, 0, 0)
    custom_col_layout.addWidget(QLabel("Column:"))
    widget.combo_custom_col = QComboBox()
    style_combo(widget.combo_custom_col)
    widget.combo_custom_col.currentIndexChanged.connect(widget._on_custom_col_changed)
    custom_col_layout.addWidget(widget.combo_custom_col, 1)
    widget.custom_col_widget.hide()
    target_layout.addWidget(widget.custom_col_widget)

    widget.y_metric_widget = QWidget()
    y_metric_layout = QHBoxLayout(widget.y_metric_widget)
    y_metric_layout.setContentsMargins(0, 4, 0, 0)
    y_metric_layout.addWidget(QLabel("Y-Axis:"))
    widget.combo_y_metric = QComboBox()
    style_combo(widget.combo_y_metric)
    widget.combo_y_metric.currentIndexChanged.connect(widget._on_y_metric_changed)
    y_metric_layout.addWidget(widget.combo_y_metric, 1)
    target_layout.addWidget(widget.y_metric_widget)

    box_display, display_layout = build_card("Display", controls_body)
    controls_layout.addWidget(box_display)
    display_row = QHBoxLayout()
    display_row.setContentsMargins(0, 0, 0, 0)
    display_row.setSpacing(6)
    widget.combo_visual = QComboBox()
    style_combo(widget.combo_visual)
    for label, idx_val in (("Lines", 0), ("Stacked", 1), ("Columns", 2)):
        widget.combo_visual.addItem(label, idx_val)
    v_idx = widget.combo_visual.findData(int(widget.visual_type))
    if v_idx >= 0:
        widget.combo_visual.setCurrentIndex(v_idx)
    widget.combo_visual.currentIndexChanged.connect(widget._on_visual_type_changed)
    display_row.addWidget(widget.combo_visual, 1)

    widget.combo_time = QComboBox()
    style_combo(widget.combo_time)
    for label, key in (
        ("1 Hour", "1h"),
        ("4 Hours", "4h"),
        ("12 Hours", "12h"),
        ("Daily", "1d"),
        ("Weekly", "1w"),
        ("Monthly", "1m"),
    ):
        widget.combo_time.addItem(label, key)
    t_idx = widget.combo_time.findData(widget.time_granularity)
    if t_idx >= 0:
        widget.combo_time.setCurrentIndex(t_idx)
    widget.combo_time.currentIndexChanged.connect(widget._on_time_granularity_changed)
    display_row.addWidget(widget.combo_time, 1)
    display_layout.addLayout(display_row)

    range_row = QHBoxLayout()
    range_row.setContentsMargins(0, 4, 0, 0)
    range_row.setSpacing(6)
    widget.combo_range = QComboBox()
    style_combo(widget.combo_range)
    for label, key in (
        ("All Time", "ALL"),
        ("Last N Frames", "LAST_FRAMES"),
        ("Last N Days", "LAST_DAYS"),
        ("Last N Weeks", "LAST_WEEKS"),
        ("Custom (From–To)", "CUSTOM"),
    ):
        widget.combo_range.addItem(label, key)
    r_idx = widget.combo_range.findData(widget.range_mode)
    if r_idx >= 0:
        widget.combo_range.setCurrentIndex(r_idx)
    widget.combo_range.currentIndexChanged.connect(widget._on_range_changed)
    range_row.addWidget(widget.combo_range, 1)

    widget.spin_range_n = QSpinBox()
    widget.spin_range_n.setRange(1, 10000)
    widget.spin_range_n.setValue(int(widget.range_n))
    widget.spin_range_n.valueChanged.connect(widget._on_range_changed)
    widget.spin_range_n.setFixedWidth(68)
    range_row.addWidget(widget.spin_range_n)
    display_layout.addLayout(range_row)

    widget.custom_range_widget = QWidget()
    custom_range_lay = QHBoxLayout(widget.custom_range_widget)
    custom_range_lay.setContentsMargins(0, 2, 0, 0)
    custom_range_lay.setSpacing(4)
    widget.date_from = QDateEdit()
    widget.date_from.setCalendarPopup(True)
    widget.date_from.setDisplayFormat("yyyy-MM-dd")
    widget.date_from.setDate(QDate.currentDate().addDays(-30))
    widget.date_from.dateChanged.connect(widget._on_range_changed)
    widget.date_to = QDateEdit()
    widget.date_to.setCalendarPopup(True)
    widget.date_to.setDisplayFormat("yyyy-MM-dd")
    widget.date_to.setDate(QDate.currentDate())
    widget.date_to.dateChanged.connect(widget._on_range_changed)
    custom_range_lay.addWidget(widget.date_from, 1)
    custom_range_lay.addWidget(QLabel("–"))
    custom_range_lay.addWidget(widget.date_to, 1)
    display_layout.addWidget(widget.custom_range_widget)
    widget._update_range_controls()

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

    box_legend, legend_card_layout = build_card("", widget.sidebar, padding=8)
    widget.sidebar_layout.addWidget(box_legend, 1)

    legend_btns = QHBoxLayout()
    legend_btns.setContentsMargins(0, 0, 0, 2)
    legend_btns.setSpacing(4)
    lbl_tracked = QLabel("Tracked Series")
    lbl_tracked.setStyleSheet(f"font-weight: bold; font-size: 12px; color: {P.SLATE_800};")
    legend_btns.addWidget(lbl_tracked)
    legend_btns.addStretch(1)
    widget.btn_series_all = QPushButton("ALL")
    style_button_secondary(widget.btn_series_all, font_size=11)
    widget.btn_series_all.setMinimumHeight(24)
    widget.btn_series_all.clicked.connect(widget._select_all_series)
    legend_btns.addWidget(widget.btn_series_all)
    widget.btn_series_none = QPushButton("NONE")
    style_button_secondary(widget.btn_series_none, font_size=11)
    widget.btn_series_none.setMinimumHeight(24)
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
