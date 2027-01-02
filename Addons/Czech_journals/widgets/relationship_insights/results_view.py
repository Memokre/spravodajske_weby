from AnyQt.QtWidgets import QTableWidgetItem, QHeaderView
from AnyQt.QtCore import Qt
from .node_selector_dialog import NumericTableWidgetItem
from .table_builder import aggregate_by_target
from .queries import matches_type_filter, get_top_article_for_indices

class ResultsViewManager:
    @staticmethod
    def render(table_widget, results, query_mode, output_aggregation, output_types, graph,
               start_node=None, node_catalog=None):
        total_nodes = graph.number_of_nodes() if graph else 0
        total_edges = graph.number_of_edges() if graph else 0
        distinct_articles = set()

        table_widget.setUpdatesEnabled(False)
        table_widget.setSortingEnabled(False)

        try:
            if query_mode == 0:
                table_widget.setColumnCount(7)
                table_widget.setHorizontalHeaderLabels([
                    "Hop", "Node", "Type", "Matched From", "Weight", "Articles", "Top Article"
                ])
                tbl_header = table_widget.horizontalHeader()
                tbl_header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
                tbl_header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
                tbl_header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
                tbl_header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
                tbl_header.setSectionResizeMode(4, QHeaderView.ResizeToContents)
                tbl_header.setSectionResizeMode(5, QHeaderView.ResizeToContents)
                tbl_header.setSectionResizeMode(6, QHeaderView.Stretch)

                rows_to_render = []

                if start_node and node_catalog and start_node in node_catalog:
                    s_name = node_catalog[start_node].get("name", start_node)
                    s_type = node_catalog[start_node].get("type", "Entity")
                    s_articles = set()
                    s_weight = 0
                    all_s_articles = []
                    if graph and graph.has_node(start_node):
                        for _, _, ed in graph.edges(start_node, data=True):
                            s_weight += ed.get("weight", 1)
                            ed_arts = ed.get("article_indices", [])
                            all_s_articles.extend(ed_arts)
                            for a in ed_arts:
                                s_articles.add(a)
                                distinct_articles.add(a)
                    s_top_art, s_top_url = get_top_article_for_indices(all_s_articles, graph)
                    rows_to_render.append({
                        "hop": 0,
                        "node": s_name,
                        "type": s_type,
                        "matched_from": "START_NODE",
                        "weight": s_weight,
                        "articles_count": len(s_articles),
                        "top_article": s_top_art,
                        "sample_url": s_top_url
                    })

                effective_agg = output_aggregation
                if effective_agg == 1:
                    agg_items = aggregate_by_target(results, output_types)
                    for item in agg_items:
                        for a in item.get("article_indices", []):
                            distinct_articles.add(a)
                        rows_to_render.append({
                            "hop": int(item.get("min_hop", 1)),
                            "node": str(item.get("entity", "")),
                            "type": str(item.get("type", "")),
                            "matched_from": str(item.get("connected_via", "")),
                            "weight": int(item.get("total_weight", 0)),
                            "articles_count": int(item.get("articles_count", 0)),
                            "top_article": str(item.get("sample_title", "")),
                            "sample_url": str(item.get("sample_url", ""))
                        })
                else:
                    for item in results:
                        target_type = str(item.get("target_type", ""))
                        if output_types and not matches_type_filter(target_type, output_types):
                            continue
                        arts = item.get("article_indices", [])
                        for a in arts:
                            distinct_articles.add(a)
                        rows_to_render.append({
                            "hop": int(item.get("hop", 1)),
                            "node": str(item.get("target", "")),
                            "type": target_type,
                            "matched_from": str(item.get("matched_from", item.get("source", ""))),
                            "weight": int(item.get("weight", 0)),
                            "articles_count": len(set(arts)),
                            "top_article": str(item.get("sample_title", "")),
                            "sample_url": str(item.get("sample_url", ""))
                        })

                table_widget.setRowCount(len(rows_to_render))

                for r_idx, r_data in enumerate(rows_to_render):
                    item_hop = NumericTableWidgetItem(r_data["hop"])
                    item_node = QTableWidgetItem(r_data["node"])
                    item_type = QTableWidgetItem(r_data["type"])
                    item_from = QTableWidgetItem(r_data["matched_from"])
                    item_w = NumericTableWidgetItem(r_data["weight"])
                    item_art = NumericTableWidgetItem(r_data["articles_count"])
                    item_title = QTableWidgetItem(r_data["top_article"])
                    if r_data["sample_url"]:
                        item_title.setToolTip(f"URL: {r_data['sample_url']}")
                        item_title.setData(Qt.UserRole, r_data["sample_url"])

                    table_widget.setItem(r_idx, 0, item_hop)
                    table_widget.setItem(r_idx, 1, item_node)
                    table_widget.setItem(r_idx, 2, item_type)
                    table_widget.setItem(r_idx, 3, item_from)
                    table_widget.setItem(r_idx, 4, item_w)
                    table_widget.setItem(r_idx, 5, item_art)
                    table_widget.setItem(r_idx, 6, item_title)

                status_text = f"Graph: {total_nodes:,} nodes | Found: {len(rows_to_render):,} nodes across {len(distinct_articles):,} articles"

            elif query_mode == 1:
                path_summaries = getattr(results, "path_summaries", [])
                table_widget.setColumnCount(8)
                table_widget.setHorizontalHeaderLabels([
                    "Path", "Hops", "Included Nodes", "Node Count", "Total Weight", "Min Weight", "Articles", "Top Article"
                ])
                tbl_header = table_widget.horizontalHeader()
                tbl_header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
                tbl_header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
                tbl_header.setSectionResizeMode(2, QHeaderView.Stretch)
                tbl_header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
                tbl_header.setSectionResizeMode(4, QHeaderView.ResizeToContents)
                tbl_header.setSectionResizeMode(5, QHeaderView.ResizeToContents)
                tbl_header.setSectionResizeMode(6, QHeaderView.ResizeToContents)
                tbl_header.setSectionResizeMode(7, QHeaderView.Stretch)

                table_widget.setRowCount(len(path_summaries))

                for r_idx, p in enumerate(path_summaries):
                    for a in p.get("article_indices", []):
                        distinct_articles.add(a)

                    item_path = NumericTableWidgetItem(int(p.get("path_id", 0)))
                    item_hops = NumericTableWidgetItem(int(p.get("hops", 0)))
                    item_nodes = QTableWidgetItem(str(p.get("included_nodes", "")))
                    item_count = NumericTableWidgetItem(int(p.get("node_count", 0)))
                    item_w = NumericTableWidgetItem(int(p.get("total_weight", 0)))
                    item_min_w = NumericTableWidgetItem(int(p.get("min_weight", 0)))
                    item_art = NumericTableWidgetItem(int(p.get("articles_count", 0)))
                    item_title = QTableWidgetItem(str(p.get("top_article", "")))
                    s_url = str(p.get("sample_url", ""))
                    if s_url:
                        item_title.setToolTip(f"URL: {s_url}")
                        item_title.setData(Qt.UserRole, s_url)

                    table_widget.setItem(r_idx, 0, item_path)
                    table_widget.setItem(r_idx, 1, item_hops)
                    table_widget.setItem(r_idx, 2, item_nodes)
                    table_widget.setItem(r_idx, 3, item_count)
                    table_widget.setItem(r_idx, 4, item_w)
                    table_widget.setItem(r_idx, 5, item_min_w)
                    table_widget.setItem(r_idx, 6, item_art)
                    table_widget.setItem(r_idx, 7, item_title)

                status_text = f"Graph: {total_nodes:,} nodes | Found: {len(path_summaries):,} shortest paths across {len(distinct_articles):,} articles"

            else:
                top_nodes = getattr(results, "top_nodes", [])
                table_widget.setColumnCount(7)
                table_widget.setHorizontalHeaderLabels([
                    "Node", "Type", "Connections Count", "Total Weight", "Top Connected To", "Articles", "Top Article"
                ])
                tbl_header = table_widget.horizontalHeader()
                tbl_header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
                tbl_header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
                tbl_header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
                tbl_header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
                tbl_header.setSectionResizeMode(4, QHeaderView.ResizeToContents)
                tbl_header.setSectionResizeMode(5, QHeaderView.ResizeToContents)
                tbl_header.setSectionResizeMode(6, QHeaderView.Stretch)

                table_widget.setRowCount(len(top_nodes))

                for r_idx, n in enumerate(top_nodes):
                    for a in n.get("article_indices", []):
                        distinct_articles.add(a)

                    item_node = QTableWidgetItem(str(n.get("node", "")))
                    item_type = QTableWidgetItem(str(n.get("type", "")))
                    item_conn = NumericTableWidgetItem(int(n.get("connections_count", 0)))
                    item_w = NumericTableWidgetItem(int(n.get("total_weight", 0)))
                    item_top = QTableWidgetItem(str(n.get("top_connected_to", "")))
                    item_art = NumericTableWidgetItem(int(n.get("articles_count", 0)))
                    item_title = QTableWidgetItem(str(n.get("top_article", "")))
                    s_url = str(n.get("sample_url", ""))
                    if s_url:
                        item_title.setToolTip(f"URL: {s_url}")
                        item_title.setData(Qt.UserRole, s_url)

                    table_widget.setItem(r_idx, 0, item_node)
                    table_widget.setItem(r_idx, 1, item_type)
                    table_widget.setItem(r_idx, 2, item_conn)
                    table_widget.setItem(r_idx, 3, item_w)
                    table_widget.setItem(r_idx, 4, item_top)
                    table_widget.setItem(r_idx, 5, item_art)
                    table_widget.setItem(r_idx, 6, item_title)

                status_text = f"Graph: {total_nodes:,} nodes, {total_edges:,} ties | Showing {len(top_nodes):,} top connected nodes across {len(distinct_articles):,} articles"

        finally:
            table_widget.setSortingEnabled(True)
            table_widget.setUpdatesEnabled(True)

        return status_text
