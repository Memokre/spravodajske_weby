import numpy as np
from Orange.data import Table, Domain, ContinuousVariable, StringVariable
from .queries import matches_type_filter
from .aggregator import aggregate_by_target, build_reformatted_results_table


def build_orange_outputs(
    results,
    corpus,
    aggregation_mode=0,
    output_types=None,
    node_catalog=None,
    query_mode=0,
    start_node=None,
    graph=None,
):
    reformatted_table = build_reformatted_results_table(
        query_mode,
        results,
        graph,
        node_catalog,
        start_node=start_node,
        output_aggregation=aggregation_mode,
        output_types=output_types,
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
                    StringVariable("Sample_URL"),
                ],
            )
        else:
            empty_domain = Domain(
                [
                    ContinuousVariable("Weight"),
                    ContinuousVariable("Hop"),
                    ContinuousVariable("Path_ID"),
                    ContinuousVariable("Evidence_Articles_Count"),
                ],
                metas=[
                    StringVariable("Source"),
                    StringVariable("Source_Type"),
                    StringVariable("Target"),
                    StringVariable("Target_Type"),
                    StringVariable("Relation_Type"),
                    StringVariable("Sample_Title"),
                    StringVariable("Sample_URL"),
                    StringVariable("Start_Node"),
                    StringVariable("Finish_Node"),
                ],
            )
        return Table.from_list(empty_domain, []), None, reformatted_table

    selected_indices = set()

    for tn in getattr(results, "top_nodes", []):
        for idx in tn.get("article_indices", []):
            selected_indices.add(idx)

    for ps in getattr(results, "path_summaries", []):
        for idx in ps.get("article_indices", []):
            selected_indices.add(idx)

    if aggregation_mode == 1:
        agg_items = aggregate_by_target(results, output_types)
        domain = Domain(
            [ContinuousVariable("Total_Weight"), ContinuousVariable("Min_Hop"), ContinuousVariable("Distinct_Articles")],
            metas=[
                StringVariable("Target_Node"),
                StringVariable("Type"),
                StringVariable("Connected_Via"),
                StringVariable("Sample_Title"),
                StringVariable("Sample_URL"),
            ],
        )

        data_rows = []
        meta_rows = []
        for item in agg_items:
            for idx in item.get("article_indices", []):
                selected_indices.add(idx)
            data_rows.append([
                float(item.get("total_weight", 0)),
                float(item.get("min_hop", 1)),
                float(item.get("articles_count", 0)),
            ])
            meta_rows.append([
                str(item.get("entity", "")),
                str(item.get("type", "")),
                str(item.get("connected_via", "")),
                str(item.get("sample_title", "")),
                str(item.get("sample_url", "")),
            ])

        X = np.array(data_rows, dtype=np.float64) if data_rows else np.empty((0, 3), dtype=np.float64)
        M = np.array(meta_rows, dtype=object) if meta_rows else np.empty((0, 5), dtype=object)
        table = Table.from_numpy(domain, X, metas=M)
    else:
        domain = Domain(
            [
                ContinuousVariable("Weight"),
                ContinuousVariable("Hop"),
                ContinuousVariable("Path_ID"),
                ContinuousVariable("Evidence_Articles_Count"),
            ],
            metas=[
                StringVariable("Source"),
                StringVariable("Source_Type"),
                StringVariable("Target"),
                StringVariable("Target_Type"),
                StringVariable("Relation_Type"),
                StringVariable("Sample_Title"),
                StringVariable("Sample_URL"),
                StringVariable("Start_Node"),
                StringVariable("Finish_Node"),
            ],
        )

        data_rows = []
        meta_rows = []
        for item in results:
            if output_types and not matches_type_filter(item.get("target_type", ""), output_types):
                continue
            indices = item.get("article_indices", [])
            for idx in indices:
                selected_indices.add(idx)
            data_rows.append([
                float(item.get("weight", 0)),
                float(item.get("hop", 1)),
                float(item.get("path_id", 0)),
                float(len(indices)),
            ])
            meta_rows.append([
                str(item.get("source", "")),
                str(item.get("source_type", "")),
                str(item.get("target", "")),
                str(item.get("target_type", "")),
                str(item.get("relation_type", "")),
                str(item.get("sample_title", "")),
                str(item.get("sample_url", "")),
                str(item.get("start_node", "")),
                str(item.get("finish_node", "")),
            ])

        X = np.array(data_rows, dtype=np.float64) if data_rows else np.empty((0, 4), dtype=np.float64)
        M = np.array(meta_rows, dtype=object) if meta_rows else np.empty((0, 9), dtype=object)
        table = Table.from_numpy(domain, X, metas=M)

    sub_corpus = None
    if corpus is not None and selected_indices:
        valid_indices = [i for i in sorted(selected_indices) if i < len(corpus)]
        if valid_indices:
            sub_corpus = corpus[valid_indices]

    return table, sub_corpus, reformatted_table
