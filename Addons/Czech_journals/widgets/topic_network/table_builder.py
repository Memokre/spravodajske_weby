import numpy as np
from Orange.data import Table, Domain, ContinuousVariable, StringVariable
try:
    from orangecontrib.text.corpus import Corpus
except ImportError:
    Corpus = Table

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

def build_reformatted_results_table(query_mode, results, graph, node_catalog, start_node=None, output_aggregation=0, output_types=None):
    from .queries import get_top_article_for_indices

    if query_mode == 0:
        var_hop = ContinuousVariable("Hop")
        var_weight = ContinuousVariable("Weight")
        var_articles = ContinuousVariable("Articles_Count")
        meta_node = StringVariable("Node")
        meta_type = StringVariable("Type")
        meta_from = StringVariable("Matched_From")
        meta_top_art = StringVariable("Top_Article")
        meta_url = StringVariable("Sample_URL")
        domain = Domain([var_hop, var_weight, var_articles], metas=[meta_node, meta_type, meta_from, meta_top_art, meta_url])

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
            agg_items = aggregate_by_target(results, output_types)
            for item in agg_items:
                h = float(item.get("min_hop", 1))
                w = float(item.get("total_weight", 0))
                c = float(item.get("articles_count", 0))
                node_name = str(item.get("entity", ""))
                node_type = str(item.get("type", ""))
                matched_from = str(item.get("connected_via", ""))
                top_art = str(item.get("sample_title", ""))
                url = str(item.get("sample_url", ""))
                data_rows.append([h, w, c])
                meta_rows.append([node_name, node_type, matched_from, top_art, url])
        else:
            for item in results:
                target_type = item.get("target_type", "")
                if output_types and not matches_type_filter(target_type, output_types):
                    continue
                h = float(item.get("hop", 1))
                w = float(item.get("weight", 0))
                c = float(len(set(item.get("article_indices", []))))
                node_name = str(item.get("target", ""))
                matched_from = str(item.get("matched_from", item.get("source", "")))
                top_art = str(item.get("sample_title", ""))
                url = str(item.get("sample_url", ""))
                data_rows.append([h, w, c])
                meta_rows.append([node_name, target_type, matched_from, top_art, url])

        X = np.array(data_rows, dtype=np.float64) if data_rows else np.empty((0, 3), dtype=np.float64)
        M = np.array(meta_rows, dtype=object) if meta_rows else np.empty((0, 5), dtype=object)
        return Table.from_numpy(domain, X, metas=M)

    elif query_mode == 1:
        var_path = ContinuousVariable("Path")
        var_hops = ContinuousVariable("Hops")
        var_nodes = ContinuousVariable("Node_Count")
        var_total_w = ContinuousVariable("Total_Weight")
        var_min_w = ContinuousVariable("Min_Weight")
        var_articles = ContinuousVariable("Articles_Count")
        meta_seq = StringVariable("Included_Nodes")
        meta_top_art = StringVariable("Top_Article")
        meta_url = StringVariable("Sample_URL")
        domain = Domain([var_path, var_hops, var_nodes, var_total_w, var_min_w, var_articles],
                        metas=[meta_seq, meta_top_art, meta_url])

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
                float(p.get("articles_count", 0))
            ])
            meta_rows.append([
                str(p.get("included_nodes", "")),
                str(p.get("top_article", "")),
                str(p.get("sample_url", ""))
            ])

        X = np.array(data_rows, dtype=np.float64) if data_rows else np.empty((0, 6), dtype=np.float64)
        M = np.array(meta_rows, dtype=object) if meta_rows else np.empty((0, 3), dtype=object)
        return Table.from_numpy(domain, X, metas=M)

    else:
        var_conn = ContinuousVariable("Connections_Count")
        var_weight = ContinuousVariable("Total_Weight")
        var_articles = ContinuousVariable("Articles_Count")
        meta_node = StringVariable("Node")
        meta_type = StringVariable("Type")
        meta_top_conn = StringVariable("Top_Connected_To")
        meta_top_art = StringVariable("Top_Article")
        meta_url = StringVariable("Sample_URL")
        domain = Domain([var_conn, var_weight, var_articles],
                        metas=[meta_node, meta_type, meta_top_conn, meta_top_art, meta_url])

        top_nodes = getattr(results, "top_nodes", [])
        if not top_nodes:
            return Table.from_list(domain, [])

        data_rows = []
        meta_rows = []
        for n in top_nodes:
            data_rows.append([
                float(n.get("connections_count", 0)),
                float(n.get("total_weight", 0)),
                float(n.get("articles_count", 0))
            ])
            meta_rows.append([
                str(n.get("node", "")),
                str(n.get("type", "")),
                str(n.get("top_connected_to", "")),
                str(n.get("top_article", "")),
                str(n.get("sample_url", ""))
            ])

        X = np.array(data_rows, dtype=np.float64) if data_rows else np.empty((0, 3), dtype=np.float64)
        M = np.array(meta_rows, dtype=object) if meta_rows else np.empty((0, 5), dtype=object)
        return Table.from_numpy(domain, X, metas=M)

def build_orange_outputs(results, corpus, aggregation_mode=0, output_types=None, node_catalog=None,
                         query_mode=0, start_node=None, graph=None):
    reformatted_table = build_reformatted_results_table(
        query_mode, results, graph, node_catalog, start_node=start_node,
        output_aggregation=aggregation_mode, output_types=output_types
    )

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
        return Table.from_list(empty_domain, []), None, reformatted_table

    selected_indices = set()

    top_nodes = getattr(results, "top_nodes", [])
    if top_nodes:
        for tn in top_nodes:
            for idx in tn.get("article_indices", []):
                selected_indices.add(idx)

    path_summaries = getattr(results, "path_summaries", [])
    if path_summaries:
        for ps in path_summaries:
            for idx in ps.get("article_indices", []):
                selected_indices.add(idx)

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

    return table, sub_corpus, reformatted_table
