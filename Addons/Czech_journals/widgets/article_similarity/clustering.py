import numpy as np

def compute_similarity_matrix(embeddings):
    norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
    norms[norms == 0] = 1e-10
    normalized = embeddings / norms
    sim_matrix = np.dot(normalized, normalized.T)
    np.fill_diagonal(sim_matrix, 1.0)
    return np.clip(sim_matrix, -1.0, 1.0)

def cluster_articles(sim_matrix, threshold=0.7):
    n = sim_matrix.shape[0]
    if n == 0:
        return np.array([], dtype=int)
    if n == 1:
        return np.array([1], dtype=int)
    from sklearn.cluster import AgglomerativeClustering
    dist_matrix = np.clip(1.0 - sim_matrix, 0.0, 2.0)
    dist_matrix = 0.5 * (dist_matrix + dist_matrix.T)
    np.fill_diagonal(dist_matrix, 0.0)
    dist_matrix = np.ascontiguousarray(dist_matrix, dtype=np.float64)
    dist_thresh = max(0.001, 1.0 - threshold)
    agg = AgglomerativeClustering(
        metric="precomputed",
        linkage="complete",
        distance_threshold=dist_thresh,
        n_clusters=None
    )
    labels = agg.fit_predict(dist_matrix)
    return labels + 1

def compute_group_statistics(labels, sim_matrix, titles=None):
    if len(labels) == 0:
        return []
    unique_labels = sorted(list(set(labels)))
    stats = []
    for g_id in unique_labels:
        indices = np.where(labels == g_id)[0]
        size = len(indices)
        if size == 1:
            avg_sim = 1.0
            medoid_idx = indices[0]
        else:
            sub_mat = sim_matrix[np.ix_(indices, indices)]
            upper_tri = sub_mat[np.triu_indices(size, k=1)]
            avg_sim = float(np.mean(upper_tri)) if len(upper_tri) > 0 else 1.0
            sums = np.sum(sub_mat, axis=1)
            best_local = int(np.argmax(sums))
            medoid_idx = indices[best_local]
        medoid_title = ""
        if titles and medoid_idx < len(titles):
            medoid_title = str(titles[medoid_idx]).strip()
        if not medoid_title:
            medoid_title = f"Article #{medoid_idx + 1}"
        stats.append({
            "group_id": int(g_id),
            "size": int(size),
            "avg_similarity": round(avg_sim, 4),
            "medoid_idx": int(medoid_idx),
            "medoid_title": medoid_title,
            "member_indices": indices.tolist()
        })
    return stats

def filter_article_groups(group_stats, mode="all", top_n=3, selected_group_ids=None, exclude_singletons=False):
    filtered = group_stats
    if exclude_singletons:
        filtered = [g for g in filtered if g["size"] > 1]
    if mode == "all":
        return sorted(filtered, key=lambda x: (x["size"], x["avg_similarity"]), reverse=True)
    if mode == "top_size":
        sorted_by_size = sorted(filtered, key=lambda x: (x["size"], x["avg_similarity"]), reverse=True)
        return sorted_by_size[:top_n]
    if mode == "top_strength":
        multi_member = [g for g in filtered if g["size"] > 1]
        if not multi_member:
            multi_member = filtered
        sorted_by_strength = sorted(multi_member, key=lambda x: (x["avg_similarity"], x["size"]), reverse=True)
        return sorted_by_strength[:top_n]
    if mode == "manual":
        if selected_group_ids is None:
            return filtered
        id_set = set(selected_group_ids)
        return [g for g in filtered if g["group_id"] in id_set]
    return filtered
