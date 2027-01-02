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

from Addons.Czech_journals.utils.signals import Corpus, RelationshipTable, to_relationship_table

from Addons.Czech_journals.widgets.core_ui import CzechJournalsWidgetBase
from .relationship_insights.relationship_engine import (
    RelationshipIndexWorker,
    QueryExecutionWorker,
    build_orange_outputs,
    aggregate_by_target
)
from .relationship_insights.node_selector_dialog import NodeSelectorDialog
from .relationship_insights.toggle_dropdown import ToggleDropdown
from .relationship_insights.results_view import ResultsViewManager
from .relationship_insights.ui_builder import build_relationship_insights_ui
from Addons.Czech_journals.utils.funcs import mark_workflow_unsaved

class OWRelationshipInsights(CzechJournalsWidgetBase):
    name = "Relationship Insights"
    help = "widgets/relationship_insights"
    description = "Explore entity and topic relationships, proximity hops, and shortest paths without canvas overhead."
    icon = "icons/relationship_insights.svg"
    priority = 76
    category = "Czech Journals"

    want_main_area = False
    resizing_enabled = True

    query_mode = Setting(0, schema_only=True)
    output_aggregation = Setting(0, schema_only=True)
    start_node = Setting("", schema_only=True)
    finish_node = Setting("", schema_only=True)
    hop_count = Setting(1, schema_only=True)
    min_weight = Setting(1, schema_only=True)
    top_k = Setting(50, schema_only=True)
    top_paths = Setting(5, schema_only=True)
    unique_traversal_nodes = Setting(False, schema_only=True)
    included_types = Setting(["Topic", "Theme", "Person", "Organization", "Location", "Misc", "Author", "Polarity", "Emotion", "Source", "Article"], schema_only=True)
    output_types = Setting(["Topic", "Theme", "Person", "Organization", "Location", "Misc", "Author", "Polarity", "Emotion", "Source", "Article"], schema_only=True)
    topic_prob_threshold = Setting(0.1, schema_only=True)

    class Inputs:
        data = Input("Corpus", Corpus) if Corpus else None

    class Outputs:
        selected_corpus = Output("Selected Corpus (Corpus)", Corpus, default=True) if Corpus else None
        visualizer_table = Output("Visualizer Table", RelationshipTable)
        results_table = Output("Results Table", Table)

    class Warning(CzechJournalsWidgetBase.Warning):
        no_data = Msg("No valid entities or topics found in the Corpus.")
        no_topics = Msg("Input Corpus lacks 'TOPICS' metadata. Please connect a Topic Map Labeler.")
        no_path = Msg("No connecting path found between selected nodes.")
        no_node = Msg("Selected start node is not present in the graph.")

    corpus_requirements = {"any_of": ("topics", "ner", "themes", "sentiment", "author", "source"), "check_configdata": False}

    def __init__(self):
        super().__init__()
        self.corpus = None
        self.graph = None
        self.node_catalog = {}
        self.index_worker = None
        self.query_worker = None
        self.current_results = []
        self._full_outputs = (None, None, None)
        self._is_pending = False

        self.resize(1150, 680)
        build_relationship_insights_ui(self)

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
            meta = self.node_catalog.get(self.start_node, {})
            s_type = meta.get("type", "")
            badge = f" [{s_type}]" if s_type else ""
            display_name = meta.get("name", self.start_node)
            if len(display_name) > 34:
                display_name = display_name[:31] + "..."
            self.btn_choose_start.setText(f"{display_name}{badge}")
            self.btn_choose_start.setToolTip(meta.get("name", self.start_node))
        else:
            self.btn_choose_start.setText("Select Start Node...")
            self.btn_choose_start.setToolTip("")

        if self.finish_node:
            meta_f = self.node_catalog.get(self.finish_node, {})
            f_type = meta_f.get("type", "")
            badge = f" [{f_type}]" if f_type else ""
            display_name = meta_f.get("name", self.finish_node)
            if len(display_name) > 34:
                display_name = display_name[:31] + "..."
            self.btn_choose_finish.setText(f"{display_name}{badge}")
            self.btn_choose_finish.setToolTip(meta_f.get("name", self.finish_node))
        else:
            self.btn_choose_finish.setText("Select Finish Node...")
            self.btn_choose_finish.setToolTip("")

    def _mark_pending(self):
        self._is_pending = True
        self.set_action_pending(self.btn_calculate, "CALCULATE RELATIONSHIPS", font_size=12)

    def _clear_pending(self):
        self._is_pending = False
        self.set_action_applied(self.btn_calculate, "CALCULATE RELATIONSHIPS", font_size=12)

    def _on_param_changed(self):
        self._update_visibility()
        self._mark_pending()
        mark_workflow_unsaved(self)

    def _on_included_types_changed(self, types):
        self.included_types = types
        self.dropdown_output.set_available_options(self.included_types)
        self.output_types = self.dropdown_output.get_selected()
        self._mark_pending()
        mark_workflow_unsaved(self)

    def _on_output_types_changed(self, types):
        self.output_types = types
        self._mark_pending()
        mark_workflow_unsaved(self)

    def _on_prob_threshold_changed(self):
        mark_workflow_unsaved(self)
        self._reindex_data()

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
                mark_workflow_unsaved(self)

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
                mark_workflow_unsaved(self)

    @Inputs.data
    def set_data(self, corpus):
        self.corpus = corpus
        self.Warning.no_data.clear()
        self.Warning.no_topics.clear()
        self.Warning.no_path.clear()
        self.Warning.no_node.clear()
        self.Error.worker_failed.clear()

        if not self.validate_corpus():
            self._cancel_workers()
            self.graph = None
            self.node_catalog = {}
            self.current_results = []
            self.results_table.setRowCount(0)
            self.lbl_status.setText("Connect a Corpus enriched by Topic Map Labeler or NER Labeler.")
            self._update_button_labels()
            self._clear_pending()
            return

        self._reindex_data()

    def _cancel_workers(self):
        self._query_gen = getattr(self, "_query_gen", 0) + 1
        self.stop_worker("index_worker")
        self.stop_worker("query_worker")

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
        self._clear_outputs()
        self.lbl_status.setText(f"Indexing error: {err_msg}")
        self.Error.worker_failed(f"Relationship indexing failed: {err_msg}")

    def _on_index_finished(self, graph, node_catalog, corpus):
        self.progress_bar.hide()
        self.graph = graph
        self.node_catalog = node_catalog

        if not node_catalog or not graph or graph.number_of_nodes() == 0:
            self.Warning.no_data()
            self.lbl_status.setText("Corpus connected, but no entities or topics were extracted.")
            self.results_table.setRowCount(0)
            self.Outputs.visualizer_table.send(None)
            self.Outputs.results_table.send(None)
            self.Outputs.selected_corpus.send(None)
            return

        has_topics = any(v.get("type") == "Topic" for v in node_catalog.values())
        if not has_topics:
            self.Warning.no_topics()

        valid_nodes = [k for k, v in node_catalog.items() if v.get("type") in self.included_types]
        if not valid_nodes:
            valid_nodes = list(node_catalog.keys())

        if self.start_node and self.start_node not in node_catalog:
            for k, v in node_catalog.items():
                if v.get("name") == self.start_node:
                    self.start_node = k
                    break
        if not self.start_node or self.start_node not in node_catalog:
            best_node = max(valid_nodes, key=lambda k: node_catalog[k].get("degree", 0))
            self.start_node = best_node

        if self.finish_node and self.finish_node not in node_catalog:
            for k, v in node_catalog.items():
                if v.get("name") == self.finish_node:
                    self.finish_node = k
                    break
        if not self.finish_node or self.finish_node not in node_catalog:
            candidates = [k for k in valid_nodes if k != self.start_node]
            if not candidates:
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
            self._pending_query = True
            self.stop_worker("query_worker")

        self._query_gen = getattr(self, "_query_gen", 0) + 1
        gen = self._query_gen
        self._pending_query = False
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
        self.query_worker.finished.connect(lambda r, rt, sc, rft, g=gen: self._handle_query_finished(r, rt, sc, rft, g))
        self.query_worker.error.connect(lambda err, g=gen: self._handle_query_error(err, g))
        self.query_worker.start()

    def _handle_query_finished(self, r, rt, sc, rft, gen):
        if getattr(self, "_is_deleted", False) or gen != getattr(self, "_query_gen", gen):
            return
        self._on_query_finished(r, rt, sc, rft)
        if getattr(self, "_pending_query", False):
            self._pending_query = False
            self.execute_query()

    def _handle_query_error(self, err_msg, gen):
        if getattr(self, "_is_deleted", False) or gen != getattr(self, "_query_gen", gen):
            return
        self._on_query_error(err_msg)
        if getattr(self, "_pending_query", False):
            self._pending_query = False
            self.execute_query()

    def _on_query_error(self, err_msg):
        self.results_stack.setCurrentIndex(0)
        self.lbl_status.setText(f"Query error: {err_msg}")
        self._mark_pending()

    def _on_query_finished(self, results, rel_table, sub_corpus, reformatted_table=None):
        self.results_stack.setCurrentIndex(0)

        if self.query_mode == 1 and not results:
            self.Warning.no_path()

        self._render_results(results, rel_table, sub_corpus, reformatted_table)
        self._clear_pending()

    def _render_results(self, results, rel_table, sub_corpus, reformatted_table=None):
        self.current_results = results
        self.results_table.blockSignals(True)
        try:
            status_text = ResultsViewManager.render(
                self.results_table, results, self.query_mode, self.output_aggregation, self.output_types, self.graph,
                start_node=self.start_node, node_catalog=self.node_catalog
            )
            self.results_table.clearSelection()
        finally:
            self.results_table.blockSignals(False)
        self.lbl_status.setText(status_text)

        if rel_table is None or reformatted_table is None:
            eff_agg = 0 if self.query_mode == 1 else self.output_aggregation
            eff_out = "ALL" if self.query_mode == 1 else self.output_types
            rel_table, sub_corpus, reformatted_table = build_orange_outputs(
                results, self.corpus, eff_agg, eff_out, self.node_catalog,
                query_mode=self.query_mode, start_node=self.start_node, graph=self.graph
            )

        self._full_outputs = (rel_table, sub_corpus, reformatted_table)
        self.Outputs.visualizer_table.send(to_relationship_table(rel_table))
        self.Outputs.results_table.send(reformatted_table)
        self.Outputs.selected_corpus.send(sub_corpus)

    def _on_results_selection_changed(self):
        sel_model = self.results_table.selectionModel()
        if sel_model is None or not self.current_results:
            return
        selected_rows = sorted({idx.row() for idx in sel_model.selectedRows()})
        if not selected_rows:
            rel_table, sub_corpus, reformatted_table = self._full_outputs
            self.Outputs.visualizer_table.send(to_relationship_table(rel_table))
            self.Outputs.results_table.send(reformatted_table)
            self.Outputs.selected_corpus.send(sub_corpus)
            return

        class _FilteredResults(list):
            pass

        if self.query_mode == 0:
            selected_nodes = set()
            for r in selected_rows:
                item = self.results_table.item(r, 1)
                if item is not None:
                    selected_nodes.add(item.text())
            filtered = _FilteredResults([
                it for it in self.current_results
                if str(it.get("target", "")) in selected_nodes
                or str(it.get("source", "")) in selected_nodes
            ])
        elif self.query_mode == 1:
            selected_path_ids = set()
            for r in selected_rows:
                item = self.results_table.item(r, 0)
                if item is not None:
                    try:
                        selected_path_ids.add(int(item.text()))
                    except ValueError:
                        pass
            filtered = _FilteredResults([
                it for it in self.current_results
                if int(it.get("path_id", -1)) in selected_path_ids
            ])
            filtered.path_summaries = [
                p for p in getattr(self.current_results, "path_summaries", [])
                if int(p.get("path_id", -1)) in selected_path_ids
            ]
        else:
            selected_nodes = set()
            for r in selected_rows:
                item = self.results_table.item(r, 0)
                if item is not None:
                    selected_nodes.add(item.text())
            filtered = _FilteredResults([
                it for it in self.current_results
                if str(it.get("source", "")) in selected_nodes
                or str(it.get("target", "")) in selected_nodes
            ])
            filtered.top_nodes = [
                n for n in getattr(self.current_results, "top_nodes", [])
                if str(n.get("node", "")) in selected_nodes
            ]

        eff_agg = 0 if self.query_mode == 1 else self.output_aggregation
        eff_out = "ALL" if self.query_mode == 1 else self.output_types
        rel_table, sub_corpus, reformatted_table = build_orange_outputs(
            filtered, self.corpus, eff_agg, eff_out, self.node_catalog,
            query_mode=self.query_mode, start_node=self.start_node, graph=self.graph
        )
        self.Outputs.visualizer_table.send(to_relationship_table(rel_table))
        self.Outputs.results_table.send(reformatted_table)
        self.Outputs.selected_corpus.send(sub_corpus)

    def send_report(self):
        mode_str = "Shortest Path" if self.query_mode == 1 else "Neighborhood"
        self.report_items("Relationship Query", [
            ("Query Mode", mode_str),
            ("Start Node", self.start_node or "-"),
            ("Finish Node", self.finish_node or "-"),
            ("Articles", len(self.corpus) if self.corpus else 0),
            ("Matches", len(self.current_results) if getattr(self, "current_results", None) else 0),
        ])
        if hasattr(self, "results_table") and self.results_table.rowCount() > 0:
            cols = self.results_table.columnCount()
            headers = [
                self.results_table.horizontalHeaderItem(c).text()
                if self.results_table.horizontalHeaderItem(c) else ""
                for c in range(cols)
            ]
            import html as _html
            rows_html = []
            for r in range(min(self.results_table.rowCount(), 30)):
                cells = []
                for c in range(cols):
                    item = self.results_table.item(r, c)
                    txt = _html.escape(item.text()) if item else ""
                    cells.append(f"<td>{txt}</td>")
                rows_html.append(f"<tr>{''.join(cells)}</tr>")
            head_html = "".join(f"<th>{_html.escape(h)}</th>" for h in headers)
            self.report_raw(
                f"<table><thead><tr>{head_html}</tr></thead>"
                f"<tbody>{''.join(rows_html)}</tbody></table>"
            )
