from collections import deque, Counter, defaultdict

class QueryResults(list):
    def __init__(self, items, path_summaries=None, top_nodes=None):
        super().__init__(items)
        self.path_summaries = path_summaries or []
        self.top_nodes = top_nodes or []

def matches_type_filter(node_type, filter_type):
    if filter_type is None or filter_type == "ALL":
        return True
    if isinstance(filter_type, (list, set, tuple)):
        return node_type in filter_type
    if filter_type == "TOPIC":
        return node_type == "Topic"
    if filter_type == "ENTITY":
        return node_type in ("Person", "Organization", "Location", "Misc", "Entity")
    if filter_type == "PERSON":
        return node_type == "Person"
    if filter_type == "ORGANIZATION":
        return node_type == "Organization"
    if filter_type == "LOCATION":
        return node_type == "Location"
    if filter_type == "SOURCE":
        return node_type == "Source"
    if filter_type == "ARTICLE":
        return node_type == "Article"
    return True

def get_top_article_for_indices(article_indices, graph):
    if not article_indices:
        return "", ""
    article_info = graph.graph.get("article_info", {}) if graph else {}
    counts = Counter(article_indices)
    top_idx = counts.most_common(1)[0][0]
    info = article_info.get(top_idx, {})
    title = info.get("title", f"Article #{top_idx + 1}")
    url = info.get("url", "")
    return title, url

def query_proximity(graph, node_catalog, start_node, max_hops=1, min_weight=1,
                    included_types="ALL", output_types="ALL", max_results=None):
    if not graph or not start_node or not graph.has_node(start_node):
        return QueryResults([])

    visited = {start_node: 0}
    queue = deque([(start_node, 0)])
    collected_edges = []
    seen_edges = set()

    while queue:
        current_node, current_hop = queue.popleft()
        if current_hop >= max_hops:
            continue

        neighbors = graph[current_node]

        for nbr, edge_data in neighbors.items():
            w = edge_data.get("weight", 1)
            if w < min_weight:
                continue

            nbr_type = node_catalog.get(nbr, {}).get("type", "Entity")
            if not matches_type_filter(nbr_type, included_types) and nbr != start_node:
                continue

            edge_key = tuple(sorted([current_node, nbr]))
            if edge_key not in seen_edges:
                seen_edges.add(edge_key)
                curr_type = node_catalog.get(current_node, {}).get("type", "Entity")
                curr_display = node_catalog.get(current_node, {}).get("name", current_node)
                nbr_display = node_catalog.get(nbr, {}).get("name", nbr)

                passes_output = matches_type_filter(nbr_type, output_types) and (
                    current_node == start_node or matches_type_filter(curr_type, output_types)
                )
                if passes_output:
                    art_indices = edge_data.get("article_indices", [])
                    top_title, top_url = get_top_article_for_indices(art_indices, graph)
                    if not top_title:
                        top_title = edge_data.get("sample_title", "")
                        top_url = edge_data.get("sample_url", "")
                    collected_edges.append({
                        "source": curr_display,
                        "source_id": current_node,
                        "source_type": curr_type,
                        "target": nbr_display,
                        "target_id": nbr,
                        "target_type": nbr_type,
                        "matched_from": curr_display,
                        "matched_from_id": current_node,
                        "relation_type": edge_data.get("relation_type", f"{curr_type}-{nbr_type}"),
                        "weight": w,
                        "hop": current_hop + 1,
                        "article_indices": art_indices,
                        "sample_title": top_title,
                        "sample_url": top_url
                    })

                if max_results and len(collected_edges) >= max_results:
                    break

            if nbr not in visited:
                visited[nbr] = current_hop + 1
                if current_hop + 1 < max_hops:
                    queue.append((nbr, current_hop + 1))

        if max_results and len(collected_edges) >= max_results:
            break

    collected_edges.sort(key=lambda x: (x["hop"], -x["weight"]))
    return QueryResults(collected_edges)

def query_shortest_path(graph, node_catalog, start_node, finish_node,
                        included_types="ALL", output_types="ALL", num_paths=5,
                        unique_traversal_nodes=False):
    if not graph or start_node not in graph or finish_node not in graph:
        return QueryResults([])
    import networkx as nx

    valid_nodes = []
    for n in graph.nodes():
        if n == start_node or n == finish_node:
            valid_nodes.append(n)
        else:
            n_type = node_catalog.get(n, {}).get("type", "Entity")
            if matches_type_filter(n_type, included_types):
                valid_nodes.append(n)

    subgraph = graph.subgraph(valid_nodes)
    if not nx.has_path(subgraph, start_node, finish_node):
        return QueryResults([])

    found_paths = []
    if unique_traversal_nodes:
        used_intermediate = set()
        max_scan = max(10, num_paths * 15)
        scanned = 0
        try:
            path_gen = nx.shortest_simple_paths(subgraph, source=start_node, target=finish_node)
            for p in path_gen:
                scanned += 1
                intermediates = set(p[1:-1])
                if not intermediates.intersection(used_intermediate):
                    found_paths.append(p)
                    used_intermediate.update(intermediates)
                    if len(found_paths) >= max(1, num_paths):
                        break
                if scanned >= max_scan:
                    break
        except Exception:
            pass
    else:
        try:
            path_gen = nx.shortest_simple_paths(subgraph, source=start_node, target=finish_node)
            for p in path_gen:
                found_paths.append(p)
                if len(found_paths) >= max(1, num_paths):
                    break
        except Exception:
            pass

    if not found_paths:
        try:
            sp = nx.shortest_path(subgraph, source=start_node, target=finish_node)
            found_paths = [sp]
        except Exception:
            return QueryResults([])

    seen_edges = set()
    results = []
    path_summaries = []

    for p_idx, path in enumerate(found_paths):
        path_id = p_idx + 1
        path_nodes_display = [node_catalog.get(n, {}).get("name", n) for n in path]
        included_nodes_str = " -> ".join(path_nodes_display)
        path_weight = 0
        min_path_weight = float("inf")
        path_articles = []

        for i in range(len(path) - 1):
            u = path[i]
            v = path[i + 1]
            edge_data = graph[u][v]
            w = edge_data.get("weight", 1)
            path_weight += w
            if w < min_path_weight:
                min_path_weight = w
            path_articles.extend(edge_data.get("article_indices", []))

            edge_key = tuple(sorted([u, v]))
            if edge_key not in seen_edges:
                seen_edges.add(edge_key)
                u_type = node_catalog.get(u, {}).get("type", "Entity")
                v_type = node_catalog.get(v, {}).get("type", "Entity")
                u_display = node_catalog.get(u, {}).get("name", u)
                v_display = node_catalog.get(v, {}).get("name", v)
                art_indices = edge_data.get("article_indices", [])
                top_title, top_url = get_top_article_for_indices(art_indices, graph)
                if not top_title:
                    top_title = edge_data.get("sample_title", "")
                    top_url = edge_data.get("sample_url", "")

                results.append({
                    "source": u_display,
                    "source_id": u,
                    "source_type": u_type,
                    "target": v_display,
                    "target_id": v,
                    "target_type": v_type,
                    "relation_type": edge_data.get("relation_type", f"{u_type}-{v_type}"),
                    "weight": w,
                    "hop": i + 1,
                    "path_id": path_id,
                    "start_node": node_catalog.get(start_node, {}).get("name", start_node),
                    "finish_node": node_catalog.get(finish_node, {}).get("name", finish_node),
                    "article_indices": art_indices,
                    "sample_title": top_title,
                    "sample_url": top_url
                })

        p_top_title, p_top_url = get_top_article_for_indices(path_articles, graph)
        path_summaries.append({
            "path_id": path_id,
            "hops": len(path) - 1,
            "included_nodes": included_nodes_str,
            "node_count": len(path),
            "total_weight": path_weight,
            "min_weight": int(min_path_weight) if min_path_weight != float("inf") else 0,
            "articles_count": len(set(path_articles)),
            "top_article": p_top_title,
            "sample_url": p_top_url,
            "article_indices": list(set(path_articles))
        })

    results.sort(key=lambda x: (x.get("path_id", 1), x["hop"]))
    return QueryResults(results, path_summaries=path_summaries)

def query_top_connections(graph, node_catalog, top_k=50, min_weight=1,
                          included_types="ALL", output_types="ALL"):
    if not graph:
        return QueryResults([])

    node_stats = []
    for n in graph.nodes():
        n_type = node_catalog.get(n, {}).get("type", "Entity")
        if not matches_type_filter(n_type, included_types) or not matches_type_filter(n_type, output_types):
            continue

        valid_neighbors = []
        all_articles = []
        total_w = 0

        for nbr, edge_data in graph[n].items():
            w = edge_data.get("weight", 1)
            if w < min_weight:
                continue
            nbr_type = node_catalog.get(nbr, {}).get("type", "Entity")
            if not matches_type_filter(nbr_type, included_types):
                continue
            nbr_name = node_catalog.get(nbr, {}).get("name", nbr)
            valid_neighbors.append((nbr_name, w))
            total_w += w
            all_articles.extend(edge_data.get("article_indices", []))

        if not valid_neighbors:
            continue

        valid_neighbors.sort(key=lambda x: -x[1])
        top_nbrs_str = ", ".join([f"{name} ({weight})" for name, weight in valid_neighbors[:3]])
        top_title, top_url = get_top_article_for_indices(all_articles, graph)

        n_display = node_catalog.get(n, {}).get("name", n)
        node_stats.append({
            "node": n_display,
            "node_id": n,
            "type": n_type,
            "connections_count": len(valid_neighbors),
            "total_weight": total_w,
            "top_connected_to": top_nbrs_str,
            "articles_count": len(set(all_articles)),
            "top_article": top_title,
            "sample_url": top_url,
            "article_indices": list(set(all_articles))
        })

    node_stats.sort(key=lambda x: (-x["connections_count"], -x["total_weight"]))
    selected_nodes = node_stats[:top_k]
    selected_node_ids = set(item["node_id"] for item in selected_nodes)

    edge_candidates = []
    seen_edges = set()
    for item in selected_nodes:
        u = item["node_id"]
        for v, edge_data in graph[u].items():
            if v not in selected_node_ids and len(selected_nodes) > 1:
                continue
            edge_key = tuple(sorted([u, v]))
            if edge_key in seen_edges:
                continue
            seen_edges.add(edge_key)
            w = edge_data.get("weight", 1)
            if w < min_weight:
                continue
            u_type = node_catalog.get(u, {}).get("type", "Entity")
            v_type = node_catalog.get(v, {}).get("type", "Entity")
            u_display = node_catalog.get(u, {}).get("name", u)
            v_display = node_catalog.get(v, {}).get("name", v)
            art_indices = edge_data.get("article_indices", [])
            t_title, t_url = get_top_article_for_indices(art_indices, graph)
            if not t_title:
                t_title = edge_data.get("sample_title", "")
                t_url = edge_data.get("sample_url", "")
            edge_candidates.append({
                "source": u_display,
                "source_id": u,
                "source_type": u_type,
                "target": v_display,
                "target_id": v,
                "target_type": v_type,
                "relation_type": edge_data.get("relation_type", f"{u_type}-{v_type}"),
                "weight": w,
                "hop": 1,
                "article_indices": art_indices,
                "sample_title": t_title,
                "sample_url": t_url
            })

    edge_candidates.sort(key=lambda x: -x["weight"])
    return QueryResults(edge_candidates, top_nodes=selected_nodes)
