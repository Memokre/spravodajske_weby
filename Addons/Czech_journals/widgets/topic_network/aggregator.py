import numpy as np
from Orange.data import Table, Domain, ContinuousVariable, StringVariable
from .queries import matches_type_filter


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
                "sample_url": sample_url,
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
            "article_indices": list(g["article_indices"]),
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

        for nid, name, ntype in [(src, src_name, src_type), (tgt, tgt_name, tgt_type)]:
            if not nid:
                continue
            if nid not in node_stats:
                node_stats[nid] = {
                    "name": name,
                    "type": ntype,
                    "degree": 0,
                    "total_weight": 0,
                    "min_hop": h,
                    "articles": set(),
                }
            node_stats[nid]["degree"] += 1
            node_stats[nid]["total_weight"] += w
            if h < node_stats[nid]["min_hop"]:
                node_stats[nid]["min_hop"] = h
            for a in articles:
                node_stats[nid]["articles"].add(a)

    data_rows = []
    meta_rows = []
    for _, s in sorted(node_stats.items(), key=lambda x: (x[1]["min_hop"], -x[1]["total_weight"])):
        data_rows.append([
            float(s["degree"]),
            float(s["total_weight"]),
            float(s["min_hop"]),
            float(len(s["articles"])),
        ])
        meta_rows.append([str(s["name"]), str(s["type"])])

    X = np.array(data_rows, dtype=np.float64)
    M = np.array(meta_rows, dtype=object)
    return Table.from_numpy(domain, X, metas=M)


def build_reformatted_results_table(query_mode, results, graph, node_catalog, start_node=None, output_aggregation=0, output_types=None):
    from .queries import get_top_article_for_indices

    if query_mode == 0:
        domain = Domain(
            [ContinuousVariable("Hop"), ContinuousVariable("Weight"), ContinuousVariable("Articles_Count")],
            metas=[
                StringVariable("Node"),
                StringVariable("Type"),
                StringVariable("Matched_From"),
                StringVariable("Top_Article"),
                StringVariable("Sample_URL"),
            ],
        )

        if not results and (not start_node or not graph or not graph.has_node(start_node)):
            return Table.from_list(domain, [])

        data_rows = []
        meta_rows = []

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
            s_top_art, s_top_url = get_top_article_for_indices(all_s_articles, graph)
            data_rows.append([0.0, float(s_weight), float(len(s_articles))])
            meta_rows.append([str(s_name), str(s_type), "START_NODE", str(s_top_art), str(s_top_url)])

        if output_aggregation == 1:
            for item in aggregate_by_target(results, output_types):
                data_rows.append([
                    float(item.get("min_hop", 1)),
                    float(item.get("total_weight", 0)),
                    float(item.get("articles_count", 0)),
                ])
                meta_rows.append([
                    str(item.get("entity", "")),
                    str(item.get("type", "")),
                    str(item.get("connected_via", "")),
                    str(item.get("sample_title", "")),
                    str(item.get("sample_url", "")),
                ])
        else:
            for item in results:
                target_type = item.get("target_type", "")
                if output_types and not matches_type_filter(target_type, output_types):
                    continue
                data_rows.append([
                    float(item.get("hop", 1)),
                    float(item.get("weight", 0)),
                    float(len(set(item.get("article_indices", [])))),
                ])
                meta_rows.append([
                    str(item.get("target", "")),
                    target_type,
                    str(item.get("matched_from", item.get("source", ""))),
                    str(item.get("sample_title", "")),
                    str(item.get("sample_url", "")),
                ])

        X = np.array(data_rows, dtype=np.float64) if data_rows else np.empty((0, 3), dtype=np.float64)
        M = np.array(meta_rows, dtype=object) if meta_rows else np.empty((0, 5), dtype=object)
        return Table.from_numpy(domain, X, metas=M)

    if query_mode == 1:
        domain = Domain(
            [
                ContinuousVariable("Path"),
                ContinuousVariable("Hops"),
                ContinuousVariable("Node_Count"),
                ContinuousVariable("Total_Weight"),
                ContinuousVariable("Min_Weight"),
                ContinuousVariable("Articles_Count"),
            ],
            metas=[
                StringVariable("Included_Nodes"),
                StringVariable("Top_Article"),
                StringVariable("Sample_URL"),
            ],
        )

        path_summaries = getattr(results, "path_summaries", [])
        if not path_summaries:
            return Table.from_list(domain, [])

        data_rows = []
        meta_rows = []
        for p in path_summaries:
            data_rows.append([
                float(p.get("path_id", 0)),
                float(p.get("hops", 0)),
                float(p.get("node_count", 0)),
                float(p.get("total_weight", 0)),
                float(p.get("min_weight", 0)),
                float(p.get("articles_count", 0)),
            ])
            meta_rows.append([
                str(p.get("included_nodes", "")),
                str(p.get("top_article", "")),
                str(p.get("sample_url", "")),
            ])

        X = np.array(data_rows, dtype=np.float64) if data_rows else np.empty((0, 6), dtype=np.float64)
        M = np.array(meta_rows, dtype=object) if meta_rows else np.empty((0, 3), dtype=object)
        return Table.from_numpy(domain, X, metas=M)

    domain = Domain(
        [ContinuousVariable("Connections_Count"), ContinuousVariable("Total_Weight"), ContinuousVariable("Articles_Count")],
        metas=[
            StringVariable("Node"),
            StringVariable("Type"),
            StringVariable("Top_Connected_To"),
            StringVariable("Top_Article"),
            StringVariable("Sample_URL"),
        ],
    )

    top_nodes = getattr(results, "top_nodes", [])
    if not top_nodes:
        return Table.from_list(domain, [])

    data_rows = []
    meta_rows = []
    for n in top_nodes:
        data_rows.append([
            float(n.get("connections_count", 0)),
            float(n.get("total_weight", 0)),
            float(n.get("articles_count", 0)),
        ])
        meta_rows.append([
            str(n.get("node", "")),
            str(n.get("type", "")),
            str(n.get("top_connected_to", "")),
            str(n.get("top_article", "")),
            str(n.get("sample_url", "")),
        ])

    X = np.array(data_rows, dtype=np.float64) if data_rows else np.empty((0, 3), dtype=np.float64)
    M = np.array(meta_rows, dtype=object) if meta_rows else np.empty((0, 5), dtype=object)
    return Table.from_numpy(domain, X, metas=M)
