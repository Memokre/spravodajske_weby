import hashlib
import math
import os
import re
import numpy as np
from scipy.sparse import csr_matrix, hstack, issparse, vstack
from sklearn.cluster import AgglomerativeClustering, HDBSCAN
from sklearn.decomposition import NMF, PCA
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

_TOKEN_RE = re.compile(r"\b[^\W\d_]{2,}\b", re.UNICODE)
_CZECH_STOPS = {
    "a", "aby", "aj", "ale", "ani", "ano", "asi", "aspoň", "až", "bez", "bude",
    "budem", "budeme", "budete", "budeš", "budou", "by", "byl", "byla", "byli",
    "bylo", "byly", "byt", "být", "co", "což", "cz", "či", "další", "dnes", "do",
    "ho", "i", "jak", "jako", "je", "jeho", "jej", "její", "jejich", "jen", "jenž",
    "ještě", "ji", "jinak", "již", "jsem", "jseš", "jsme", "jsou", "jste", "k",
    "kam", "kde", "kdo", "kdy", "když", "ke", "která", "které", "kterou", "který",
    "kteří", "ku", "má", "mají", "mám", "máme", "máte", "máš", "mezi", "mi",
    "mně", "mnou", "mít", "může", "můžou", "na", "nad", "nám", "námi", "nás",
    "náš", "naše", "naši", "ne", "nebo", "než", "ni", "nic", "ní", "ním", "nimi",
    "no", "o", "od", "ode", "on", "ona", "oni", "ono", "ony", "po", "pod",
    "podle", "pokud", "pouze", "prý", "pro", "proč", "proto", "protože", "před",
    "přes", "při", "s", "se", "si", "sice", "skoro", "snad", "spolu", "své",
    "svých", "svým", "svými", "ta", "tak", "také", "taky", "takže", "tam", "tato",
    "te", "ted", "tedy", "ten", "tento", "ti", "tím", "tímto", "to", "toho",
    "tohoto", "tom", "tomto", "tomu", "toto", "tu", "tuto", "tvá", "tvé", "ty",
    "tyto", "u", "už", "v", "vám", "vámi", "vás", "váš", "vaše", "ve", "více",
    "však", "všechen", "všechno", "vy", "z", "za", "zda", "zde", "ze", "zpět",
    "že", "the", "and", "for", "with", "that", "this", "from", "are", "was",
    "říká", "řekl", "řekla", "uvedl", "uvedla", "sdělil", "sdělila", "tvrdí",
    "kvůli", "lidí", "lidé", "člověk", "česko", "česku", "česka", "český",
    "česká", "české", "českých", "českém", "nový", "nová", "nové", "nových",
    "první", "druhý", "let", "rok", "roce", "roku", "letý", "společnost",
    "společnosti", "místo", "místě", "země", "stát", "státu", "vláda", "vlády",
    "dny", "den", "týden", "měsíc", "velmi", "téměř", "přesto", "zatím", "navíc",
}

BERTOPIC_MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

def vectorize_tfidf(baseline_texts, target_texts, baseline_ners=None, target_ners=None, ner_weight=0.35):
    n_base = len(baseline_texts)
    n_target = len(target_texts)
    if n_target == 0:
        return None, None, None

    fit_count = n_base if n_base > 0 else n_target
    min_df = 2 if fit_count >= 5 else 1
    vectorizer = TfidfVectorizer(
        ngram_range=(1, 2),
        sublinear_tf=True,
        min_df=min_df,
        max_features=25000,
        token_pattern=r"(?u)\b[^\W\d_]{2,}\b",
        stop_words=list(_CZECH_STOPS),
    )
    try:
        if n_base > 0:
            try:
                mat_b_text = normalize(vectorizer.fit_transform(baseline_texts), norm="l2", axis=1, copy=False)
                mat_t_text = normalize(vectorizer.transform(target_texts), norm="l2", axis=1, copy=False)
            except ValueError:
                try:
                    mat_t_text = normalize(vectorizer.fit_transform(target_texts), norm="l2", axis=1, copy=False)
                    mat_b_text = normalize(vectorizer.transform(baseline_texts), norm="l2", axis=1, copy=False)
                except ValueError:
                    return None, None, None
        else:
            mat_b_text = None
            try:
                mat_t_text = normalize(vectorizer.fit_transform(target_texts), norm="l2", axis=1, copy=False)
            except ValueError:
                return None, None, None
    except ValueError:
        vectorizer = TfidfVectorizer(
            ngram_range=(1, 2),
            sublinear_tf=True,
            min_df=1,
            max_features=25000,
            token_pattern=r"(?u)\b\w+\b",
        )
        if n_base > 0:
            try:
                mat_b_text = normalize(vectorizer.fit_transform(baseline_texts), norm="l2", axis=1, copy=False)
                mat_t_text = normalize(vectorizer.transform(target_texts), norm="l2", axis=1, copy=False)
            except ValueError:
                try:
                    mat_t_text = normalize(vectorizer.fit_transform(target_texts), norm="l2", axis=1, copy=False)
                    mat_b_text = normalize(vectorizer.transform(baseline_texts), norm="l2", axis=1, copy=False)
                except ValueError:
                    return None, None, None
        else:
            mat_b_text = None
            try:
                mat_t_text = normalize(vectorizer.fit_transform(target_texts), norm="l2", axis=1, copy=False)
            except ValueError:
                return None, None, None

    has_ner = (
        ner_weight > 0.0
        and target_ners is not None
        and any(target_ners)
    )
    if has_ner:
        b_ners = list(baseline_ners) if baseline_ners else [""] * n_base
        ner_fit_docs = b_ners if (n_base > 0 and any(b_ners)) else list(target_ners)
        vec_ner = TfidfVectorizer(
            ngram_range=(1, 1),
            sublinear_tf=True,
            min_df=min_df if len(ner_fit_docs) >= 5 else 1,
            max_features=15000,
            token_pattern=r"(?u)\S+",
            lowercase=False,
        )
        try:
            vec_ner.fit(ner_fit_docs)
            alpha = max(0.1, min(1.0, 1.0 - float(ner_weight)))
            mat_t_ner = normalize(vec_ner.transform(target_ners), norm="l2", axis=1, copy=False)
            T = normalize(
                hstack([mat_t_text * math.sqrt(alpha), mat_t_ner * math.sqrt(1.0 - alpha)]).tocsr(),
                norm="l2",
                axis=1,
                copy=False,
            )
            if mat_b_text is not None:
                mat_b_ner = normalize(vec_ner.transform(b_ners), norm="l2", axis=1, copy=False)
                B = normalize(
                    hstack([mat_b_text * math.sqrt(alpha), mat_b_ner * math.sqrt(1.0 - alpha)]).tocsr(),
                    norm="l2",
                    axis=1,
                    copy=False,
                )
            else:
                B = None
        except ValueError:
            B, T = mat_b_text, mat_t_text
    else:
        B, T = mat_b_text, mat_t_text

    return B, T, vectorizer


def _online_centroid_clustering(T, cluster_threshold):
    n, d = T.shape
    labels = np.full(n, -1, dtype=int)
    cap = min(n, 256)
    c_sum = np.zeros((cap, d), dtype=np.float32)
    c_norm = np.zeros((cap, d), dtype=np.float32)
    n_c = 0
    rng = np.random.RandomState(42)
    order = rng.permutation(n)
    for i in order:
        vec = T[i]
        vec_d = vec.toarray().ravel().astype(np.float32) if issparse(vec) else np.asarray(vec, dtype=np.float32).ravel()
        if float(np.linalg.norm(vec_d)) <= 1e-12:
            continue
        if n_c == 0:
            c_sum[0] = vec_d
            c_norm[0] = vec_d
            labels[i] = 0
            n_c = 1
            continue
        sims = c_norm[:n_c] @ vec_d
        best_idx = int(np.argmax(sims))
        if float(sims[best_idx]) >= cluster_threshold:
            c_sum[best_idx] += vec_d
            norm = float(np.linalg.norm(c_sum[best_idx]))
            c_norm[best_idx] = (c_sum[best_idx] / norm) if norm > 0.0 else c_sum[best_idx]
            labels[i] = best_idx
        else:
            if n_c >= cap:
                new_cap = cap * 2
                new_sum = np.zeros((new_cap, d), dtype=np.float32)
                new_sum[:n_c] = c_sum[:n_c]
                c_sum = new_sum
                new_norm = np.zeros((new_cap, d), dtype=np.float32)
                new_norm[:n_c] = c_norm[:n_c]
                c_norm = new_norm
                cap = new_cap
            c_sum[n_c] = vec_d
            c_norm[n_c] = vec_d
            labels[i] = n_c
            n_c += 1
    return labels


def cluster_target_vectors(T, cluster_threshold=0.30):
    n = T.shape[0]
    if n == 0:
        return np.array([], dtype=int)
    if n == 1:
        return np.array([0], dtype=int)

    if n <= 1500:
        sim_mat = (T @ T.T).toarray() if issparse(T) else np.dot(T, T.T)
        dist_mat = np.clip(1.0 - sim_mat, 0.0, 2.0)
        np.fill_diagonal(dist_mat, 0.0)
        model = AgglomerativeClustering(
            n_clusters=None,
            metric="precomputed",
            linkage="average",
            distance_threshold=max(0.01, min(0.99, 1.0 - cluster_threshold)),
        )
        return model.fit_predict(dist_mat)

    return _online_centroid_clustering(T, cluster_threshold)


def cluster_target_nmf(T, n_topics=25, min_weight=0.22):
    n = T.shape[0]
    if n == 0:
        return np.array([], dtype=int)
    if n == 1:
        return np.array([0], dtype=int)

    k = min(max(2, int(n_topics)), max(2, n // 3))
    nmf = NMF(n_components=k, init="nndsvd", random_state=42, max_iter=300)
    W = nmf.fit_transform(T)
    row_sums = W.sum(axis=1, keepdims=True)
    W_norm = np.divide(W, np.maximum(row_sums, 1e-12))
    best_comp = np.argmax(W_norm, axis=1)
    best_share = W_norm[np.arange(n), best_comp]

    labels = np.full(n, -1, dtype=int)
    for idx in range(n):
        if best_share[idx] >= min_weight and row_sums[idx, 0] > 1e-6:
            labels[idx] = int(best_comp[idx])
    return labels


def is_bertopic_model_available(model_name=BERTOPIC_MODEL_NAME):
    try:
        from huggingface_hub import try_to_load_from_cache

        cfg = try_to_load_from_cache(model_name, "config.json")
        if not isinstance(cfg, str) or not os.path.exists(cfg):
            return False
        for weight_file in ("model.safetensors", "pytorch_model.bin"):
            w = try_to_load_from_cache(model_name, weight_file)
            if isinstance(w, str) and os.path.exists(w):
                return True
        return False
    except Exception:
        return False


def _resolve_embedding_cache_dir():
    base = os.environ.get("CZECH_JOURNALS_DATA_DIR")
    if not base:
        base = os.path.join(os.path.expanduser("~"), ".orange-czech-journals")
    cache_dir = os.path.join(base, "cache", "dynamic_themes_emb")
    os.makedirs(cache_dir, exist_ok=True)
    return cache_dir


def _compute_sentence_embeddings(
    texts,
    model_name=BERTOPIC_MODEL_NAME,
    batch_size=32,
    use_cache=True,
    progress_cb=None,
):
    import json
    import subprocess
    import sys
    import tempfile

    cache_path = None
    if use_cache:
        cache_dir = _resolve_embedding_cache_dir()
        digest = hashlib.md5(
            (model_name + "\n" + "\n".join(t[:200] for t in texts)).encode("utf-8")
        ).hexdigest()[:12]
        cache_path = os.path.join(cache_dir, f"emb_{digest}_{len(texts)}.npz")
        if os.path.exists(cache_path):
            if progress_cb is not None:
                progress_cb(100)
            return np.load(cache_path)["embeddings"]

    runner = os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        "common",
        "embed_runner.py",
    )
    in_fd, in_path = tempfile.mkstemp(suffix=".json")
    out_path = cache_path
    temp_out = False
    if out_path is None:
        out_fd, out_path = tempfile.mkstemp(suffix=".npz")
        os.close(out_fd)
        temp_out = True
    try:
        with os.fdopen(in_fd, "w", encoding="utf-8") as f:
            json.dump(
                {"texts": list(texts), "model_name": model_name, "batch_size": int(batch_size)},
                f,
                ensure_ascii=False,
            )
        kwargs = {
            "stdout": subprocess.PIPE,
            "stderr": subprocess.PIPE,
            "text": True,
            "encoding": "utf-8",
            "errors": "replace",
        }
        if sys.platform == "win32":
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
        proc = subprocess.Popen([sys.executable, runner, in_path, out_path], **kwargs)
        for line in proc.stdout:
            line = line.strip()
            if line.startswith("PROGRESS:") and progress_cb is not None:
                try:
                    progress_cb(int(line.split(":", 1)[1]))
                except ValueError:
                    pass
        stderr_out = proc.stderr.read() if proc.stderr else ""
        rc = proc.wait()
        if rc != 0:
            err = (stderr_out or "").strip()[-800:]
            raise RuntimeError(f"Embedding subprocess failed (exit {rc}): {err}")
        return np.load(out_path)["embeddings"]
    finally:
        if os.path.exists(in_path):
            try:
                os.remove(in_path)
            except OSError:
                pass
        if temp_out and out_path and os.path.exists(out_path):
            try:
                os.remove(out_path)
            except OSError:
                pass


def cluster_target_bertopic(
    texts,
    min_cluster_size=5,
    umap_neighbors=15,
    use_cache=True,
):
    n = len(texts)
    if n == 0:
        return np.array([], dtype=int)
    if n < 4:
        return np.zeros(n, dtype=int)

    embs = _compute_sentence_embeddings(texts, use_cache=use_cache)
    n_neighbors = min(max(2, int(umap_neighbors)), max(2, n - 1))
    n_components = min(5, max(2, n - 2))

    try:
        import umap

        reducer = umap.UMAP(
            n_neighbors=n_neighbors,
            n_components=n_components,
            min_dist=0.0,
            metric="cosine",
            random_state=42,
        )
        reduced = reducer.fit_transform(embs)
    except ImportError:
        n_pca = min(15, n - 1, embs.shape[1])
        reduced = PCA(n_components=max(2, n_pca), random_state=42).fit_transform(embs)
        reduced = normalize(reduced, norm="l2")

    clusterer = HDBSCAN(
        min_cluster_size=min(max(2, int(min_cluster_size)), n),
        min_samples=2,
        metric="euclidean",
        copy=True,
    )
    return clusterer.fit_predict(reduced)
