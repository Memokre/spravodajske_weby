import math
import html
import re
from .layout import compute_positions
from Addons.Czech_journals.utils.corpus import NER_PALETTE
from Addons.Czech_journals.widgets.common.style import P, GROUP_COLORS

NODE_COLORS = {
    "Topic": P.INFO,
    "Theme": P.INDIGO_800,
    "Person": NER_PALETTE["Person"],
    "Organization": NER_PALETTE["Organization"],
    "Location": NER_PALETTE["Location"],
    "Misc": NER_PALETTE["Misc"],
    "Author": P.AMBER_700,
    "Polarity": P.GREEN_700,
    "Emotion": P.FUCHSIA_800,
    "Source": P.INDIGO_500,
    "Article": P.TEAL_500,
    "Entity": P.SLATE_500
}

def parse_relationships_table(rel_table, nodes_table=None):
    import networkx as nx
    if rel_table is None or len(rel_table) == 0:
        return nx.DiGraph(), {}

    graph = nx.DiGraph()
    node_meta = {}

    domain = rel_table.domain
    meta_names = [m.name for m in domain.metas]
    attr_names = [a.name for a in domain.attributes]

    is_merged = "Target_Node" in meta_names or "Target_Node" in attr_names

    if is_merged:
        target_var = domain["Target_Node"]
        type_var = domain["Type"] if "Type" in domain else None
        weight_var = domain["Total_Weight"] if "Total_Weight" in domain else None
        via_var = domain["Connected_Via"] if "Connected_Via" in domain else None
        title_var = domain["Sample_Title"] if "Sample_Title" in domain else None

        for row in rel_table:
            raw_target = str(row[target_var].value if hasattr(row[target_var], "value") else row[target_var]).strip()
            if not raw_target:
                continue

            target = re.sub(r"\s*\(\+\d+\)$", "", raw_target).strip()
            ttype = str(row[type_var].value if hasattr(row[type_var], "value") else row[type_var]).strip() if type_var else "Entity"
            weight = float(row[weight_var]) if weight_var and not math.isnan(row[weight_var]) else 1.0
            via = str(row[via_var].value if hasattr(row[via_var], "value") else row[via_var]).strip() if via_var else ""
            title = str(row[title_var].value if hasattr(row[title_var], "value") else row[title_var]).strip() if title_var else ""

            node_meta[target] = {"name": target, "type": ttype}
            graph.add_node(target, name=target, type=ttype)

            if via:
                cleaned_via = re.sub(r"\s*\(\+\d+\)$", "", via).strip()
                parts = [p.strip() for p in cleaned_via.split(",") if p.strip()]
                for p in parts:
                    src_name = p
                    src_type = "Entity"
                    m = re.match(r"^(.*?)\s*\((.*?)\)$", p)
                    if m:
                        src_name = m.group(1).strip()
                        src_type = m.group(2).strip()

                    src_name = re.sub(r"\s*\(\+\d+\)$", "", src_name).strip()
                    if not src_name or src_name == target:
                        continue

                    if src_name not in node_meta or node_meta[src_name]["type"] == "Entity":
                        node_meta[src_name] = {"name": src_name, "type": src_type}

                    graph.add_node(src_name, name=src_name, type=node_meta[src_name]["type"])
                    graph.add_edge(src_name, target, weight=weight, sample_title=title)

    else:
        src_var = domain["Source"] if "Source" in domain else None
        stype_var = domain["Source_Type"] if "Source_Type" in domain else None
        tgt_var = domain["Target"] if "Target" in domain else None
        ttype_var = domain["Target_Type"] if "Target_Type" in domain else None
        w_var = domain["Weight"] if "Weight" in domain else (domain["Total_Weight"] if "Total_Weight" in domain else None)
        path_var = domain["Path_ID"] if "Path_ID" in domain else None
        title_var = domain["Sample_Title"] if "Sample_Title" in domain else None

        start_var = domain["Start_Node"] if "Start_Node" in domain else None
        finish_var = domain["Finish_Node"] if "Finish_Node" in domain else None

        if src_var and tgt_var:
            has_paths = False
            start_entity = None
            finish_entity = None
            for row in rel_table:
                raw_src = str(row[src_var].value if hasattr(row[src_var], "value") else row[src_var]).strip()
                raw_tgt = str(row[tgt_var].value if hasattr(row[tgt_var], "value") else row[tgt_var]).strip()
                src = re.sub(r"\s*\(\+\d+\)$", "", raw_src).strip()
                tgt = re.sub(r"\s*\(\+\d+\)$", "", raw_tgt).strip()
                if not src or not tgt or src == tgt:
                    continue

                stype = str(row[stype_var].value if hasattr(row[stype_var], "value") else row[stype_var]).strip() if stype_var else "Entity"
                ttype = str(row[ttype_var].value if hasattr(row[ttype_var], "value") else row[ttype_var]).strip() if ttype_var else "Entity"
                w = float(row[w_var]) if w_var and not math.isnan(row[w_var]) else 1.0
                p_id = int(row[path_var]) if path_var and not math.isnan(row[path_var]) else 0
                title = str(row[title_var].value if hasattr(row[title_var], "value") else row[title_var]).strip() if title_var else ""

                if start_var and not start_entity:
                    raw_s = str(row[start_var].value if hasattr(row[start_var], "value") else row[start_var]).strip()
                    if raw_s:
                        start_entity = re.sub(r"\s*\(\+\d+\)$", "", raw_s).strip()
                if finish_var and not finish_entity:
                    raw_f = str(row[finish_var].value if hasattr(row[finish_var], "value") else row[finish_var]).strip()
                    if raw_f:
                        finish_entity = re.sub(r"\s*\(\+\d+\)$", "", raw_f).strip()

                node_meta[src] = {"name": src, "type": stype}
                node_meta[tgt] = {"name": tgt, "type": ttype}

                graph.add_node(src, name=src, type=stype)
                graph.add_node(tgt, name=tgt, type=ttype)

                if p_id > 0:
                    has_paths = True

                if graph.has_edge(src, tgt):
                    graph[src][tgt]["weight"] += w
                    if p_id > 0 and graph[src][tgt].get("path_id", 0) == 0:
                        graph[src][tgt]["path_id"] = p_id
                else:
                    graph.add_edge(src, tgt, weight=w, sample_title=title, path_id=p_id)

            if has_paths:
                graph.graph["is_shortest_path"] = True
                if start_entity:
                    graph.graph["start_node"] = start_entity
                if finish_entity:
                    graph.graph["finish_node"] = finish_entity

    return graph, node_meta

def filter_subgraph(graph, max_nodes=60, min_weight=1.0, density_pct=50, display_all_nodes=False):
    import networkx as nx
    if not graph or graph.number_of_nodes() == 0:
        return nx.DiGraph()

    if graph.graph.get("is_shortest_path", False):
        base_graph = graph.copy()
        return base_graph

    base_graph = nx.DiGraph()
    for u, v, data in graph.edges(data=True):
        w = data.get("weight", 1.0)
        if w >= min_weight:
            base_graph.add_node(u, **graph.nodes[u])
            base_graph.add_node(v, **graph.nodes[v])
            base_graph.add_edge(u, v, **data)

    if display_all_nodes:
        for n, data in graph.nodes(data=True):
            if not base_graph.has_node(n):
                base_graph.add_node(n, **data)

    if base_graph.number_of_nodes() == 0:
        return base_graph

    if base_graph.number_of_edges() > 0:
        undirected = nx.Graph()
        for u, v, d in base_graph.edges(data=True):
            w = d.get("weight", 1.0)
            if undirected.has_edge(u, v):
                undirected[u][v]["weight"] = max(undirected[u][v]["weight"], w)
            else:
                undirected.add_edge(u, v, weight=w)

        tree_edges = set()
        for comp in nx.connected_components(undirected):
            sub = undirected.subgraph(comp)
            mst = nx.maximum_spanning_tree(sub, weight="weight")
            for u, v in mst.edges():
                tree_edges.add(tuple(sorted([u, v])))

        non_tree_edges = []
        for u, v, d in undirected.edges(data=True):
            pair = tuple(sorted([u, v]))
            if pair not in tree_edges:
                non_tree_edges.append((u, v, d.get("weight", 1.0)))

        non_tree_edges.sort(key=lambda x: -x[2])

        frac = max(0.0, min(1.0, density_pct / 100.0))
        num_allowed_extra = int(round(len(non_tree_edges) * frac))
        allowed_pairs = set(tree_edges)
        for u, v, w in non_tree_edges[:num_allowed_extra]:
            allowed_pairs.add(tuple(sorted([u, v])))

        pruned = nx.DiGraph()
        for n, d in base_graph.nodes(data=True):
            pruned.add_node(n, **d)

        for u, v, d in base_graph.edges(data=True):
            if tuple(sorted([u, v])) in allowed_pairs:
                pruned.add_edge(u, v, **d)

        base_graph = pruned

    if not display_all_nodes:
        isolates = list(nx.isolates(base_graph))
        base_graph.remove_nodes_from(isolates)

    if base_graph.number_of_nodes() > max_nodes:
        degrees = dict(base_graph.degree())
        top_nodes = sorted(degrees.keys(), key=lambda n: degrees[n], reverse=True)[:max_nodes]
        base_graph = base_graph.subgraph(top_nodes).copy()
        if not display_all_nodes:
            isolates = list(nx.isolates(base_graph))
            base_graph.remove_nodes_from(isolates)

    return base_graph

PATH_COLORS = GROUP_COLORS[:8]

def generate_svg_graph(graph, positions, width=1200, height=800,
                       show_labels=True, show_arrows=True, dark_mode=False):
    if not graph or not positions:
        bg_col = P.SLATE_800 if dark_mode else P.WHITE
        text_col = P.SLATE_300
        return f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}"><rect width="100%" height="100%" fill="{bg_col}"/><text x="50%" y="50%" fill="{text_col}" font-family="Arial, sans-serif" font-size="16" text-anchor="middle">No relationships to display</text></svg>'

    bg_color = P.SLATE_800 if dark_mode else P.WHITE
    edge_stroke = P.SLATE_500 if dark_mode else P.SLATE_300
    arrow_color = P.SLATE_300 if dark_mode else P.SLATE_500
    label_color = P.SLATE_100 if dark_mode else P.SLATE_800

    degrees = dict(graph.degree())
    max_deg = max(degrees.values()) if degrees else 1

    svg_lines = []
    svg_lines.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">')
    svg_lines.append('<defs>')
    if show_arrows:
        svg_lines.append(
            f'<marker id="arrow" viewBox="0 0 10 10" refX="22" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
            f'<path d="M 0 1.5 L 8 5 L 0 8.5 z" fill="{arrow_color}"/>'
            '</marker>'
        )
    svg_lines.append(
        '<filter id="shadow" x="-20%" y="-20%" width="140%" height="140%">'
        '<feDropShadow dx="0" dy="2" stdDeviation="3" flood-opacity="0.15"/>'
        '</filter>'
    )
    svg_lines.append('</defs>')

    svg_lines.append(f'<rect width="100%" height="100%" fill="{bg_color}"/>')

    svg_lines.append('<g id="edges">')
    for u, v, data in graph.edges(data=True):
        if u not in positions or v not in positions:
            continue
        x1, y1 = positions[u]
        x2, y2 = positions[v]
        w = data.get("weight", 1.0)
        stroke_w = max(1.2, min(5.5, 1.0 + math.log1p(w) * 1.1))
        title = html.escape(str(data.get("sample_title", "")))

        p_id = data.get("path_id", 0)
        if p_id > 0 and graph.graph.get("is_shortest_path", False):
            c_idx = (p_id - 1) % len(PATH_COLORS)
            c_stroke = PATH_COLORS[c_idx]
            opacity = "0.9"
        else:
            c_stroke = edge_stroke
            opacity = "0.65"

        marker_attr = ' marker-end="url(#arrow)"' if show_arrows else ''
        svg_lines.append(
            f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{c_stroke}" stroke-width="{stroke_w:.1f}"{marker_attr} stroke-opacity="{opacity}">'
            f'<title>{html.escape(u)} -> {html.escape(v)} (Weight: {w:.0f}, Path: {p_id})\n{title}</title>'
            '</line>'
        )
    svg_lines.append('</g>')

    svg_lines.append('<g id="nodes">')
    for node, (x, y) in positions.items():
        deg = degrees.get(node, 1)
        r = max(8.0, min(24.0, 8.0 + (deg / max(1, max_deg)) * 16.0))
        n_type = graph.nodes[node].get("type", "Entity")
        n_color = NODE_COLORS.get(n_type, NODE_COLORS["Entity"])

        is_path_mode = graph.graph.get("is_shortest_path", False)
        start_node_name = graph.graph.get("start_node")
        finish_node_name = graph.graph.get("finish_node")
        is_start = is_path_mode and (node == start_node_name)
        is_finish = is_path_mode and (node == finish_node_name)

        if is_start:
            svg_lines.append(
                f'<circle cx="{x}" cy="{y}" r="{r + 6.0:.1f}" fill="none" stroke="{P.EMERALD_500}" stroke-width="4" stroke-opacity="0.5"/>'
            )
            stroke_ring = P.EMERALD_500
            stroke_ring_w = "3.5"
        elif is_finish:
            svg_lines.append(
                f'<circle cx="{x}" cy="{y}" r="{r + 6.0:.1f}" fill="none" stroke="{P.DANGER}" stroke-width="4" stroke-opacity="0.5"/>'
            )
            stroke_ring = P.DANGER
            stroke_ring_w = "3.5"
        else:
            stroke_ring = bg_color
            stroke_ring_w = "2.5"

        role_label = ""
        if is_start:
            role_label = " [START]"
        elif is_finish:
            role_label = " [FINISH]"

        svg_lines.append(
            f'<circle cx="{x}" cy="{y}" r="{r:.1f}" fill="{n_color}" stroke="{stroke_ring}" stroke-width="{stroke_ring_w}" filter="url(#shadow)">'
            f'<title>{html.escape(node)}{role_label} ({n_type})\nDegree: {deg}</title>'
            '</circle>'
        )

        if show_labels:
            clean_name = html.escape(node) + role_label
            svg_lines.append(
                f'<text x="{x}" y="{y + r + 13:.1f}" fill="{label_color}" font-family="Arial, sans-serif" font-size="11" font-weight="600" text-anchor="middle" paint-order="stroke" stroke="{bg_color}" stroke-width="3.5" stroke-linejoin="round">'
                f'{clean_name}'
                '</text>'
            )
    svg_lines.append('</g>')

    svg_lines.append('</svg>')
    return "\n".join(svg_lines)
