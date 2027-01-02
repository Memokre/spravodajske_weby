from AnyQt.QtCore import QThread, pyqtSignal
from .queries import query_proximity, query_shortest_path, query_top_connections
from .table_builder import build_orange_outputs

class QueryExecutionWorker(QThread):
    finished = pyqtSignal(object, object, object, object)
    error = pyqtSignal(str)

    def __init__(self, query_mode, graph, node_catalog, start_node, finish_node,
                 hop_count, min_weight, top_k, included_type, output_type, corpus, aggregation_mode=0, top_paths=5,
                 unique_traversal_nodes=False):
        super().__init__()
        self.query_mode = query_mode
        self.graph = graph
        self.node_catalog = node_catalog
        self.start_node = start_node
        self.finish_node = finish_node
        self.hop_count = hop_count
        self.min_weight = min_weight
        self.top_k = top_k
        self.included_type = included_type
        self.output_type = output_type
        self.corpus = corpus
        self.aggregation_mode = aggregation_mode
        self.top_paths = top_paths
        self.unique_traversal_nodes = unique_traversal_nodes
        self.is_stopped = False

    def stop(self):
        self.is_stopped = True

    def cancel(self):
        self.is_stopped = True

    def run(self):
        try:
            if self.is_stopped:
                return
            if self.graph is None or not self.node_catalog:
                rel_table, sub_corpus, reformatted_table = build_orange_outputs(
                    [], self.corpus, self.aggregation_mode, self.output_type, self.node_catalog,
                    query_mode=self.query_mode, start_node=self.start_node, graph=self.graph
                )
                if not self.is_stopped:
                    self.finished.emit([], rel_table, sub_corpus, reformatted_table)
                return

            if self.query_mode == 0:
                results = query_proximity(
                    self.graph,
                    self.node_catalog,
                    self.start_node,
                    max_hops=self.hop_count,
                    min_weight=self.min_weight,
                    included_types=self.included_type,
                    output_types=self.output_type
                )
            elif self.query_mode == 1:
                results = query_shortest_path(
                    self.graph,
                    self.node_catalog,
                    self.start_node,
                    self.finish_node,
                    included_types=self.included_type,
                    output_types="ALL",
                    num_paths=self.top_paths,
                    unique_traversal_nodes=self.unique_traversal_nodes
                )
            else:
                results = query_top_connections(
                    self.graph,
                    self.node_catalog,
                    top_k=self.top_k,
                    min_weight=self.min_weight,
                    included_types=self.included_type,
                    output_types=self.output_type
                )

            if self.is_stopped:
                return
            effective_output_type = "ALL" if self.query_mode == 1 else self.output_type
            effective_agg_mode = 0 if self.query_mode == 1 else self.aggregation_mode
            rel_table, sub_corpus, reformatted_table = build_orange_outputs(
                results, self.corpus, effective_agg_mode, effective_output_type, self.node_catalog,
                query_mode=self.query_mode, start_node=self.start_node, graph=self.graph
            )
            if not self.is_stopped:
                self.finished.emit(results, rel_table, sub_corpus, reformatted_table)
        except Exception as e:
            self.error.emit(str(e))
