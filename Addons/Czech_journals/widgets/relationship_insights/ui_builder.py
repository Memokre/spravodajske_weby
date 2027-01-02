from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QProgressBar, QTableWidget,
    QHeaderView, QAbstractItemView, QFrame, QStackedWidget
)
from AnyQt.QtCore import Qt
from Orange.widgets import gui
from .toggle_dropdown import ToggleDropdown
from Addons.Czech_journals.widgets.common.style import P, build_card

def build_relationship_insights_ui(w):
    w.controlArea.layout().setContentsMargins(8, 8, 8, 8)

    w.main_h_layout = QHBoxLayout()
    w.controlArea.layout().addLayout(w.main_h_layout)

    w.sidebar = QWidget()
    w.sidebar_layout = QVBoxLayout()
    w.sidebar_layout.setContentsMargins(0, 0, 8, 0)
    w.sidebar.setLayout(w.sidebar_layout)
    w.sidebar.setMinimumWidth(275)
    w.sidebar.setMaximumWidth(310)

    box_mode, _ = build_card("Query Mode", w.sidebar)
    w.sidebar_layout.addWidget(box_mode)
    gui.radioButtons(
        box_mode, w, "query_mode",
        ["Proximity (k-Hop)", "Shortest Path", "Top Connections"],
        callback=w._on_param_changed
    )

    w.box_nodes, nodes_layout = build_card("Node Selection", w.sidebar)
    w.sidebar_layout.addWidget(w.box_nodes)

    lbl_start = QLabel("Start Node:")
    lbl_start.setStyleSheet(f"font-weight: bold; font-size: 11px; color: {P.SLATE_500}; margin-top: 2px;")
    w.box_nodes.layout().addWidget(lbl_start)

    w.btn_choose_start = QPushButton("Select Start Node...")
    w.btn_choose_start.setStyleSheet(f"""
        QPushButton {{
            padding: 6px 10px;
            border: 1px solid {P.SLATE_300};
            border-radius: 6px;
            background: {P.WHITE};
            text-align: left;
            font-weight: bold;
            color: {P.SLATE_800};
        }}
        QPushButton:hover {{
            background: {P.SLATE_100};
            border-color: {P.SLATE_300};
        }}
    """)
    w.btn_choose_start.clicked.connect(w._open_start_node_selector)
    w.box_nodes.layout().addWidget(w.btn_choose_start)

    w.box_finish_container = gui.widgetBox(w.box_nodes)
    lbl_finish = QLabel("Finish Node:")
    lbl_finish.setStyleSheet(f"font-weight: bold; font-size: 11px; color: {P.SLATE_500}; margin-top: 4px;")
    w.box_finish_container.layout().addWidget(lbl_finish)

    w.btn_choose_finish = QPushButton("Select Finish Node...")
    w.btn_choose_finish.setStyleSheet(f"""
        QPushButton {{
            padding: 6px 10px;
            border: 1px solid {P.SLATE_300};
            border-radius: 6px;
            background: {P.WHITE};
            text-align: left;
            font-weight: bold;
            color: {P.SLATE_800};
        }}
        QPushButton:hover {{
            background: {P.SLATE_100};
            border-color: {P.SLATE_300};
        }}
    """)
    w.btn_choose_finish.clicked.connect(w._open_finish_node_selector)
    w.box_finish_container.layout().addWidget(w.btn_choose_finish)

    box_scope, scope_layout = build_card("Node Type Filters", w.sidebar)
    w.sidebar_layout.addWidget(box_scope)

    lbl_inc = QLabel("Included Nodes (Traversal):")
    lbl_inc.setStyleSheet(f"font-size: 11px; color: {P.SLATE_500};")
    scope_layout.addWidget(lbl_inc)

    w.dropdown_included = ToggleDropdown(selected=w.included_types)
    w.dropdown_included.changed.connect(w._on_included_types_changed)
    scope_layout.addWidget(w.dropdown_included)

    w.box_output_filter = gui.widgetBox(box_scope)
    w.lbl_out = QLabel("Output Nodes (Target Filter):")
    w.lbl_out.setStyleSheet(f"font-size: 11px; color: {P.SLATE_500}; margin-top: 6px;")
    w.box_output_filter.layout().addWidget(w.lbl_out)

    w.dropdown_output = ToggleDropdown(selected=w.output_types)
    w.dropdown_output.changed.connect(w._on_output_types_changed)
    w.box_output_filter.layout().addWidget(w.dropdown_output)

    w.box_agg, _ = build_card("Output Grouping", w.sidebar)
    w.sidebar_layout.addWidget(w.box_agg)
    gui.radioButtons(
        w.box_agg, w, "output_aggregation",
        ["Raw Connections (Edges)", "Merge by Target Nodes"],
        callback=w._on_param_changed
    )

    w.box_params, _ = build_card(
        "Query Parameters",
        w.sidebar,
        help_text=(
            "Max Hops: degrees of separation from Start Node.\n"
            "Min Co-occurrence Weight: minimum shared occurrences to form an edge.\n"
            "Topic Prob Threshold: minimum document-topic weight included in the graph."
        ),
    )
    w.sidebar_layout.addWidget(w.box_params)

    w.box_hops = gui.widgetBox(w.box_params)
    gui.spin(
        w.box_hops, w, "hop_count", 1, 5, 1,
        label="Max Hops:",
        callback=w._on_param_changed
    )

    w.box_paths = gui.widgetBox(w.box_params)
    gui.spin(
        w.box_paths, w, "top_paths", 1, 20, 1,
        label="Top Shortest Paths:",
        callback=w._on_param_changed
    )
    gui.checkBox(
        w.box_paths, w, "unique_traversal_nodes",
        "Unique intermediate nodes per path",
        callback=w._on_param_changed
    )

    w.box_topk = gui.widgetBox(w.box_params)
    gui.spin(
        w.box_topk, w, "top_k", 5, 10000, 5,
        label="Top Connections Limit:",
        callback=w._on_param_changed
    )

    gui.spin(
        w.box_params, w, "min_weight", 1, 1000, 1,
        label="Min Co-occurrence Weight:",
        callback=w._on_param_changed
    )

    gui.doubleSpin(
        w.box_params, w, "topic_prob_threshold", 0.0, 1.0, 0.05,
        label="Topic Prob Threshold:",
        callback=w._on_prob_threshold_changed
    )

    w.sidebar_layout.addStretch()

    w.btn_calculate = QPushButton("CALCULATE RELATIONSHIPS")
    w.btn_calculate.clicked.connect(w.execute_query)
    w.sidebar_layout.addWidget(w.btn_calculate)

    w.main_h_layout.addWidget(w.sidebar)

    w.content_widget = QWidget()
    w.content_layout = QVBoxLayout(w.content_widget)
    w.content_layout.setContentsMargins(8, 0, 0, 0)
    w.content_layout.setSpacing(8)

    w.header_frame = QFrame()
    w.header_frame.setStyleSheet(f"""
        QFrame {{
            background-color: {P.WHITE};
            border: 1px solid {P.SLATE_200};
            border-radius: 6px;
            padding: 6px 12px;
        }}
    """)
    header_layout = QHBoxLayout(w.header_frame)
    header_layout.setContentsMargins(4, 4, 4, 4)

    w.lbl_status = QLabel("No corpus connected.")
    w.lbl_status.setStyleSheet(f"color: {P.SLATE_500}; font-size: 12px; font-weight: bold;")
    header_layout.addWidget(w.lbl_status)
    header_layout.addStretch()

    w.progress_bar = QProgressBar()
    w.progress_bar.setRange(0, 100)
    w.progress_bar.setValue(0)
    w.progress_bar.setTextVisible(False)
    w.progress_bar.setFixedHeight(14)
    w.progress_bar.setFixedWidth(160)
    w.progress_bar.setStyleSheet(f"""
        QProgressBar {{
            border: 1px solid {P.SLATE_300};
            border-radius: 4px;
            background-color: {P.SLATE_100};
        }}
        QProgressBar::chunk {{
            background-color: {P.ACCENT};
            border-radius: 3px;
        }}
    """)
    w.progress_bar.hide()
    header_layout.addWidget(w.progress_bar)

    w.content_layout.addWidget(w.header_frame)

    w.results_stack = QStackedWidget()

    w.results_table = QTableWidget()
    w.results_table.setColumnCount(8)
    w.results_table.setHorizontalHeaderLabels([
        "Source", "Type", "Target", "Type", "Weight", "Hop", "Articles", "Sample Title"
    ])
    w.results_table.setSelectionBehavior(QAbstractItemView.SelectRows)
    w.results_table.setSelectionMode(QAbstractItemView.ExtendedSelection)
    w.results_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    w.results_table.itemSelectionChanged.connect(w._on_results_selection_changed)
    w.results_table.setAlternatingRowColors(True)
    w.results_table.setSortingEnabled(True)
    w.results_table.setStyleSheet(f"""
        QTableWidget {{
            border: 1px solid {P.SLATE_300};
            border-radius: 6px;
            background-color: {P.WHITE};
            gridline-color: {P.SLATE_100};
        }}
        QTableWidget::item:selected {{
            background-color: {P.WARNING_BG};
            color: {P.AMBER_700};
        }}
        QHeaderView::section {{
            background-color: {P.SLATE_100};
            color: {P.SLATE_500};
            font-weight: bold;
            padding: 6px;
            border: none;
            border-bottom: 1px solid {P.SLATE_300};
        }}
    """)

    w.results_stack.addWidget(w.results_table)

    w.loading_widget = QWidget()
    loading_layout = QVBoxLayout(w.loading_widget)
    loading_layout.setAlignment(Qt.AlignCenter)
    w.lbl_loading = QLabel("Calculating relationships in background...")
    w.lbl_loading.setStyleSheet(f"font-size: 14px; font-weight: bold; color: {P.ACCENT};")
    loading_layout.addWidget(w.lbl_loading)
    w.results_stack.addWidget(w.loading_widget)

    w.content_layout.addWidget(w.results_stack, 1)
    w.main_h_layout.addWidget(w.content_widget, 1)
