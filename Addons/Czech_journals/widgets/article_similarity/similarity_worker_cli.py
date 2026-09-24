try:
    import sentencepiece
except Exception:
    pass

import os
import sys
import pickle
import traceback
import argparse
import numpy as np

current_dir = os.path.dirname(os.path.abspath(__file__))
addon_root = os.path.abspath(os.path.join(current_dir, "..", "..", ".."))
if addon_root not in sys.path:
    sys.path.insert(0, addon_root)

if hasattr(sys.stdin, "reconfigure"):
    sys.stdin.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from Addons.Czech_journals.widgets.article_similarity.models import (
    load_similarity_engine,
    compute_embeddings
)
from Addons.Czech_journals.widgets.article_similarity.clustering import (
    compute_similarity_matrix,
    cluster_articles,
    compute_group_statistics
)
from Addons.Czech_journals.widgets.article_similarity.entity_topic_similarity import (
    compute_topic_similarity_matrix,
    compute_ner_similarity_matrix
)
from Addons.Czech_journals.widgets.article_similarity.debug_logger import (
    init_crash_handlers,
    log_trace,
    log_error
)

def emit_status(msg):
    sys.stderr.write(f"STATUS:{msg}\n")
    sys.stderr.flush()

def emit_progress(val):
    sys.stderr.write(f"PROGRESS:{float(val):.1f}\n")
    sys.stderr.flush()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    init_crash_handlers()
    log_trace("CLI.start", f"input={args.input}")

    try:
        with open(args.input, "rb") as f:
            payload = pickle.load(f)

        basis = payload.get("basis", "content")
        titles = payload.get("titles", [])
        threshold = payload.get("threshold", 0.92)
        n_docs = len(titles)

        if n_docs == 0:
            res = {
                "embeddings": np.zeros((0, 1), dtype=np.float32),
                "similarity_matrix": np.zeros((0, 0), dtype=np.float32),
                "labels": [],
                "group_stats": [],
                "titles": []
            }
            with open(args.output, "wb") as f:
                pickle.dump(res, f)
            emit_progress(100.0)
            sys.stderr.write("SUCCESS\n")
            sys.stderr.flush()
            return

        embeddings = None
        if basis == "content":
            texts = payload.get("texts", [])
            model_meta = payload.get("model_meta", {})
            num_threads = payload.get("num_threads", 4)
            emit_status(f"Loading similarity engine: {model_meta.get('name', 'Unknown')}...")
            emit_progress(10.0)
            log_trace("CLI.load_engine", model_meta.get("key"))
            engine = load_similarity_engine(model_meta, num_threads)

            emit_status("Computing document representations...")
            emit_progress(20.0)

            def on_embed_progress(pct):
                mapped = 20.0 + (pct * 0.60)
                emit_progress(mapped)

            log_trace("CLI.compute_embeddings", f"count={n_docs}")
            embeddings = compute_embeddings(engine, texts, progress_callback=on_embed_progress)
            log_trace("CLI.embeddings_done", f"shape={embeddings.shape}")
            emit_progress(82.0)

            emit_status("Computing pairwise cosine similarity matrix...")
            log_trace("CLI.compute_similarity_matrix")
            sim_matrix = compute_similarity_matrix(embeddings)
            emit_progress(90.0)

        elif basis == "topics":
            raw_topics = payload.get("raw_topics", [])
            topic_metric = payload.get("topic_metric", "cosine")
            emit_status("Building topic probability matrix across corpus...")
            emit_progress(30.0)
            log_trace("CLI.compute_topic_matrix", f"metric={topic_metric}")
            sim_matrix = compute_topic_similarity_matrix(raw_topics, metric=topic_metric)
            emit_progress(90.0)

        elif basis == "ner":
            doc_entity_lists = payload.get("doc_entity_lists", [])
            ner_metric = payload.get("ner_metric", "jaccard")
            min_shared = payload.get("min_shared", 1)
            emit_status(f"Matching entity overlap with {ner_metric.upper()} metric...")
            emit_progress(30.0)
            log_trace("CLI.compute_ner_matrix", f"metric={ner_metric}, min_shared={min_shared}")
            sim_matrix = compute_ner_similarity_matrix(doc_entity_lists, metric=ner_metric, min_shared=min_shared)
            emit_progress(90.0)

        else:
            raise ValueError(f"Unknown similarity basis: {basis}")

        emit_status(f"Clustering articles with complete linkage (threshold={threshold:.2f})...")
        log_trace("CLI.cluster_articles", f"threshold={threshold}")
        labels = cluster_articles(sim_matrix, threshold=threshold)
        emit_progress(95.0)

        emit_status("Calculating group medoids and headline representatives...")
        log_trace("CLI.compute_group_statistics")
        group_stats = compute_group_statistics(labels, sim_matrix, titles)
        emit_progress(98.0)

        result = {
            "embeddings": embeddings,
            "similarity_matrix": sim_matrix,
            "labels": labels,
            "group_stats": group_stats,
            "titles": titles
        }

        with open(args.output, "wb") as f:
            pickle.dump(result, f, protocol=pickle.HIGHEST_PROTOCOL)

        log_trace("CLI.finished_successfully", f"groups={len(group_stats)}")
        emit_status(f"Group discovery complete: {len(group_stats)} distinct groups found.")
        emit_progress(100.0)
        sys.stderr.write("SUCCESS\n")
        sys.stderr.flush()
    except Exception as e:
        log_error("similarity_worker_cli.main", e)
        traceback.print_exc(file=sys.stderr)
        sys.stderr.write(f"ERROR:{str(e)}\n")
        sys.stderr.flush()
        sys.exit(1)

if __name__ == "__main__":
    main()
