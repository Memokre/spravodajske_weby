_NEWS_PRESETS = {
    "DAILY NEWS": {
        "cluster_threshold": 0.40,
        "novelty_threshold": 0.90,
        "ner_weight": 0.45,
        "baseline_match_similarity": 0.30,
        "min_articles": 2,
        "min_sources": 2,
        "half_life_days": 2,
    },
    "ONGOING THEMES": {
        "cluster_threshold": 0.26,
        "novelty_threshold": 0.82,
        "ner_weight": 0.25,
        "baseline_match_similarity": 0.22,
        "min_articles": 3,
        "min_sources": 2,
        "half_life_days": 5,
    },
    "SPARSE THEMES": {
        "cluster_threshold": 0.35,
        "novelty_threshold": 0.88,
        "ner_weight": 0.40,
        "baseline_match_similarity": 0.26,
        "min_articles": 2,
        "min_sources": 1,
        "half_life_days": 3,
    },
}

_METHOD_PRESETS = {
    ("DAILY NEWS", "nmf"): {"nmf_topics": 35, "nmf_min_weight": 0.24},
    ("ONGOING THEMES", "nmf"): {"nmf_topics": 18, "nmf_min_weight": 0.26},
    ("SPARSE THEMES", "nmf"): {"nmf_topics": 25, "nmf_min_weight": 0.22},
    ("DAILY NEWS", "bertopic"): {"hdbscan_min_cluster": 4, "umap_neighbors": 10},
    ("ONGOING THEMES", "bertopic"): {"hdbscan_min_cluster": 8, "umap_neighbors": 20},
    ("SPARSE THEMES", "bertopic"): {"hdbscan_min_cluster": 3, "umap_neighbors": 8},
}
