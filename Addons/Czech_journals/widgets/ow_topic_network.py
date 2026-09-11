from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QProgressBar, QTableWidget, QTableWidgetItem,
    QHeaderView, QAbstractItemView, QFrame, QStackedWidget
)
from AnyQt.QtCore import Qt

from Orange.widgets.widget import OWWidget, Input, Output, Msg
from Orange.widgets.settings import Setting
from Orange.widgets import gui
from Orange.data import Table

try:
    from orangecontrib.text.corpus import Corpus
except ImportError:
    Corpus = Table

from .topic_network.relationship_engine import (
    RelationshipIndexWorker,
    QueryExecutionWorker,
    build_orange_outputs,
    aggregate_by_target
)
from .topic_network.node_selector_dialog import (
    NodeSelectorDialog,
    NumericTableWidgetItem
)
from .topic_network.toggle_dropdown import ToggleDropdown

class OWTopicNetwork(OWWidget):
    name = "Relationship Explorer"
    help = "widgets/relationship_explorer"
    description = "Explore entity and topic relationships, proximity hops, and shortest paths without canvas overhead."
    icon = "icons/relationship_explorer.svg"
    priority = 76
    category = "Czech Journals"

    want_main_area = False
    resizing_enabled = True

    query_mode = Setting(0)
    output_aggregation = Setting(0)
    start_node = Setting("")
    finish_node = Setting("")
    hop_count = Setting(1)
    min_weight = Setting(1)
    top_k = Setting(50)
    top_paths = Setting(5)
    unique_traversal_nodes = Setting(False)
    included_types = Setting(["Topic", "Person", "Organization", "Location", "Misc", "Source", "Article"])
    output_types = Setting(["Topic", "Person", "Organization", "Location", "Misc", "Source", "Article"])
    topic_prob_threshold = Setting(0.1)

    class Inputs:
        data = Input("Corpus", Corpus) if Corpus else None

    class Outputs:
        visualizer_table = Output("Visualizer Table", Table)
        selected_corpus = Output("Selected Corpus", Corpus) if Corpus else None

    class Warning(OWWidget.Warning):
        no_data = Msg("No valid entities or topics found in the Corpus.")
        no_path = Msg("No connecting path found between selected nodes.")
        no_node = Msg("Selected start node is not present in the graph.")

    def __init__(self):
        super().__init__()
        self.corpus = None
        self.graph = None
        self.node_catalog = {}
        self.index_worker = None
        self.query_worker = None
        self.current_results = []
        self._is_pending = False

        self.resize(1150, 680)
        self.controlArea.layout().setContentsMargins(8, 8, 8, 8)

        self.main_h_layout = QHBoxLayout()
        self.controlArea.layout().addLayout(self.main_h_layout)

        self.sidebar = QWidget()
        self.sidebar_layout = QVBoxLayout()
        self.sidebar_layout.setContentsMargins(0, 0, 8, 0)
        self.sidebar.setLayout(self.sidebar_layout)
        self.sidebar.setMinimumWidth(280)
        self.sidebar.setMaximumWidth(340)

        box_mode = gui.widgetBox(self.sidebar, "Query Mode")
        gui.radioButtons(
            box_mode, self, "query_mode",
            ["Proximity (k-Hop)", "Shortest Path", "Top Connections"],
            callback=self._on_param_changed
        )

        self.box_nodes = gui.widgetBox(self.sidebar, "Node Selection")

        lbl_start = QLabel("Start Node:")
        lbl_start.setStyleSheet("font-weight: bold; font-size: 11px; color: #334155; margin-top: 2px;")
        self.box_nodes.layout().addWidget(lbl_start)

        self.btn_choose_start = QPushButton("Select Start Node...")
        self.btn_choose_start.setStyleSheet("""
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
        self.btn_choose_start.clicked.connect(self._open_start_node_selector)
        self.box_nodes.layout().addWidget(self.btn_choose_start)

        self.box_finish_container = gui.widgetBox(self.box_nodes)
        lbl_finish = QLabel("Finish Node:")
        lbl_finish.setStyleSheet("font-weight: bold; font-size: 11px; color: #334155; margin-top: 4px;")
        self.box_finish_container.layout().addWidget(lbl_finish)

        self.btn_choose_finish = QPushButton("Select Finish Node...")
        self.btn_choose_finish.setStyleSheet("""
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
        self.btn_choose_finish.clicked.connect(self._open_finish_node_selector)
        self.box_finish_container.layout().addWidget(self.btn_choose_finish)

        box_scope = gui.widgetBox(self.sidebar, "Node Type Filters")

        lbl_inc = QLabel("Included Nodes (Traversal):")
        lbl_inc.setStyleSheet("font-size: 11px; color: #475569;")
        box_scope.layout().addWidget(lbl_inc)

        self.dropdown_included = ToggleDropdown(selected=self.included_types)
        self.dropdown_included.changed.connect(self._on_included_types_changed)
        box_scope.layout().addWidget(self.dropdown_included)

        self.box_output_filter = gui.widgetBox(box_scope)
        self.lbl_out = QLabel("Output Nodes (Target Filter):")
        self.lbl_out.setStyleSheet("font-size: 11px; color: #475569; margin-top: 6px;")
        self.box_output_filter.layout().addWidget(self.lbl_out)

        self.dropdown_output = ToggleDropdown(selected=self.output_types)
        self.dropdown_output.changed.connect(self._on_output_types_changed)
        self.box_output_filter.layout().addWidget(self.dropdown_output)

        self.box_agg = gui.widgetBox(self.sidebar, "Output Grouping")
        gui.radioButtons(
            self.box_agg, self, "output_aggregation",
            ["Raw Connections (Edges)", "Merge by Target Nodes"],
            callback=self._on_param_changed
        )

        self.box_params = gui.widgetBox(self.sidebar, "Query Parameters")

        self.box_hops = gui.widgetBox(self.box_params)
        gui.spin(
            self.box_hops, self, "hop_count", 1, 5, 1,
            label="Max Hops:",
            callback=self._on_param_changed
        )

        self.box_paths = gui.widgetBox(self.box_params)
        gui.spin(
            self.box_paths, self, "top_paths", 1, 20, 1,
            label="Top Shortest Paths:",
            callback=self._on_param_changed
        )
        gui.checkBox(
            self.box_paths, self, "unique_traversal_nodes",
            "Unique intermediate nodes per path",
            callback=self._on_param_changed
        )

        self.box_topk = gui.widgetBox(self.box_params)
        gui.spin(
            self.box_topk, self, "top_k", 5, 500, 5,
            label="Top Connections Limit:",
            callback=self._on_param_changed
        )

        gui.spin(
            self.box_params, self, "min_weight", 1, 1000, 1,
            label="Min Co-occurrence Weight:",
            callback=self._on_param_changed
        )

        gui.doubleSpin(
            self.box_params, self, "topic_prob_threshold", 0.0, 1.0, 0.05,
            label="Topic Prob Threshold:",
            callback=self._reindex_data
        )

        self.sidebar_layout.addStretch()

        self.btn_calculate = QPushButton("CALCULATE RELATIONSHIPS")
        self.btn_calculate.clicked.connect(self.execute_query)
        self.sidebar_layout.addWidget(self.btn_calculate)

        self.main_h_layout.addWidget(self.sidebar)

        self.content_widget = QWidget()
        self.content_layout = QVBoxLayout(self.content_widget)
        self.content_layout.setContentsMargins(8, 0, 0, 0)
        self.content_layout.setSpacing(8)

        self.header_frame = QFrame()
        self.header_frame.setStyleSheet("""
            QFrame {
                background-color: #ffffff;
                border: 1px solid #e2e8f0;
                border-radius: 6px;
                padding: 6px 12px;
            }
        """)
        header_layout = QHBoxLayout(self.header_frame)
        header_layout.setContentsMargins(4, 4, 4, 4)

        self.lbl_status = QLabel("No corpus connected.")
        self.lbl_status.setStyleSheet("color: #334155; font-size: 12px; font-weight: bold;")
        header_layout.addWidget(self.lbl_status)
        header_layout.addStretch()

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(14)
        self.progress_bar.setFixedWidth(160)
        self.progress_bar.setStyleSheet("""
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
        self.progress_bar.hide()
        header_layout.addWidget(self.progress_bar)

        self.content_layout.addWidget(self.header_frame)

        self.banner_frame = QFrame()
        self.banner_frame.setStyleSheet("""
            QFrame {
                background-color: #fff7ed;
                border: 1px solid #fdba74;
                border-radius: 6px;
                padding: 6px 12px;
            }
        """)
        banner_layout = QHBoxLayout(self.banner_frame)
        banner_layout.setContentsMargins(4, 4, 4, 4)
        self.lbl_banner = QLabel("Query changed, recalculate")
        self.lbl_banner.setStyleSheet("color: #c2410c; font-size: 12px; font-weight: bold;")
        banner_layout.addWidget(self.lbl_banner)
        banner_layout.addStretch()
        self.banner_frame.hide()
        self.content_layout.addWidget(self.banner_frame)

        self.results_stack = QStackedWidget()

        self.results_table = QTableWidget()
        self.results_table.setColumnCount(8)
        self.results_table.setHorizontalHeaderLabels([
            "Source", "Type", "Target", "Type", "Weight", "Hop", "Articles", "Sample Title"
        ])
        self.results_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.results_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.results_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.results_table.setAlternatingRowColors(True)
        self.results_table.setSortingEnabled(True)
        self.results_table.setStyleSheet("""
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

        self.results_stack.addWidget(self.results_table)

        self.loading_widget = QWidget()
        loading_layout = QVBoxLayout(self.loading_widget)
        loading_layout.setAlignment(Qt.AlignCenter)
        self.lbl_loading = QLabel("Calculating relationships in background...")
        self.lbl_loading.setStyleSheet("font-size: 14px; font-weight: bold; color: #ea580c;")
        loading_layout.addWidget(self.lbl_loading)
        self.results_stack.addWidget(self.loading_widget)

        self.content_layout.addWidget(self.results_stack, 1)
        self.main_h_layout.addWidget(self.content_widget, 1)

        self._update_visibility()
        self._update_button_labels()
        self._clear_pending()

    def _update_visibility(self):
        if self.query_mode == 0:
            self.box_nodes.show()
            self.btn_choose_start.show()
            self.box_finish_container.hide()
            self.box_hops.show()
            self.box_paths.hide()
            self.box_topk.hide()
            self.box_output_filter.show()
            self.box_agg.show()
        elif self.query_mode == 1:
            self.box_nodes.show()
            self.btn_choose_start.show()
            self.box_finish_container.show()
            self.box_hops.hide()
            self.box_paths.show()
            self.box_topk.hide()
            self.box_output_filter.hide()
            self.box_agg.hide()
        else:
            self.box_nodes.hide()
            self.box_hops.hide()
            self.box_paths.hide()
            self.box_topk.show()
            self.box_output_filter.show()
            self.box_agg.show()

    def _update_button_labels(self):
        if self.start_node:
            s_type = self.node_catalog.get(self.start_node, {}).get("type", "")
            badge = f" [{s_type}]" if s_type else ""
            display_name = self.start_node
            if len(display_name) > 34:
                display_name = display_name[:31] + "..."
            self.btn_choose_start.setText(f"{display_name}{badge}")
            self.btn_choose_start.setToolTip(self.start_node)
        else:
            self.btn_choose_start.setText("Select Start Node...")
            self.btn_choose_start.setToolTip("")

        if self.finish_node:
            f_type = self.node_catalog.get(self.finish_node, {}).get("type", "")
            badge = f" [{f_type}]" if f_type else ""
            display_name = self.finish_node
            if len(display_name) > 34:
                display_name = display_name[:31] + "..."
            self.btn_choose_finish.setText(f"{display_name}{badge}")
            self.btn_choose_finish.setToolTip(self.finish_node)
        else:
            self.btn_choose_finish.setText("Select Finish Node...")
            self.btn_choose_finish.setToolTip("")

    def _mark_pending(self):
        self._is_pending = True
        self.banner_frame.show()
        self.btn_calculate.setEnabled(True)
        self.btn_calculate.setStyleSheet("""
            QPushButton {
                padding: 10px 14px;
                border: none;
                border-radius: 6px;
                background-color: #ea580c;
                color: #ffffff;
                font-size: 12px;
                font-weight: bold;
                margin-top: 8px;
            }
            QPushButton:hover {
                background-color: #c2410c;
            }
        """)

    def _clear_pending(self):
        self._is_pending = False
        self.banner_frame.hide()
        self.btn_calculate.setEnabled(False)
        self.btn_calculate.setStyleSheet("""
            QPushButton {
                padding: 10px 14px;
                border: 1px solid #cbd5e1;
                border-radius: 6px;
                background-color: #e2e8f0;
                color: #94a3b8;
                font-size: 12px;
                font-weight: normal;
                margin-top: 8px;
            }
        """)

    def _on_param_changed(self):
        self._update_visibility()
        self._mark_pending()

    def _on_included_types_changed(self, types):
        self.included_types = types
        self.dropdown_output.set_available_options(self.included_types)
        self.output_types = self.dropdown_output.get_selected()
        self._mark_pending()

    def _on_output_types_changed(self, types):
        self.output_types = types
        self._mark_pending()

    def _open_start_node_selector(self):
        if not self.node_catalog:
            return
        dlg = NodeSelectorDialog(self.node_catalog, self.start_node, "Select Start Node", self)
        if dlg.exec_():
            sel = dlg.get_selected_node()
            if sel and sel != self.start_node:
                self.start_node = sel
                self._update_button_labels()
                self._mark_pending()

    def _open_finish_node_selector(self):
        if not self.node_catalog:
            return
        dlg = NodeSelectorDialog(self.node_catalog, self.finish_node, "Select Finish Node", self)
        if dlg.exec_():
            sel = dlg.get_selected_node()
            if sel and sel != self.finish_node:
                self.finish_node = sel
                self._update_button_labels()
                self._mark_pending()

    @Inputs.data
    def set_data(self, corpus):
        self.corpus = corpus
        self.Warning.clear()

        if corpus is None or len(corpus) == 0:
            self._cancel_workers()
            self.graph = None
            self.node_catalog = {}
            self.current_results = []
            self.results_table.setRowCount(0)
            self.lbl_status.setText("No corpus connected.")
            self._update_button_labels()
            self._clear_pending()
            self.Outputs.visualizer_table.send(None)
            self.Outputs.selected_corpus.send(None)
            return

        self._reindex_data()

    def _cancel_workers(self):
        if self.index_worker is not None and self.index_worker.isRunning():
            self.index_worker.cancel()
            self.index_worker.wait()
            self.index_worker = None

        if self.query_worker is not None and self.query_worker.isRunning():
            self.query_worker.wait()
            self.query_worker = None

    def _reindex_data(self):
        if self.corpus is None or len(self.corpus) == 0:
            return

        self._cancel_workers()
        self.lbl_status.setText("Indexing corpus relationships in background...")
        self.progress_bar.setValue(0)
        self.progress_bar.show()

        self.index_worker = RelationshipIndexWorker(self.corpus, self.topic_prob_threshold)
        self.index_worker.progress.connect(self._on_index_progress)
        self.index_worker.finished.connect(self._on_index_finished)
        self.index_worker.error.connect(self._on_index_error)
        self.index_worker.start()

    def _on_index_progress(self, pct):
        self.progress_bar.setValue(pct)

    def _on_index_error(self, err_msg):
        self.progress_bar.hide()
        self.lbl_status.setText(f"Indexing error: {err_msg}")

    def _on_index_finished(self, graph, node_catalog, corpus):
        self.progress_bar.hide()
        self.graph = graph
        self.node_catalog = node_catalog

        if not node_catalog or not graph or graph.number_of_nodes() == 0:
            self.Warning.no_data()
            self.lbl_status.setText("Corpus connected, but no entities or topics were extracted.")
            self.results_table.setRowCount(0)
            self.Outputs.visualizer_table.send(None)
            self.Outputs.selected_corpus.send(None)
            return

        if not self.start_node or self.start_node not in node_catalog:
            best_node = max(node_catalog.keys(), key=lambda k: node_catalog[k].get("degree", 0))
            self.start_node = best_node

        if not self.finish_node or self.finish_node not in node_catalog:
            candidates = [k for k in node_catalog.keys() if k != self.start_node]
            if candidates:
                self.finish_node = max(candidates, key=lambda k: node_catalog[k].get("degree", 0))

        self._update_button_labels()
        self.execute_query()

    def execute_query(self):
        self.Warning.no_path.clear()
        self.Warning.no_node.clear()

        if self.graph is None or not self.node_catalog:
            return

        if self.query_mode in (0, 1) and (not self.start_node or not self.graph.has_node(self.start_node)):
            self.Warning.no_node()
            self._on_query_finished([], None, None, None)
            return

        if self.query_mode == 1 and (not self.finish_node or not self.graph.has_node(self.finish_node)):
            self._on_query_finished([], None, None, None)
            return

        if self.query_worker is not None and self.query_worker.isRunning():
            return

        self._clear_pending()
        self.results_stack.setCurrentIndex(1)
        self.btn_calculate.setEnabled(False)

        self.query_worker = QueryExecutionWorker(
            self.query_mode,
            self.graph,
            self.node_catalog,
            self.start_node,
            self.finish_node,
            self.hop_count,
            self.min_weight,
            self.top_k,
            self.included_types,
            self.output_types,
            self.corpus,
            self.output_aggregation,
            top_paths=self.top_paths,
            unique_traversal_nodes=self.unique_traversal_nodes
        )
        self.query_worker.finished.connect(self._on_query_finished)
        self.query_worker.error.connect(self._on_query_error)
        self.query_worker.start()

    def _on_query_error(self, err_msg):
        self.results_stack.setCurrentIndex(0)
        self.lbl_status.setText(f"Query error: {err_msg}")
        self._mark_pending()

    def _on_query_finished(self, results, rel_table, sub_corpus, nodes_table=None):
        self.results_stack.setCurrentIndex(0)

        if self.query_mode == 1 and not results:
            self.Warning.no_path()

        self._render_results(results, rel_table, sub_corpus, nodes_table)
        self._clear_pending()

    def _render_results(self, results, rel_table, sub_corpus, nodes_table=None):
        self.current_results = results
        max_gui_rows = 500
        total_nodes = self.graph.number_of_nodes() if self.graph else 0
        total_edges = self.graph.number_of_edges() if self.graph else 0
        distinct_articles = set()

        self.results_table.setSortingEnabled(False)

        effective_agg = 0 if self.query_mode == 1 else self.output_aggregation
        if effective_agg == 1:
            agg_items = aggregate_by_target(results, self.output_types)
            display_results = agg_items[:max_gui_rows]

            self.results_table.setColumnCount(7)
            self.results_table.setHorizontalHeaderLabels([
                "Target Node", "Type", "Total Weight", "Min Hop", "Articles", "Connected Via", "Sample Title"
            ])
            tbl_header = self.results_table.horizontalHeader()
            tbl_header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
            tbl_header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
            tbl_header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
            tbl_header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
            tbl_header.setSectionResizeMode(4, QHeaderView.ResizeToContents)
            tbl_header.setSectionResizeMode(5, QHeaderView.ResizeToContents)
            tbl_header.setSectionResizeMode(6, QHeaderView.Stretch)

            self.results_table.setRowCount(len(display_results))

            for r_idx, item in enumerate(display_results):
                entity = str(item.get("entity", ""))
                etype = str(item.get("type", ""))
                tot_weight = int(item.get("total_weight", 0))
                min_hop = int(item.get("min_hop", 1))
                art_count = int(item.get("articles_count", 0))
                via = str(item.get("connected_via", ""))
                sample_title = str(item.get("sample_title", ""))
                sample_url = str(item.get("sample_url", ""))

                for a in item.get("article_indices", []):
                    distinct_articles.add(a)

                item_ent = QTableWidgetItem(entity)
                item_type = QTableWidgetItem(etype)
                item_w = NumericTableWidgetItem(tot_weight)
                item_h = NumericTableWidgetItem(min_hop)
                item_art = NumericTableWidgetItem(art_count)
                item_via = QTableWidgetItem(via)
                item_title = QTableWidgetItem(sample_title)

                if sample_url:
                    item_title.setToolTip(f"URL: {sample_url}")
                    item_title.setData(Qt.UserRole, sample_url)

                self.results_table.setItem(r_idx, 0, item_ent)
                self.results_table.setItem(r_idx, 1, item_type)
                self.results_table.setItem(r_idx, 2, item_w)
                self.results_table.setItem(r_idx, 3, item_h)
                self.results_table.setItem(r_idx, 4, item_art)
                self.results_table.setItem(r_idx, 5, item_via)
                self.results_table.setItem(r_idx, 6, item_title)

            self.results_table.setSortingEnabled(True)

            if len(agg_items) > max_gui_rows:
                self.lbl_status.setText(
                    f"Graph: {total_nodes:,} nodes | Found: {len(agg_items):,} unique target nodes (displaying top {max_gui_rows:,}) across {len(distinct_articles):,} articles"
                )
            else:
                self.lbl_status.setText(
                    f"Graph: {total_nodes:,} nodes | Found: {len(agg_items):,} unique target nodes across {len(distinct_articles):,} articles"
                )

        else:
            display_results = results[:max_gui_rows]
            if self.query_mode == 1:
                self.results_table.setColumnCount(9)
                self.results_table.setHorizontalHeaderLabels([
                    "Path", "Hop", "Source", "Type", "Target", "Type", "Weight", "Articles", "Sample Title"
                ])
                tbl_header = self.results_table.horizontalHeader()
                for i in range(8):
                    tbl_header.setSectionResizeMode(i, QHeaderView.ResizeToContents)
                tbl_header.setSectionResizeMode(8, QHeaderView.Stretch)
            else:
                self.results_table.setColumnCount(8)
                self.results_table.setHorizontalHeaderLabels([
                    "Source", "Type", "Target", "Type", "Weight", "Hop", "Articles", "Sample Title"
                ])
                tbl_header = self.results_table.horizontalHeader()
                for i in range(7):
                    tbl_header.setSectionResizeMode(i, QHeaderView.ResizeToContents)
                tbl_header.setSectionResizeMode(7, QHeaderView.Stretch)

            self.results_table.setRowCount(len(display_results))

            for r_idx, item in enumerate(display_results):
                source = str(item.get("source", ""))
                stype = str(item.get("source_type", ""))
                target = str(item.get("target", ""))
                ttype = str(item.get("target_type", ""))
                weight = int(item.get("weight", 0))
                hop = int(item.get("hop", 1))
                path_id = int(item.get("path_id", 1))
                articles = item.get("article_indices", [])
                for a in articles:
                    distinct_articles.add(a)
                art_count = len(articles)
                sample_title = str(item.get("sample_title", ""))
                sample_url = str(item.get("sample_url", ""))

                item_source = QTableWidgetItem(source)
                item_stype = QTableWidgetItem(stype)
                item_target = QTableWidgetItem(target)
                item_ttype = QTableWidgetItem(ttype)
                item_weight = NumericTableWidgetItem(weight)
                item_hop = NumericTableWidgetItem(hop)
                item_art = NumericTableWidgetItem(art_count)
                item_title = QTableWidgetItem(sample_title)

                if sample_url:
                    item_title.setToolTip(f"URL: {sample_url}")
                    item_title.setData(Qt.UserRole, sample_url)

                if self.query_mode == 1:
                    item_path = NumericTableWidgetItem(path_id)
                    self.results_table.setItem(r_idx, 0, item_path)
                    self.results_table.setItem(r_idx, 1, item_hop)
                    self.results_table.setItem(r_idx, 2, item_source)
                    self.results_table.setItem(r_idx, 3, item_stype)
                    self.results_table.setItem(r_idx, 4, item_target)
                    self.results_table.setItem(r_idx, 5, item_ttype)
                    self.results_table.setItem(r_idx, 6, item_weight)
                    self.results_table.setItem(r_idx, 7, item_art)
                    self.results_table.setItem(r_idx, 8, item_title)
                else:
                    self.results_table.setItem(r_idx, 0, item_source)
                    self.results_table.setItem(r_idx, 1, item_stype)
                    self.results_table.setItem(r_idx, 2, item_target)
                    self.results_table.setItem(r_idx, 3, item_ttype)
                    self.results_table.setItem(r_idx, 4, item_weight)
                    self.results_table.setItem(r_idx, 5, item_hop)
                    self.results_table.setItem(r_idx, 6, item_art)
                    self.results_table.setItem(r_idx, 7, item_title)

            self.results_table.setSortingEnabled(True)

            if len(results) > max_gui_rows:
                self.lbl_status.setText(
                    f"Graph: {total_nodes:,} nodes, {total_edges:,} ties | Found: {len(results):,} connections (displaying top {max_gui_rows:,}) across {len(distinct_articles):,} articles"
                )
            else:
                self.lbl_status.setText(
                    f"Graph: {total_nodes:,} nodes, {total_edges:,} ties | Found: {len(results):,} connections across {len(distinct_articles):,} articles"
                )

        if rel_table is None:
            eff_agg = 0 if self.query_mode == 1 else self.output_aggregation
            eff_out = "ALL" if self.query_mode == 1 else self.output_types
            rel_table, sub_corpus, nodes_table = build_orange_outputs(
                results, self.corpus, eff_agg, eff_out, self.node_catalog
            )

        self.Outputs.visualizer_table.send(rel_table)
        self.Outputs.selected_corpus.send(sub_corpus)

    def onDeleteWidget(self):
        self._cancel_workers()
        super().onDeleteWidget()
