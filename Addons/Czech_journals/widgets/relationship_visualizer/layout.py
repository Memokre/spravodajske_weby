import math


def compute_positions(graph, width=1200, height=800):
    n_nodes = graph.number_of_nodes()
    if n_nodes == 0:
        return {}
    import networkx as nx

    padding = 100
    usable_w = width - 2 * padding
    usable_h = height - 2 * padding

    is_path = graph.graph.get("is_shortest_path", False)
    if is_path:
        root = graph.graph.get("start_node")
        if not root or root not in graph:
            in_degrees = dict(graph.in_degree())
            sources = [n for n, deg in in_degrees.items() if deg == 0]
            root = sources[0] if sources else list(graph.nodes())[0]

        target_node = graph.graph.get("finish_node")
        if not target_node or target_node not in graph:
            out_degrees = dict(graph.out_degree())
            sinks = [n for n, deg in out_degrees.items() if deg == 0 and n != root]
            target_node = sinks[0] if sinks else None

        if not target_node or target_node == root:
            return {n: (round(padding + usable_w / 2.0, 1), round(padding + usable_h / 2.0, 1)) for n in graph.nodes()}

        raw_paths = []
        try:
            raw_paths = list(nx.all_simple_paths(graph, source=root, target=target_node, cutoff=15))
        except Exception:
            pass

        if not raw_paths:
            try:
                raw_paths = list(nx.all_simple_paths(graph.to_undirected(), source=root, target=target_node, cutoff=15))
            except Exception:
                pass

        if not raw_paths:
            try:
                sp = nx.shortest_path(graph, source=root, target=target_node)
                raw_paths = [sp]
            except Exception:
                try:
                    sp = nx.shortest_path(graph.to_undirected(), source=root, target=target_node)
                    raw_paths = [sp]
                except Exception:
                    raw_paths = []

        def get_path_id(p):
            for u, v in zip(p[:-1], p[1:]):
                if graph.has_edge(u, v):
                    pid = graph[u][v].get("path_id", 0)
                    if pid > 0:
                        return pid
            return 9999

        raw_paths.sort(key=lambda p: (get_path_id(p), len(p)))

        dist_from_root = {}
        dist_to_target = {}

        is_dag = False
        try:
            is_dag = nx.is_directed_acyclic_graph(graph)
        except Exception:
            is_dag = False

        if is_dag:
            topo = list(nx.topological_sort(graph))
            dist_from_root[root] = 0
            for u in topo:
                if u in dist_from_root:
                    for v in graph.successors(u):
                        dist_from_root[v] = max(dist_from_root.get(v, 0), dist_from_root[u] + 1)
            dist_to_target[target_node] = 0
            for u in reversed(topo):
                for v in graph.successors(u):
                    if v in dist_to_target:
                        dist_to_target[u] = max(dist_to_target.get(u, 0), dist_to_target[v] + 1)
        else:
            for n in graph.nodes():
                if n == root:
                    dist_from_root[n] = 0
                else:
                    try:
                        all_p = list(nx.all_simple_paths(graph, source=root, target=n, cutoff=15))
                        dist_from_root[n] = max(len(p) - 1 for p in all_p) if all_p else 1
                    except Exception:
                        try:
                            dist_from_root[n] = nx.shortest_path_length(graph, source=root, target=n)
                        except Exception:
                            dist_from_root[n] = 1

                if n == target_node:
                    dist_to_target[n] = 0
                else:
                    try:
                        all_p = list(nx.all_simple_paths(graph, source=n, target=target_node, cutoff=15))
                        dist_to_target[n] = max(len(p) - 1 for p in all_p) if all_p else 1
                    except Exception:
                        try:
                            dist_to_target[n] = nx.shortest_path_length(graph, source=n, target=target_node)
                        except Exception:
                            dist_to_target[n] = 1

        x_frac = {}
        for n in graph.nodes():
            if n == root:
                x_frac[n] = 0.0
            elif n == target_node:
                x_frac[n] = 1.0
            else:
                df = dist_from_root.get(n, 1)
                dt = dist_to_target.get(n, 1)
                total = df + dt
                if total > 0:
                    x_frac[n] = df / total
                else:
                    x_frac[n] = 0.5

        topo_order = []
        if is_dag:
            topo_order = topo
        else:
            topo_order = sorted(graph.nodes(), key=lambda n: x_frac.get(n, 0.5))

        min_step = 0.12
        for u in topo_order:
            for v in graph.successors(u):
                if v != root:
                    if x_frac[v] <= x_frac[u] + min_step * 0.5:
                        x_frac[v] = min(1.0, x_frac[u] + min_step)

        node_paths = {}
        for p_idx, p in enumerate(raw_paths):
            for node in p:
                node_paths.setdefault(node, []).append(p_idx)

        num_paths = max(1, len(raw_paths))
        lane_assignments = {}
        for n in graph.nodes():
            if n == root or n == target_node:
                lane_assignments[n] = (num_paths - 1) / 2.0
            else:
                p_indices = node_paths.get(n, [])
                if p_indices:
                    lane_assignments[n] = sum(p_indices) / len(p_indices)
                else:
                    lane_assignments[n] = (num_paths - 1) / 2.0

        step_y = usable_h / (num_paths + 1) if num_paths > 1 else usable_h / 2.0
        positions = {}
        for n in graph.nodes():
            x = padding + x_frac[n] * usable_w
            if n == root or n == target_node:
                y = padding + usable_h / 2.0
            else:
                lane = lane_assignments[n]
                y = padding + (lane + 1) * step_y
            positions[n] = (round(x, 1), round(y, 1))

        node_list = list(graph.nodes())
        for i in range(len(node_list)):
            for j in range(i + 1, len(node_list)):
                n1 = node_list[i]
                n2 = node_list[j]
                x1, y1 = positions[n1]
                x2, y2 = positions[n2]
                if abs(x1 - x2) < 35.0 and abs(y1 - y2) < 35.0:
                    positions[n2] = (x2, round(y2 + 40.0, 1))

        return positions

    k_val = max(0.35, min(3.0, 2.8 / math.sqrt(max(1, n_nodes))))
    raw_pos = nx.spring_layout(graph, seed=42, k=k_val, iterations=120, weight=None)

    xs = [p[0] for p in raw_pos.values()]
    ys = [p[1] for p in raw_pos.values()]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)

    span_x = max_x - min_x if max_x > min_x else 1.0
    span_y = max_y - min_y if max_y > min_y else 1.0

    final_positions = {}
    for node, (x, y) in raw_pos.items():
        norm_x = (x - min_x) / span_x
        norm_y = (y - min_y) / span_y
        px = padding + norm_x * usable_w
        py = padding + norm_y * usable_h
        final_positions[node] = [px, py]

    node_list = list(final_positions.keys())
    min_dist = 75.0 if n_nodes <= 80 else (58.0 if n_nodes <= 180 else 44.0)
    for _ in range(30):
        moved = False
        for i in range(len(node_list)):
            n1 = node_list[i]
            x1, y1 = final_positions[n1]
            for j in range(i + 1, len(node_list)):
                n2 = node_list[j]
                x2, y2 = final_positions[n2]
                dx = x2 - x1
                dy = y2 - y1
                dist = math.hypot(dx, dy)
                if dist < min_dist:
                    if dist < 1e-4:
                        angle = ((i * 7 + j * 13) % 360) * math.pi / 180.0
                        ux, uy = math.cos(angle), math.sin(angle)
                    else:
                        ux, uy = dx / dist, dy / dist
                    push = (min_dist - dist) * 0.5
                    x1 = max(padding, min(width - padding, x1 - ux * push))
                    y1 = max(padding, min(height - padding, y1 - uy * push))
                    x2 = max(padding, min(width - padding, x2 + ux * push))
                    y2 = max(padding, min(height - padding, y2 + uy * push))
                    final_positions[n1] = [x1, y1]
                    final_positions[n2] = [x2, y2]
                    moved = True
        if not moved:
            break

    return {node: (round(pos[0], 1), round(pos[1], 1)) for node, pos in final_positions.items()}
