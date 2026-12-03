from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QProgressBar, QTableWidget,
    QHeaderView, QAbstractItemView, QFrame, QStackedWidget
)
from AnyQt.QtCore import Qt
from Orange.widgets import gui
from .toggle_dropdown import ToggleDropdown

def build_topic_network_ui(w):
    w.controlArea.layout().setContentsMargins(8, 8, 8, 8)

    w.main_h_layout = QHBoxLayout()
    w.controlArea.layout().addLayout(w.main_h_layout)

    w.sidebar = QWidget()
    w.sidebar_layout = QVBoxLayout()
    w.sidebar_layout.setContentsMargins(0, 0, 8, 0)
    w.sidebar.setLayout(w.sidebar_layout)
    w.sidebar.setMinimumWidth(280)
    w.sidebar.setMaximumWidth(340)

    box_mode = gui.widgetBox(w.sidebar, "Query Mode")
    gui.radioButtons(
        box_mode, w, "query_mode",
        ["Proximity (k-Hop)", "Shortest Path", "Top Connections"],
        callback=w._on_param_changed
    )

    w.box_nodes = gui.widgetBox(w.sidebar, "Node Selection")

    lbl_start = QLabel("Start Node:")
    lbl_start.setStyleSheet("font-weight: bold; font-size: 11px; color: #334155; margin-top: 2px;")
    w.box_nodes.layout().addWidget(lbl_start)

    w.btn_choose_start = QPushButton("Select Start Node...")
    w.btn_choose_start.setStyleSheet("""
        QPushButton {
            padding: 6px 10px;
            border: 1px solid #cbd5e1;
            border-radius: 6px;
            background: #ffffff;
            text-align: left;
            font-weight: bold;
            color: #1e293b;
        }
        QPushButton:hover {
            background: #f8fafc;
            border-color: #94a3b8;
        }
    """)
    w.btn_choose_start.clicked.connect(w._open_start_node_selector)
    w.box_nodes.layout().addWidget(w.btn_choose_start)

    w.box_finish_container = gui.widgetBox(w.box_nodes)
    lbl_finish = QLabel("Finish Node:")
    lbl_finish.setStyleSheet("font-weight: bold; font-size: 11px; color: #334155; margin-top: 4px;")
    w.box_finish_container.layout().addWidget(lbl_finish)

    w.btn_choose_finish = QPushButton("Select Finish Node...")
    w.btn_choose_finish.setStyleSheet("""
        QPushButton {
            padding: 6px 10px;
            border: 1px solid #cbd5e1;
            border-radius: 6px;
            background: #ffffff;
            text-align: left;
            font-weight: bold;
            color: #1e293b;
        }
        QPushButton:hover {
            background: #f8fafc;
            border-color: #94a3b8;
        }
    """)
    w.btn_choose_finish.clicked.connect(w._open_finish_node_selector)
    w.box_finish_container.layout().addWidget(w.btn_choose_finish)

    box_scope = gui.widgetBox(w.sidebar, "Node Type Filters")

    lbl_inc = QLabel("Included Nodes (Traversal):")
    lbl_inc.setStyleSheet("font-size: 11px; color: #475569;")
    box_scope.layout().addWidget(lbl_inc)

    w.dropdown_included = ToggleDropdown(selected=w.included_types)
    w.dropdown_included.changed.connect(w._on_included_types_changed)
    box_scope.layout().addWidget(w.dropdown_included)

    w.box_output_filter = gui.widgetBox(box_scope)
    w.lbl_out = QLabel("Output Nodes (Target Filter):")
    w.lbl_out.setStyleSheet("font-size: 11px; color: #475569; margin-top: 6px;")
    w.box_output_filter.layout().addWidget(w.lbl_out)

    w.dropdown_output = ToggleDropdown(selected=w.output_types)
    w.dropdown_output.changed.connect(w._on_output_types_changed)
    w.box_output_filter.layout().addWidget(w.dropdown_output)

    w.box_agg = gui.widgetBox(w.sidebar, "Output Grouping")
    gui.radioButtons(
        w.box_agg, w, "output_aggregation",
        ["Raw Connections (Edges)", "Merge by Target Nodes"],
        callback=w._on_param_changed
    )

    w.box_params = gui.widgetBox(w.sidebar, "Query Parameters")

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
    w.header_frame.setStyleSheet("""
        QFrame {
            background-color: #ffffff;
            border: 1px solid #e2e8f0;
            border-radius: 6px;
            padding: 6px 12px;
        }
    """)
    header_layout = QHBoxLayout(w.header_frame)
    header_layout.setContentsMargins(4, 4, 4, 4)

    w.lbl_status = QLabel("No corpus connected.")
    w.lbl_status.setStyleSheet("color: #334155; font-size: 12px; font-weight: bold;")
    header_layout.addWidget(w.lbl_status)
    header_layout.addStretch()

    w.progress_bar = QProgressBar()
    w.progress_bar.setRange(0, 100)
    w.progress_bar.setValue(0)
    w.progress_bar.setTextVisible(False)
    w.progress_bar.setFixedHeight(14)
    w.progress_bar.setFixedWidth(160)
    w.progress_bar.setStyleSheet("""
        QProgressBar {
            border: 1px solid #cbd5e1;
            border-radius: 4px;
            background-color: #f1f5f9;
        }
        QProgressBar::chunk {
            background-color: #ea580c;
            border-radius: 3px;
        }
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
    w.results_table.setStyleSheet("""
        QTableWidget {
            border: 1px solid #cbd5e1;
            border-radius: 6px;
            background-color: #ffffff;
            gridline-color: #f1f5f9;
        }
        QTableWidget::item:selected {
            background-color: #ffedd5;
            color: #7c2d12;
        }
        QHeaderView::section {
            background-color: #f8fafc;
            color: #475569;
            font-weight: bold;
            padding: 6px;
            border: none;
            border-bottom: 1px solid #cbd5e1;
        }
    """)

    w.results_stack.addWidget(w.results_table)

    w.loading_widget = QWidget()
    loading_layout = QVBoxLayout(w.loading_widget)
    loading_layout.setAlignment(Qt.AlignCenter)
    w.lbl_loading = QLabel("Calculating relationships in background...")
    w.lbl_loading.setStyleSheet("font-size: 14px; font-weight: bold; color: #ea580c;")
    loading_layout.addWidget(w.lbl_loading)
    w.results_stack.addWidget(w.loading_widget)

    w.content_layout.addWidget(w.results_stack, 1)
    w.main_h_layout.addWidget(w.content_widget, 1)
