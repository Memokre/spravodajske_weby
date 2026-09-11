import json
from collections import defaultdict, deque
import networkx as nx
import numpy as np
from AnyQt.QtCore import QThread, pyqtSignal

from Orange.data import Table, Domain, ContinuousVariable, StringVariable
try:
    from orangecontrib.text.corpus import Corpus
except ImportError:
    Corpus = Table

from Addons.Czech_journals.utils.corpus import (
    detect_corpus_attributes,
    split_ner_tokens,
    find_corpus_variable,
    get_instance_value
)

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

class RelationshipIndexWorker(QThread):
    progress = pyqtSignal(int)
    finished = pyqtSignal(object, object, object)
    error = pyqtSignal(str)

    def __init__(self, corpus, topic_prob_threshold=0.1, max_items_per_article=35):
        super().__init__()
        self.corpus = corpus
        self.topic_prob_threshold = topic_prob_threshold
        self.max_items_per_article = max_items_per_article
        self._is_cancelled = False

    def cancel(self):
        self._is_cancelled = True

    def run(self):
        try:
            if self.corpus is None or len(self.corpus) == 0:
                self.finished.emit(nx.Graph(), {}, self.corpus)
                return

            v_info = detect_corpus_attributes(self.corpus)
            all_vars = self.corpus.domain.variables + self.corpus.domain.metas
            url_var = find_corpus_variable(all_vars, ['url', 'link', 'article_url', 'href'])
            title_var = v_info.get("title")
            source_var = v_info.get("source")

            graph = nx.Graph()
            node_catalog = {}
            node_mentions = defaultdict(int)

            total_rows = len(self.corpus)
            report_interval = max(1, total_rows // 20)

            for idx, item in enumerate(self.corpus):
                if self._is_cancelled:
                    return

                if idx % report_interval == 0:
                    self.progress.emit(int((idx / total_rows) * 100))

                article_title = ""
                if title_var:
                    t_val = get_instance_value(item, title_var)
                    if t_val is not None:
                        article_title = str(t_val).strip()
                if not article_title:
                    article_title = f"Article #{idx + 1}"

                article_url = ""
                if url_var:
                    u_val = get_instance_value(item, url_var)
                    if u_val is not None:
                        article_url = str(u_val).strip()

                source_name = ""
                if source_var:
                    s_val = get_instance_value(item, source_var)
                    if s_val is not None:
                        source_name = str(s_val).strip()

                article_node_id = f"{article_title} [#{idx + 1}]"
                node_mentions[article_node_id] += 1
                node_catalog[article_node_id] = {
                    "id": article_node_id,
                    "name": article_title,
                    "type": "Article",
                    "mentions": 1,
                    "degree": 0,
                    "url": article_url
                }
                graph.add_node(article_node_id, name=article_title, type="Article", url=article_url)

                if source_name:
                    node_mentions[source_name] += 1
                    if source_name not in node_catalog:
                        node_catalog[source_name] = {
                            "id": source_name,
                            "name": source_name,
                            "type": "Source",
                            "mentions": 0,
                            "degree": 0
                        }
                    node_catalog[source_name]["mentions"] = node_mentions[source_name]
                    if not graph.has_node(source_name):
                        graph.add_node(source_name, name=source_name, type="Source")

                    graph.add_edge(
                        source_name,
                        article_node_id,
                        weight=1,
                        relation_type="Source-Article",
                        article_indices=[idx],
                        sample_title=article_title,
                        sample_url=article_url
                    )

                current_items = {}

                if v_info.get("topics"):
                    raw_top = get_instance_value(item, v_info["topics"])
                    if raw_top and str(raw_top) not in ("[]", "nan", ""):
                        try:
                            parsed = json.loads(str(raw_top))
                            if isinstance(parsed, list):
                                for t in parsed:
                                    if isinstance(t, dict):
                                        t_name = str(t.get("name", "")).strip()
                                        t_prob = float(t.get("value", 0.0))
                                        if t_name and t_prob >= self.topic_prob_threshold:
                                            current_items[t_name] = "Topic"
                            elif isinstance(parsed, dict):
                                for t_name, t_prob in parsed.items():
                                    if float(t_prob) >= self.topic_prob_threshold:
                                        current_items[str(t_name).strip()] = "Topic"
                        except Exception:
                            pass

                ner_specs = [
                    (v_info.get("ner_per"), "Person"),
                    (v_info.get("ner_org"), "Organization"),
                    (v_info.get("ner_loc"), "Location"),
                    (v_info.get("ner_misc"), "Misc")
                ]

                for var_ref, n_type in ner_specs:
                    if var_ref:
                        val = get_instance_value(item, var_ref)
                        if val:
                            tokens = split_ner_tokens(val)
                            for tok in tokens:
                                if tok and tok not in current_items:
                                    current_items[tok] = n_type

                if v_info.get("ner_json"):
                    val = get_instance_value(item, v_info["ner_json"])
                    if val and str(val) not in ("[]", "nan", ""):
                        try:
                            parsed = json.loads(str(val))
                            if isinstance(parsed, list):
                                for ent in parsed:
                                    if isinstance(ent, dict):
                                        e_name = str(ent.get("name", "")).strip()
                                        e_type = str(ent.get("type", "Entity")).strip().capitalize()
                                        if e_name and e_name not in current_items:
                                            current_items[e_name] = e_type
                        except Exception:
                            pass

                unique_items = list(current_items.items())
                if len(unique_items) > self.max_items_per_article:
                    unique_items = unique_items[:self.max_items_per_article]

                for name, n_type in unique_items:
                    node_mentions[name] += 1
                    if name not in node_catalog:
                        node_catalog[name] = {
                            "id": name,
                            "name": name,
                            "type": n_type,
                            "mentions": 0,
                            "degree": 0
                        }
                    node_catalog[name]["mentions"] = node_mentions[name]
                    if not graph.has_node(name):
                        graph.add_node(name, name=name, type=n_type)

                    graph.add_edge(
                        article_node_id,
                        name,
                        weight=1,
                        relation_type=f"Article-{n_type}",
                        article_indices=[idx],
                        sample_title=article_title,
                        sample_url=article_url
                    )

                    if source_name:
                        if graph.has_edge(source_name, name):
                            s_data = graph[source_name][name]
                            s_data["weight"] += 1
                            s_data["article_indices"].append(idx)
                        else:
                            graph.add_edge(
                                source_name,
                                name,
                                weight=1,
                                relation_type=f"Source-{n_type}",
                                article_indices=[idx],
                                sample_title=article_title,
                                sample_url=article_url
                            )

                num_items = len(unique_items)
                for i in range(num_items):
                    name_a, type_a = unique_items[i]
                    for j in range(i + 1, num_items):
                        name_b, type_b = unique_items[j]
                        if graph.has_edge(name_a, name_b):
                            edge_data = graph[name_a][name_b]
                            edge_data["weight"] += 1
                            edge_data["article_indices"].append(idx)
                            if not edge_data.get("sample_title") and article_title:
                                edge_data["sample_title"] = article_title
                            if not edge_data.get("sample_url") and article_url:
                                edge_data["sample_url"] = article_url
                        else:
                            graph.add_edge(
                                name_a,
                                name_b,
                                weight=1,
                                relation_type=f"{type_a}-{type_b}",
                                article_indices=[idx],
                                sample_title=article_title,
                                sample_url=article_url
                            )

            for name in graph.nodes():
                if name in node_catalog:
                    node_catalog[name]["degree"] = graph.degree(name)

            self.progress.emit(100)
            self.finished.emit(graph, node_catalog, self.corpus)

        except Exception as e:
            self.error.emit(str(e))

def query_proximity(graph, node_catalog, start_node, max_hops=1, min_weight=1,
                    included_types="ALL", output_types="ALL", max_results=1000):
    if not graph or not start_node or not graph.has_node(start_node):
        return []

    visited = {start_node: 0}
    queue = deque([(start_node, 0)])
    collected_edges = []
    seen_edges = set()
    hard_edge_limit = max_results * 3

    while queue:
        current_node, current_hop = queue.popleft()
        if current_hop >= max_hops:
            continue

        neighbors = graph[current_node]

        if len(neighbors) > 300 and current_hop > 0:
            sorted_nbrs = sorted(
                neighbors.items(),
                key=lambda x: x[1].get("weight", 1),
                reverse=True
            )[:150]
        else:
            sorted_nbrs = neighbors.items()

        for nbr, edge_data in sorted_nbrs:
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
                    collected_edges.append({
                        "source": curr_display,
                        "source_id": current_node,
                        "source_type": curr_type,
                        "target": nbr_display,
                        "target_id": nbr,
                        "target_type": nbr_type,
                        "relation_type": edge_data.get("relation_type", f"{curr_type}-{nbr_type}"),
                        "weight": w,
                        "hop": current_hop + 1,
                        "article_indices": edge_data.get("article_indices", []),
                        "sample_title": edge_data.get("sample_title", ""),
                        "sample_url": edge_data.get("sample_url", "")
                    })

                if len(collected_edges) >= hard_edge_limit:
                    break

            if nbr not in visited:
                visited[nbr] = current_hop + 1
                if current_hop + 1 < max_hops:
                    queue.append((nbr, current_hop + 1))

        if len(collected_edges) >= hard_edge_limit:
            break

    collected_edges.sort(key=lambda x: (x["hop"], -x["weight"]))
    return collected_edges[:max_results]

def query_shortest_path(graph, node_catalog, start_node, finish_node,
                       included_types="ALL", output_types="ALL", num_paths=5,
                       unique_traversal_nodes=False):
    if not graph or start_node not in graph or finish_node not in graph:
        return []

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
        return []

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
            return []

    seen_edges = set()
    results = []
    for p_idx, path in enumerate(found_paths):
        for i in range(len(path) - 1):
            u = path[i]
            v = path[i + 1]
            edge_key = tuple(sorted([u, v]))
            if edge_key in seen_edges:
                continue
            seen_edges.add(edge_key)

            edge_data = graph[u][v]
            u_type = node_catalog.get(u, {}).get("type", "Entity")
            v_type = node_catalog.get(v, {}).get("type", "Entity")
            u_display = node_catalog.get(u, {}).get("name", u)
            v_display = node_catalog.get(v, {}).get("name", v)

            results.append({
                "source": u_display,
                "source_id": u,
                "source_type": u_type,
                "target": v_display,
                "target_id": v,
                "target_type": v_type,
                "relation_type": edge_data.get("relation_type", f"{u_type}-{v_type}"),
                "weight": edge_data.get("weight", 1),
                "hop": i + 1,
                "path_id": p_idx + 1,
                "start_node": node_catalog.get(start_node, {}).get("name", start_node),
                "finish_node": node_catalog.get(finish_node, {}).get("name", finish_node),
                "article_indices": edge_data.get("article_indices", []),
                "sample_title": edge_data.get("sample_title", ""),
                "sample_url": edge_data.get("sample_url", "")
            })

    results.sort(key=lambda x: (x.get("path_id", 1), x["hop"]))
    return results

def query_top_connections(graph, node_catalog, top_k=50, min_weight=1,
                          included_types="ALL", output_types="ALL"):
    if not graph:
        return []

    candidates = []
    for u, v, data in graph.edges(data=True):
        w = data.get("weight", 1)
        if w < min_weight:
            continue

        u_type = node_catalog.get(u, {}).get("type", "Entity")
        v_type = node_catalog.get(v, {}).get("type", "Entity")

        if not matches_type_filter(u_type, included_types) or not matches_type_filter(v_type, included_types):
            continue

        if not matches_type_filter(u_type, output_types) or not matches_type_filter(v_type, output_types):
            continue

        u_display = node_catalog.get(u, {}).get("name", u)
        v_display = node_catalog.get(v, {}).get("name", v)

        candidates.append({
            "source": u_display,
            "source_id": u,
            "source_type": u_type,
            "target": v_display,
            "target_id": v,
            "target_type": v_type,
            "relation_type": data.get("relation_type", f"{u_type}-{v_type}"),
            "weight": w,
            "hop": 1,
            "article_indices": data.get("article_indices", []),
            "sample_title": data.get("sample_title", ""),
            "sample_url": data.get("sample_url", "")
        })

    candidates.sort(key=lambda x: -x["weight"])
    return candidates[:top_k]

def aggregate_by_target(results, output_types=None):
    if not results:
        return []

    grouped = {}
    for item in results:
        target_id = item.get("target_id") or item.get("target")
        target_name = item.get("target", "")
        target_type = item.get("target_type", "")
        if output_types and not matches_type_filter(target_type, output_types):
            continue
        weight = item.get("weight", 0)
        hop = item.get("hop", 1)
        source = item.get("source", "")
        source_type = item.get("source_type", "Entity")
        sample_title = item.get("sample_title", "")
        sample_url = item.get("sample_url", "")
        articles = item.get("article_indices", [])

        if target_id not in grouped:
            grouped[target_id] = {
                "entity": target_name,
                "type": target_type,
                "total_weight": 0,
                "min_hop": hop,
                "sources": {},
                "article_indices": set(),
                "sample_title": sample_title,
                "sample_url": sample_url
            }

        entry = grouped[target_id]
        entry["total_weight"] += weight
        if hop < entry["min_hop"]:
            entry["min_hop"] = hop
        if source:
            if not output_types or matches_type_filter(source_type, output_types):
                entry["sources"][source] = source_type
        for a in articles:
            entry["article_indices"].add(a)
        if not entry["sample_title"] and sample_title:
            entry["sample_title"] = sample_title
            entry["sample_url"] = sample_url

    aggregated = []
    for g in grouped.values():
        src_pairs = list(g["sources"].items())[:4]
        more = f" (+{len(g['sources']) - 4})" if len(g["sources"]) > 4 else ""
        formatted_sources = [f"{s} ({t})" for s, t in src_pairs]
        connected_via = ", ".join(formatted_sources) + more

        aggregated.append({
            "entity": g["entity"],
            "type": g["type"],
            "total_weight": g["total_weight"],
            "min_hop": g["min_hop"],
            "articles_count": len(g["article_indices"]),
            "connected_via": connected_via,
            "sample_title": g["sample_title"],
            "sample_url": g["sample_url"],
            "article_indices": list(g["article_indices"])
        })

    aggregated.sort(key=lambda x: (x["min_hop"], -x["total_weight"], -x["articles_count"]))
    return aggregated

def build_nodes_table(results, node_catalog):
    var_degree = ContinuousVariable("Degree_In_Result")
    var_weight = ContinuousVariable("Total_Weight")
    var_hop = ContinuousVariable("Min_Hop")
    var_articles = ContinuousVariable("Distinct_Articles")

    meta_node = StringVariable("Node")
    meta_type = StringVariable("Type")

    domain = Domain([var_degree, var_weight, var_hop, var_articles], metas=[meta_node, meta_type])

    if not results:
        return Table.from_list(domain, [])

    node_stats = {}
    for item in results:
        src = item.get("source_id") or item.get("source")
        tgt = item.get("target_id") or item.get("target")
        src_name = item.get("source", src)
        tgt_name = item.get("target", tgt)
        src_type = item.get("source_type", "Entity")
        tgt_type = item.get("target_type", "Entity")
        w = item.get("weight", 1)
        h = item.get("hop", 1)
        articles = item.get("article_indices", [])

        if src:
            if src not in node_stats:
                node_stats[src] = {
                    "name": src_name,
                    "type": src_type,
                    "degree": 0,
                    "total_weight": 0,
                    "min_hop": h,
                    "articles": set()
                }
            node_stats[src]["degree"] += 1
            node_stats[src]["total_weight"] += w
            if h < node_stats[src]["min_hop"]:
                node_stats[src]["min_hop"] = h
            for a in articles:
                node_stats[src]["articles"].add(a)

        if tgt:
            if tgt not in node_stats:
                node_stats[tgt] = {
                    "name": tgt_name,
                    "type": tgt_type,
                    "degree": 0,
                    "total_weight": 0,
                    "min_hop": h,
                    "articles": set()
                }
            node_stats[tgt]["degree"] += 1
            node_stats[tgt]["total_weight"] += w
            if h < node_stats[tgt]["min_hop"]:
                node_stats[tgt]["min_hop"] = h
            for a in articles:
                node_stats[tgt]["articles"].add(a)

    data_rows = []
    meta_rows = []
    for nid, s in sorted(node_stats.items(), key=lambda x: (x[1]["min_hop"], -x[1]["total_weight"])):
        data_rows.append([
            float(s["degree"]),
            float(s["total_weight"]),
            float(s["min_hop"]),
            float(len(s["articles"]))
        ])
        meta_rows.append([
            str(s["name"]),
            str(s["type"])
        ])

    X = np.array(data_rows, dtype=np.float64)
    M = np.array(meta_rows, dtype=object)
    return Table.from_numpy(domain, X, metas=M)

def build_orange_outputs(results, corpus, aggregation_mode=0, output_types=None, node_catalog=None):
    if not results:
        if aggregation_mode == 1:
            empty_domain = Domain(
                [ContinuousVariable("Total_Weight"), ContinuousVariable("Min_Hop"), ContinuousVariable("Distinct_Articles")],
                metas=[
                    StringVariable("Target_Node"),
                    StringVariable("Type"),
                    StringVariable("Connected_Via"),
                    StringVariable("Sample_Title"),
                    StringVariable("Sample_URL")
                ]
            )
        else:
            empty_domain = Domain(
                [ContinuousVariable("Weight"), ContinuousVariable("Hop"), ContinuousVariable("Path_ID"), ContinuousVariable("Evidence_Articles_Count")],
                metas=[
                    StringVariable("Source"),
                    StringVariable("Source_Type"),
                    StringVariable("Target"),
                    StringVariable("Target_Type"),
                    StringVariable("Relation_Type"),
                    StringVariable("Sample_Title"),
                    StringVariable("Sample_URL"),
                    StringVariable("Start_Node"),
                    StringVariable("Finish_Node")
                ]
            )
        empty_nodes = build_nodes_table([], node_catalog)
        return Table.from_list(empty_domain, []), None, empty_nodes

    selected_indices = set()

    if aggregation_mode == 1:
        agg_items = aggregate_by_target(results, output_types)

        var_weight = ContinuousVariable("Total_Weight")
        var_hop = ContinuousVariable("Min_Hop")
        var_articles = ContinuousVariable("Distinct_Articles")

        meta_entity = StringVariable("Target_Node")
        meta_type = StringVariable("Type")
        meta_via = StringVariable("Connected_Via")
        meta_title = StringVariable("Sample_Title")
        meta_url = StringVariable("Sample_URL")

        domain = Domain([var_weight, var_hop, var_articles], metas=[
            meta_entity, meta_type, meta_via, meta_title, meta_url
        ])

        data_rows = []
        meta_rows = []

        for item in agg_items:
            w = float(item.get("total_weight", 0))
            h = float(item.get("min_hop", 1))
            c = float(item.get("articles_count", 0))
            for idx in item.get("article_indices", []):
                selected_indices.add(idx)

            data_rows.append([w, h, c])
            meta_rows.append([
                str(item.get("entity", "")),
                str(item.get("type", "")),
                str(item.get("connected_via", "")),
                str(item.get("sample_title", "")),
                str(item.get("sample_url", ""))
            ])

        X = np.array(data_rows, dtype=np.float64)
        M = np.array(meta_rows, dtype=object)
        table = Table.from_numpy(domain, X, metas=M)

    else:
        var_weight = ContinuousVariable("Weight")
        var_hop = ContinuousVariable("Hop")
        var_path = ContinuousVariable("Path_ID")
        var_articles = ContinuousVariable("Evidence_Articles_Count")

        meta_source = StringVariable("Source")
        meta_stype = StringVariable("Source_Type")
        meta_target = StringVariable("Target")
        meta_ttype = StringVariable("Target_Type")
        meta_rel = StringVariable("Relation_Type")
        meta_title = StringVariable("Sample_Title")
        meta_url = StringVariable("Sample_URL")
        meta_start = StringVariable("Start_Node")
        meta_finish = StringVariable("Finish_Node")

        domain = Domain([var_weight, var_hop, var_path, var_articles], metas=[
            meta_source, meta_stype, meta_target, meta_ttype, meta_rel, meta_title, meta_url, meta_start, meta_finish
        ])

        data_rows = []
        meta_rows = []

        for item in results:
            if output_types and not matches_type_filter(item.get("target_type", ""), output_types):
                continue
            w = float(item.get("weight", 0))
            h = float(item.get("hop", 1))
            p_id = float(item.get("path_id", 0))
            indices = item.get("article_indices", [])
            num_indices = float(len(indices))
            for idx in indices:
                selected_indices.add(idx)

            data_rows.append([w, h, p_id, num_indices])
            meta_rows.append([
                str(item.get("source", "")),
                str(item.get("source_type", "")),
                str(item.get("target", "")),
                str(item.get("target_type", "")),
                str(item.get("relation_type", "")),
                str(item.get("sample_title", "")),
                str(item.get("sample_url", "")),
                str(item.get("start_node", "")),
                str(item.get("finish_node", ""))
            ])

        X = np.array(data_rows, dtype=np.float64)
        M = np.array(meta_rows, dtype=object)
        table = Table.from_numpy(domain, X, metas=M)

    sub_corpus = None
    if corpus is not None and selected_indices:
        valid_indices = [i for i in sorted(selected_indices) if i < len(corpus)]
        if valid_indices:
            sub_corpus = corpus[valid_indices]

    nodes_table = build_nodes_table(results, node_catalog)
    return table, sub_corpus, nodes_table

class QueryExecutionWorker(QThread):
    finished = pyqtSignal(list, object, object, object)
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

    def run(self):
        try:
            if self.graph is None or not self.node_catalog:
                rel_table, sub_corpus, nodes_table = build_orange_outputs([], self.corpus, self.aggregation_mode, self.output_type, self.node_catalog)
                self.finished.emit([], rel_table, sub_corpus, nodes_table)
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

            effective_output_type = "ALL" if self.query_mode == 1 else self.output_type
            effective_agg_mode = 0 if self.query_mode == 1 else self.aggregation_mode
            rel_table, sub_corpus, nodes_table = build_orange_outputs(results, self.corpus, effective_agg_mode, effective_output_type, self.node_catalog)
            self.finished.emit(results, rel_table, sub_corpus, nodes_table)
        except Exception as e:
            self.error.emit(str(e))
