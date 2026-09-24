import json
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

def compute_topic_similarity_matrix(raw_topic_strings, metric="cosine"):
    n_docs = len(raw_topic_strings)
    if n_docs == 0:
        return np.zeros((0, 0), dtype=np.float32)

    topic_names_map = {}
    doc_topic_dicts = []

    for raw in raw_topic_strings:
        t_dict = {}
        if raw:
            try:
                parsed = json.loads(str(raw))
                if isinstance(parsed, list):
                    for item in parsed:
                        name = item.get("name", "").strip()
                        val = float(item.get("value", 0.0))
                        if name and val > 0:
                            t_dict[name] = val
                            if name not in topic_names_map:
                                topic_names_map[name] = len(topic_names_map)
            except Exception:
                pass
        doc_topic_dicts.append(t_dict)

    n_topics = len(topic_names_map)
    if n_topics == 0:
        sim = np.zeros((n_docs, n_docs), dtype=np.float32)
        np.fill_diagonal(sim, 1.0)
        return sim

    mat = np.zeros((n_docs, n_topics), dtype=np.float32)
    for i, t_dict in enumerate(doc_topic_dicts):
        for name, val in t_dict.items():
            col = topic_names_map[name]
            mat[i, col] = val

    if metric == "bhattacharyya":
        row_sums = mat.sum(axis=1, keepdims=True)
        row_sums[row_sums == 0] = 1.0
        mat_prob = mat / row_sums
        mat_sqrt = np.sqrt(mat_prob)
        sim = mat_sqrt @ mat_sqrt.T
    else:
        norms = np.linalg.norm(mat, axis=1, keepdims=True)
        norms[norms == 0] = 1e-10
        mat_norm = mat / norms
        sim = mat_norm @ mat_norm.T

    sim = np.clip(sim, 0.0, 1.0)
    sim = 0.5 * (sim + sim.T)
    np.fill_diagonal(sim, 1.0)
    return sim.astype(np.float32)

def compute_ner_similarity_matrix(doc_entity_lists, metric="jaccard", min_shared=1):
    n_docs = len(doc_entity_lists)
    if n_docs == 0:
        return np.zeros((0, 0), dtype=np.float32)

    unique_entities = {}
    cleaned_doc_entities = []

    for ents in doc_entity_lists:
        c_set = set()
        for e in ents:
            norm_e = str(e).strip().lower()
            if norm_e and len(norm_e) > 1 and norm_e not in ("?", "nan", "none"):
                c_set.add(norm_e)
                if norm_e not in unique_entities:
                    unique_entities[norm_e] = len(unique_entities)
        cleaned_doc_entities.append(c_set)

    n_unique = len(unique_entities)
    if n_unique == 0:
        sim = np.zeros((n_docs, n_docs), dtype=np.float32)
        np.fill_diagonal(sim, 1.0)
        return sim

    if metric == "tfidf":
        corpus_strings = [" ".join(sorted(list(c_set))) for c_set in cleaned_doc_entities]
        vec = TfidfVectorizer(token_pattern=r"\S+")
        tfidf_mat = vec.fit_transform(corpus_strings)
        dense_sim = (tfidf_mat @ tfidf_mat.T).toarray()
        if min_shared > 1:
            bin_mat = np.zeros((n_docs, n_unique), dtype=np.float32)
            for i, c_set in enumerate(cleaned_doc_entities):
                for e in c_set:
                    bin_mat[i, unique_entities[e]] = 1.0
            intersections = bin_mat @ bin_mat.T
            dense_sim = np.where(intersections >= min_shared, dense_sim, 0.0)
        np.fill_diagonal(dense_sim, 1.0)
        dense_sim = 0.5 * (dense_sim + dense_sim.T)
        return np.clip(dense_sim, 0.0, 1.0).astype(np.float32)

    bin_mat = np.zeros((n_docs, n_unique), dtype=np.float32)
    for i, c_set in enumerate(cleaned_doc_entities):
        for e in c_set:
            bin_mat[i, unique_entities[e]] = 1.0

    intersections = bin_mat @ bin_mat.T
    sizes = bin_mat.sum(axis=1)

    if metric == "overlap":
        min_sizes = np.minimum(sizes[:, None], sizes[None, :])
        with np.errstate(divide="ignore", invalid="ignore"):
            sim = np.where(min_sizes > 0, intersections / min_sizes, 0.0)
    else:
        unions = sizes[:, None] + sizes[None, :] - intersections
        with np.errstate(divide="ignore", invalid="ignore"):
            sim = np.where(unions > 0, intersections / unions, 0.0)

    if min_shared > 1:
        sim = np.where(intersections >= min_shared, sim, 0.0)

    sim = np.clip(sim, 0.0, 1.0)
    sim = 0.5 * (sim + sim.T)
    np.fill_diagonal(sim, 1.0)
    return sim.astype(np.float32)
