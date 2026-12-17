import hashlib
import json
import math
import os
import re
from collections import Counter, defaultdict
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import numpy as np
from scipy.spatial.distance import jensenshannon
from scipy.sparse import csr_matrix, hstack, issparse, vstack
from sklearn.cluster import AgglomerativeClustering, HDBSCAN
from sklearn.decomposition import NMF, PCA
from sklearn.feature_extraction.text import CountVectorizer, TfidfVectorizer
from sklearn.preprocessing import normalize


_TOKEN_RE = re.compile(r"\b[^\W\d_]{2,}\b", re.UNICODE)
_TRACKING_PARAM_PREFIXES = ("utm_", "fbclid", "gclid", "yclid", "mc_cid", "mc_eid", "ref")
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


def normalize_dedup_key(val, is_url=False):
    if val is None:
        return None
    s = str(val).strip()
    if not s or s.lower() in ("nan", "none", "null", "?", "-"):
        return None
    if is_url:
        try:
            parts = urlsplit(s)
            query_items = [
                (k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
                if not any(k.lower().startswith(p) for p in _TRACKING_PARAM_PREFIXES)
            ]
            clean_path = parts.path.rstrip("/")
            s = urlunsplit((
                parts.scheme.lower(),
                parts.netloc.lower(),
                clean_path,
                urlencode(query_items),
                "",
            ))
        except Exception:
            s = s.rstrip("/").lower()
    return s.lower()


def filter_baseline_indices(baseline_keys, target_keys, is_url=False, exclude_target=True):
    if not baseline_keys:
        return []
    if not exclude_target or not target_keys:
        return list(range(len(baseline_keys)))
    target_set = set()
    for raw in target_keys:
        k = normalize_dedup_key(raw, is_url=is_url)
        if k is not None:
            target_set.add(k)
    if not target_set:
        return list(range(len(baseline_keys)))
    kept = []
    for idx, raw in enumerate(baseline_keys):
        k = normalize_dedup_key(raw, is_url=is_url)
        if k is None or k not in target_set:
            kept.append(idx)
    return kept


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


BERTOPIC_MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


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
):
    cache_path = None
    if use_cache:
        cache_dir = _resolve_embedding_cache_dir()
        digest = hashlib.md5(
            (model_name + "\n" + "\n".join(t[:200] for t in texts)).encode("utf-8")
        ).hexdigest()[:12]
        cache_path = os.path.join(cache_dir, f"emb_{digest}_{len(texts)}.npz")
        if os.path.exists(cache_path):
            return np.load(cache_path)["embeddings"]

    import torch
    from transformers import AutoModel, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(model_name, local_files_only=True)
    model = AutoModel.from_pretrained(model_name, local_files_only=True)
    model.eval()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    model.to(device)

    all_embs = []
    with torch.no_grad():
        for start in range(0, len(texts), batch_size):
            batch = [t[:1000] for t in texts[start : start + batch_size]]
            enc = tokenizer(
                batch,
                padding=True,
                truncation=True,
                max_length=256,
                return_tensors="pt",
            ).to(device)
            out = model(**enc)
            mask = enc["attention_mask"].unsqueeze(-1).expand(out.last_hidden_state.size()).float()
            summed = torch.sum(out.last_hidden_state * mask, dim=1)
            counts = torch.clamp(mask.sum(dim=1), min=1e-9)
            all_embs.append((summed / counts).cpu().numpy())

    mat = normalize(np.vstack(all_embs), norm="l2")
    if cache_path is not None:
        np.savez_compressed(cache_path, embeddings=mat)
    return mat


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


def _kleinberg_bursts(counts, totals, s=2.0, gamma=1.0):
    n = len(counts)
    if n < 3 or sum(counts) == 0:
        return []

    total_c = float(sum(counts))
    total_n = float(sum(totals))
    if total_n <= 0:
        return []

    p0 = min(max(total_c / total_n, 1e-6), 0.99)
    p1 = min(p0 * max(float(s), 1.05), 0.999)
    tau = max(float(gamma), 0.05) * math.log(max(n, 2))

    def _neg_log_binom(c, m, p):
        if m <= 0:
            return 0.0
        c_clamped = min(max(float(c), 0.0), float(m))
        return -(
            c_clamped * math.log(max(p, 1e-12))
            + (m - c_clamped) * math.log(max(1.0 - p, 1e-12))
        )

    dp = np.zeros((n, 2), dtype=float)
    back = np.zeros((n, 2), dtype=int)
    dp[0, 0] = _neg_log_binom(counts[0], totals[0], p0)
    dp[0, 1] = _neg_log_binom(counts[0], totals[0], p1) + tau

    for t in range(1, n):
        e0 = _neg_log_binom(counts[t], totals[t], p0)
        e1 = _neg_log_binom(counts[t], totals[t], p1)
        if dp[t - 1, 0] <= dp[t - 1, 1]:
            dp[t, 0] = dp[t - 1, 0] + e0
            back[t, 0] = 0
        else:
            dp[t, 0] = dp[t - 1, 1] + e0
            back[t, 0] = 1

        stay_1 = dp[t - 1, 1] + e1
        jump_1 = dp[t - 1, 0] + tau + e1
        if jump_1 < stay_1:
            dp[t, 1] = jump_1
            back[t, 1] = 0
        else:
            dp[t, 1] = stay_1
            back[t, 1] = 1

    states = [0] * n
    states[-1] = 1 if dp[-1, 1] < dp[-1, 0] else 0
    for t in range(n - 1, 0, -1):
        states[t - 1] = back[t, states[t]]

    intervals = []
    start = None
    for idx, st in enumerate(states):
        if st == 1 and start is None:
            start = idx
        elif st == 0 and start is not None:
            weight = sum(
                _neg_log_binom(counts[k], totals[k], p0) - _neg_log_binom(counts[k], totals[k], p1)
                for k in range(start, idx)
            )
            intervals.append((start, idx - 1, float(weight)))
            start = None
    if start is not None:
        weight = sum(
            _neg_log_binom(counts[k], totals[k], p0) - _neg_log_binom(counts[k], totals[k], p1)
            for k in range(start, n)
        )
        intervals.append((start, n - 1, float(weight)))
    return intervals


def _detect_changepoints_l2(series):
    y = np.asarray(series, dtype=float)
    n = len(y)
    if n < 4:
        return []
    var = float(np.var(y))
    if var < 1e-12:
        return []
    penalty = 2.0 * math.log(n) * var

    csum = np.concatenate([[0.0], np.cumsum(y)])
    csum2 = np.concatenate([[0.0], np.cumsum(y * y)])

    def _seg_cost(a, b):
        length = b - a
        if length <= 0:
            return 0.0
        s1 = csum[b] - csum[a]
        s2 = csum2[b] - csum2[a]
        return s2 - (s1 * s1) / length

    dp = np.full(n + 1, np.inf)
    dp[0] = -penalty
    prev = np.zeros(n + 1, dtype=int)

    for b in range(1, n + 1):
        for a in range(b):
            if b - a < 2 and a > 0:
                continue
            cand = dp[a] + _seg_cost(a, b) + penalty
            if cand < dp[b]:
                dp[b] = cand
                prev[b] = a

    cps = []
    cur = n
    while cur > 0:
        a = prev[cur]
        if a > 0:
            cps.append(a)
        cur = a
    cps.reverse()
    return cps


def _compute_bin_term_shifts(texts, dates, member_indices, sorted_days):
    if not member_indices or len(sorted_days) < 2:
        return []
    cv = CountVectorizer(
        ngram_range=(1, 1),
        token_pattern=r"(?u)\b[^\W\d_]{3,}\b",
        stop_words=list(_CZECH_STOPS),
        min_df=2,
        max_features=3000,
    )
    cluster_texts = [texts[i] for i in member_indices]
    try:
        mat = cv.fit_transform(cluster_texts)
    except ValueError:
        return []
    vocab = cv.get_feature_names_out()
    if len(vocab) == 0:
        return []

    day_to_rows = defaultdict(list)
    for pos, idx in enumerate(member_indices):
        day_to_rows[dates[idx]].append(pos)

    prev_dist = None
    prev_day = None
    shifts = []
    for day in sorted_days:
        rows = day_to_rows.get(day, [])
        if len(rows) < 2:
            continue
        vec = np.asarray(mat[rows].sum(axis=0)).ravel().astype(float)
        tot = vec.sum()
        if tot <= 0:
            continue
        dist = vec / tot
        if prev_dist is not None:
            jsd = float(jensenshannon(prev_dist + 1e-9, dist + 1e-9))
            diff = dist - prev_dist
            gained_idx = np.argsort(-diff)[:3]
            lost_idx = np.argsort(diff)[:3]
            gained = [str(vocab[i]) for i in gained_idx if diff[i] > 0.01]
            lost = [str(vocab[i]) for i in lost_idx if diff[i] < -0.01]
            shifts.append((prev_day, day, jsd, gained, lost))
        prev_dist = dist
        prev_day = day
    return shifts


def _attach_burst_and_drift_overlays(themes, target_dates, target_texts, burst_s=2.0, burst_gamma=1.0):
    if not themes or not target_dates:
        return
    sorted_days = sorted({d for d in target_dates if d is not None})
    if not sorted_days:
        return
    day_totals = [sum(1 for d in target_dates if d == day) for day in sorted_days]
    day_to_pos = {d: i for i, d in enumerate(sorted_days)}

    for th in themes:
        members = th.get("member_indices", [])
        counts = [0] * len(sorted_days)
        for idx in members:
            d = target_dates[idx]
            if d in day_to_pos:
                counts[day_to_pos[d]] += 1
        rates = [c / max(tot, 1) for c, tot in zip(counts, day_totals)]
        bursts = _kleinberg_bursts(counts, day_totals, s=burst_s, gamma=burst_gamma)
        cps = _detect_changepoints_l2(rates)
        shifts = _compute_bin_term_shifts(target_texts, target_dates, members, sorted_days)

        th["burst_intervals"] = ", ".join(
            f"{sorted_days[s]}..{sorted_days[e]} (w={w:.1f})"
            for s, e, w in bursts
        )
        th["changepoint_dates"] = ", ".join(str(sorted_days[c]) for c in cps)
        if shifts:
            d1, d2, jsd, gained, lost = max(shifts, key=lambda x: x[2])
            g_str = ",".join(gained) if gained else "-"
            l_str = ",".join(lost) if lost else "-"
            th["top_word_shift"] = f"{d1}->{d2} JSD={jsd:.2f} (+{g_str} / -{l_str})"
        else:
            th["top_word_shift"] = ""


def score_novelty(C, B, top_m=5, chunk_size=50000):
    k = C.shape[0]
    if B is None or B.shape[0] == 0 or k == 0:
        return np.full(k, np.nan, dtype=float)

    if issparse(B):
        b_norms = np.asarray(B.multiply(B).sum(axis=1)).ravel()
    else:
        b_norms = np.sum(np.asarray(B) ** 2, axis=1)
    nz_mask = b_norms > 1e-12
    if not np.any(nz_mask):
        return np.full(k, np.nan, dtype=float)
    if not np.all(nz_mask):
        B = B[nz_mask]

    n_b = B.shape[0]
    eff_m = min(max(1, int(top_m)), n_b)

    if n_b <= chunk_size:
        sims = C @ B.T
        if issparse(sims):
            sims = sims.toarray()
        part = np.partition(sims, -eff_m, axis=1)[:, -eff_m:]
        return 1.0 - np.median(part, axis=1)

    top_chunks = []
    for start in range(0, n_b, chunk_size):
        end = min(start + chunk_size, n_b)
        chunk_sims = C @ B[start:end].T
        if issparse(chunk_sims):
            chunk_sims = chunk_sims.toarray()
        k_chunk = min(eff_m, end - start)
        top_chunks.append(np.partition(chunk_sims, -k_chunk, axis=1)[:, -k_chunk:])

    merged = np.hstack(top_chunks)
    final_top = np.partition(merged, -eff_m, axis=1)[:, -eff_m:]
    return 1.0 - np.median(final_top, axis=1)


def _tokenize_ngrams(text):
    words = [w for w in _TOKEN_RE.findall(str(text or "").lower()) if w not in _CZECH_STOPS]
    tokens = list(words)
    for i in range(len(words) - 1):
        tokens.append(f"{words[i]} {words[i + 1]}")
    return tokens


def count_corpus_tokens(texts):
    counts = Counter()
    for text in texts:
        counts.update(_tokenize_ngrams(text))
    return counts


def _select_non_overlapping_terms(scored_terms, max_label=3, max_terms=8):
    chosen_label = []
    chosen_words = set()
    all_top = []
    for term, _score in scored_terms:
        if len(all_top) < max_terms:
            all_top.append(term)
        if len(chosen_label) < max_label:
            term_words = set(term.split())
            if not (term_words & chosen_words):
                chosen_label.append(term)
                chosen_words.update(term_words)
        if len(all_top) >= max_terms and len(chosen_label) >= max_label:
            break
    label_str = " / ".join(chosen_label) if chosen_label else "General"
    return label_str, ", ".join(all_top)


def label_cluster_contrastive(cluster_texts, baseline_counts, n_baseline_tokens):
    cluster_counts = count_corpus_tokens(cluster_texts)
    if not cluster_counts:
        return "Unlabeled", ""

    n_k = sum(cluster_counts.values())
    if not baseline_counts or n_baseline_tokens <= 0:
        ranked = cluster_counts.most_common(25)
        return _select_non_overlapping_terms(ranked)

    alpha_0 = max(1.0, float(n_baseline_tokens))

    z_scores = []
    for term, y_k in cluster_counts.items():
        y_b = baseline_counts.get(term, 0)
        a_w = max(1.0, float(y_b))
        num_k = y_k + a_w
        den_k = max(1e-9, (n_k + alpha_0) - num_k)
        num_b = y_b + a_w
        den_b = max(1e-9, (n_baseline_tokens + alpha_0) - num_b)
        delta = math.log(num_k / den_k) - math.log(num_b / den_b)
        var = (1.0 / num_k) + (1.0 / num_b)
        z = delta / math.sqrt(var)
        z_scores.append((term, z))

    z_scores.sort(key=lambda x: x[1], reverse=True)
    return _select_non_overlapping_terms(z_scores[:30])


def label_cluster_ctfidf(cluster_texts, b_df_counts, n_b_docs, min_term_df=2):
    cv = CountVectorizer(
        ngram_range=(1, 2),
        token_pattern=r"(?u)\b[^\W\d_]{2,}\b",
        stop_words=list(_CZECH_STOPS),
    )
    try:
        mat = cv.fit_transform(cluster_texts)
    except ValueError:
        return "Unlabeled", ""

    tf = np.asarray(mat.sum(axis=0)).ravel().astype(float)
    df_c = np.asarray((mat > 0).sum(axis=0)).ravel().astype(float)
    n_c = max(1, len(cluster_texts))
    min_df_req = min(max(1, int(min_term_df)), n_c)
    inv_vocab = {idx: term for term, idx in cv.vocabulary_.items()}

    scored = []
    for idx, freq in enumerate(tf):
        if df_c[idx] < min_df_req:
            continue
        term = inv_vocab[idx]
        in_cluster_ratio = df_c[idx] / n_c
        if n_b_docs > 0 and b_df_counts is not None:
            df_b = b_df_counts.get(term, 0)
            idf = math.log((n_b_docs + 1.0) / (df_b + 1.0)) + 1.0
        else:
            idf = 1.0
        score = freq * in_cluster_ratio * idf
        scored.append((term, score))

    if not scored:
        for idx, freq in enumerate(tf):
            scored.append((inv_vocab[idx], float(freq)))

    scored.sort(key=lambda x: x[1], reverse=True)
    return _select_non_overlapping_terms(scored[:30])


def _compute_awareness_timeline(
    member_indices,
    soft_sims,
    target_dates,
    target_sources,
    half_life_days=3.0,
    partial_thresh=0.18,
    tau_active=1.5,
    tau_dead=0.35,
    extra_items=None,
):
    extra_days = [d for d, _, _ in (extra_items or []) if d is not None]
    valid_days = sorted({d for d in target_dates if d is not None} | set(extra_days))
    if not valid_days:
        return [], "ongoing", 0.0, 0.0, 0.0, 0

    lam = math.log(2.0) / max(0.5, float(half_life_days))
    member_set = set(member_indices)
    day_articles = {d: [] for d in valid_days}
    partial_total = 0

    for idx, day in enumerate(target_dates):
        if day is None:
            continue
        src = target_sources[idx] if idx < len(target_sources) else ""
        if idx in member_set:
            day_articles[day].append((src, 1.0, True))
        elif soft_sims is not None and float(soft_sims[idx]) >= partial_thresh:
            day_articles[day].append((src, float(soft_sims[idx]), False))
            partial_total += 1

    for b_day, b_src, b_sim in (extra_items or []):
        if b_day is not None and b_day in day_articles:
            day_articles[b_day].append((b_src, float(b_sim), True))

    awareness = 0.0
    peak = 0.0
    prev_state = None
    prev_a = 0.0
    vel = 0.0
    timeline = []

    for step_idx, day in enumerate(valid_days):
        if step_idx > 0:
            delta_days = (day - valid_days[step_idx - 1]).days
            awareness *= math.exp(-lam * delta_days)

        items = day_articles[day]
        src_counts = Counter(src for src, _, _ in items if src)
        main_cnt = 0
        partial_cnt = 0
        for src, w_m, is_main in items:
            w_src = 1.0 / math.sqrt(max(1, src_counts.get(src, 1)))
            awareness += w_m * w_src
            if is_main:
                main_cnt += 1
            else:
                partial_cnt += 1

        if awareness > peak:
            peak = awareness
        vel = awareness - prev_a

        if awareness < tau_dead:
            st = "passed"
        elif prev_state in ("passed", "decaying") and vel > 0.8:
            st = "resurfacing"
        elif awareness >= tau_active and awareness >= 0.5 * peak:
            st = "ongoing"
        elif awareness < 0.5 * peak and vel <= 0:
            st = "decaying"
        else:
            st = "ongoing"

        timeline.append((str(day), round(awareness, 3), main_cnt, partial_cnt, len(src_counts), st))
        prev_a = awareness
        prev_state = st

    return timeline, timeline[-1][5], awareness, peak, vel, partial_total


_CZ_SUFFIXES = (
    "ovými", "ových", "ového", "ovému", "ovou", "ový", "ová", "ové",
    "ými", "ých", "ého", "ému", "ami", "ách", "ům", "em", "ou",
    "ích", "ím", "ně", "ní", "á", "é", "í", "ý", "ů",
    "a", "e", "i", "o", "u", "y", "ě",
)


def _czech_light_stem(word):
    w = word.lower().strip()
    if len(w) <= 4:
        return w
    for suf in _CZ_SUFFIXES:
        if w.endswith(suf) and len(w) - len(suf) >= 4:
            return w[: -len(suf)]
    return w


def _build_confidence_baseline_matches(
    surviving,
    T,
    B,
    vectorizer,
    C=None,
    min_cos_sim=0.30,
    target_titles=None,
    baseline_titles=None,
    min_conf=0.35,
    max_matches_per_theme=30,
    progress_cb=None,
    prog_start=52,
    prog_end=82,
):
    if vectorizer is None or B is None or B.shape[0] == 0:
        return {}, {}
    vocab = vectorizer.vocabulary_
    inv_vocab = {idx: term for term, idx in vocab.items()}
    n_text_vocab = len(vocab)
    n_b = B.shape[0]

    stem_to_cols = defaultdict(list)
    col_to_stem = {}
    for col_idx, term in inv_vocab.items():
        if " " in term or len(term) < 3 or term in _CZECH_STOPS:
            continue
        st = _czech_light_stem(term)
        if len(st) >= 4:
            stem_to_cols[st].append(col_idx)
            col_to_stem[col_idx] = st

    b_csc = B.tocsc()
    t_text = T[:, :n_text_vocab].tocsr()
    stem_b_cache = {}
    default_idf = math.log(n_b + 1.0) + 1.0

    def _get_stem_b_rows(st):
        if st not in stem_b_cache:
            rows = set()
            for c_i in stem_to_cols.get(st, ()):
                rows.update(int(x) for x in b_csc[:, c_i].indices)
            stem_b_cache[st] = rows
        return stem_b_cache[st]

    base_title_stems = None
    if baseline_titles:
        base_title_stems = [
            {_czech_light_stem(m.group(0)) for m in _TOKEN_RE.finditer(t or "") if m.group(0).lower() not in _CZECH_STOPS}
            for t in baseline_titles
        ]

    sim_matrix = (C @ B.T).toarray() if C is not None else None
    rules_by_orig = {}
    matches_by_orig = {}
    n_surv = max(1, len(surviving))
    last_pct = prog_start

    for idx_orig, (_, member_indices, _) in enumerate(surviving):
        if progress_cb is not None:
            cur_pct = prog_start + int(((idx_orig + 1) / n_surv) * (prog_end - prog_start))
            if cur_pct > last_pct:
                last_pct = cur_pct
                progress_cb(cur_pct)
        n_m = len(member_indices)
        min_cons = max(2, math.ceil(0.5 * n_m))

        t_title_stems = Counter()
        if target_titles:
            for m_i in member_indices:
                t_str = target_titles[m_i] if m_i < len(target_titles) else ""
                for tok in _TOKEN_RE.findall(t_str or ""):
                    if tok.lower() not in _CZECH_STOPS:
                        t_title_stems[_czech_light_stem(tok)] += 1

        stem_member_hits = defaultdict(set)
        t_sub = t_text[member_indices].tocoo()
        for r_pos, col_idx in zip(t_sub.row, t_sub.col):
            st = col_to_stem.get(int(col_idx))
            if st is not None:
                stem_member_hits[st].add(int(r_pos))

        candidates = []
        for st, hit_members in stem_member_hits.items():
            cnt = len(hit_members)
            if cnt < min_cons:
                continue
            b_rows = _get_stem_b_rows(st)
            idf_v = math.log((n_b + 1.0) / (len(b_rows) + 1.0)) + 1.0 if b_rows else default_idf
            cons_ratio = cnt / n_m
            in_title = 1.35 if t_title_stems.get(st, 0) >= 1 else 1.0
            candidates.append((cons_ratio * idf_v * in_title, st, idf_v))

        if not candidates and stem_member_hits:
            for st, hit_members in stem_member_hits.items():
                b_rows = _get_stem_b_rows(st)
                idf_v = math.log((n_b + 1.0) / (len(b_rows) + 1.0)) + 1.0 if b_rows else default_idf
                cons_ratio = len(hit_members) / n_m
                in_title = 1.35 if t_title_stems.get(st, 0) >= 1 else 1.0
                candidates.append((cons_ratio * idf_v * in_title, st, idf_v))

        candidates.sort(key=lambda x: -x[0])
        profile = candidates[:10]
        if not profile:
            continue

        anchors = {item[1] for item in profile[:3]}
        rules_by_orig[idx_orig] = {
            "anchors": [item[1] for item in profile[:5]],
            "broad": [item[1] for item in profile[5:]],
        }

        top_weight_sum = sum(item[0] for item in profile[:6])
        if top_weight_sum <= 0:
            continue

        cand_hits = defaultdict(list)
        for w, st, idf_v in profile:
            for b_i in _get_stem_b_rows(st):
                cand_hits[b_i].append((w, st, idf_v))

        cos_row = sim_matrix[idx_orig] if sim_matrix is not None else None
        scored_base = []
        for b_i, hits in cand_hits.items():
            cos_sim = float(cos_row[b_i]) if cos_row is not None else 1.0
            if cos_row is not None and cos_sim < min_cos_sim:
                continue
            if len(hits) < 2:
                continue
            if not any(h[1] in anchors for h in hits):
                continue
            matched_w = sum(h[0] for h in hits)
            recall = min(1.0, matched_w / top_weight_sum)
            mean_idf = sum(h[2] for h in hits) / len(hits)
            specificity = max(0.0, min(1.0, (mean_idf - 3.0) / 4.0))
            if base_title_stems is not None and b_i < len(base_title_stems):
                b_t_st = base_title_stems[b_i]
                title_hits = sum(1 for _, st, _ in hits if st in b_t_st)
                title_ratio = min(1.0, title_hits / 2.0)
                lex_conf = specificity * (0.75 * recall + 0.25 * title_ratio)
            else:
                lex_conf = specificity * recall
            conf = (0.5 * lex_conf + 0.5 * cos_sim) if cos_row is not None else lex_conf
            if conf >= min_conf:
                scored_base.append((b_i, cos_sim if cos_row is not None else conf))

        scored_base.sort(key=lambda x: -x[1])
        if scored_base:
            matches_by_orig[idx_orig] = scored_base[:max_matches_per_theme]

    return matches_by_orig, rules_by_orig


def run_dynamic_themes(
    target_texts,
    target_sources,
    baseline_texts,
    method="tfcluster",
    cluster_threshold=0.22,
    novelty_threshold=0.80,
    min_articles=2,
    min_sources=2,
    min_term_df=2,
    top_m=5,
    baseline_counts_cache=None,
    target_titles=None,
    target_timestamps=None,
    target_dates=None,
    target_ners=None,
    baseline_ners=None,
    ner_weight=0.35,
    half_life_days=3.0,
    partial_thresh=0.18,
    detect_passed=True,
    fade_days=5,
    baseline_dates=None,
    baseline_sources=None,
    baseline_indices=None,
    append_baseline_related=False,
    append_baseline_statuses=None,
    baseline_titles=None,
    baseline_top_anchors=5,
    baseline_top_broad=7,
    baseline_min_anchors=1,
    baseline_min_total=3,
    baseline_match_similarity=0.30,
    nmf_topics=25,
    nmf_min_weight=0.22,
    hdbscan_min_cluster=5,
    umap_neighbors=15,
    cache_embeddings=True,
    detect_bursts=True,
    burst_s=2.0,
    burst_gamma=1.0,
    progress_cb=None,
):
    def _emit_prog(val):
        if progress_cb is not None:
            progress_cb(int(val))

    n_t = len(target_texts)
    if n_t == 0:
        return [], {}, None, [], {}

    _emit_prog(27)
    B, T, vectorizer = vectorize_tfidf(
        baseline_texts,
        target_texts,
        baseline_ners=baseline_ners,
        target_ners=target_ners,
        ner_weight=ner_weight,
    )
    _emit_prog(44)
    if issparse(T):
        t_norms = np.asarray(T.multiply(T).sum(axis=1)).ravel()
    else:
        t_norms = np.sum(np.asarray(T) ** 2, axis=1)
    nz_target_idx = [i for i in range(n_t) if t_norms[i] > 1e-12]
    zero_target_idx = [i for i in range(n_t) if t_norms[i] <= 1e-12]
    clusters_by_raw = {}
    if nz_target_idx:
        if method == "nmf":
            raw_labels = cluster_target_nmf(
                T[nz_target_idx],
                n_topics=nmf_topics,
                min_weight=nmf_min_weight,
            )
        elif method == "bertopic":
            nz_texts = [target_texts[i] for i in nz_target_idx]
            raw_labels = cluster_target_bertopic(
                nz_texts,
                min_cluster_size=hdbscan_min_cluster,
                umap_neighbors=umap_neighbors,
                use_cache=cache_embeddings,
            )
        else:
            raw_labels = cluster_target_vectors(T[nz_target_idx], cluster_threshold=cluster_threshold)
        for pos, raw_id in enumerate(raw_labels):
            if int(raw_id) >= 0:
                clusters_by_raw.setdefault(int(raw_id), []).append(nz_target_idx[pos])
            else:
                zero_target_idx.append(nz_target_idx[pos])
    _emit_prog(48)

    has_baseline = B is not None and B.shape[0] > 0
    if has_baseline:
        vocab_hash = hashlib.md5(
            json.dumps(sorted(vectorizer.vocabulary_.keys()), ensure_ascii=False).encode("utf-8")
        ).hexdigest()
        n_baseline = len(baseline_texts)
        if (
            baseline_counts_cache is not None
            and len(baseline_counts_cache) == 5
            and baseline_counts_cache[0] == method
            and baseline_counts_cache[1] == vocab_hash
            and baseline_counts_cache[2] == n_baseline
        ):
            _, _, _, b_counts, n_b_tokens = baseline_counts_cache
        else:
            cv = CountVectorizer(
                vocabulary=vectorizer.vocabulary_,
                ngram_range=vectorizer.ngram_range,
                token_pattern=vectorizer.token_pattern,
                stop_words=vectorizer.stop_words,
            )
            b_mat = cv.transform(baseline_texts)
            if method in ("tfcluster", "nmf", "bertopic"):
                b_sums = np.asarray((b_mat > 0).sum(axis=0)).ravel()
                n_b_tokens = len(baseline_texts)
            else:
                b_sums = np.asarray(b_mat.sum(axis=0)).ravel()
                n_b_tokens = int(b_sums.sum())
            inv_vocab = {idx: term for term, idx in vectorizer.vocabulary_.items()}
            b_counts = {
                inv_vocab[idx]: int(val)
                for idx, val in enumerate(b_sums)
                if val > 0 and idx in inv_vocab
            }
            baseline_counts_cache = (method, vocab_hash, n_baseline, b_counts, n_b_tokens)
    else:
        b_counts = None
        n_b_tokens = 0
    _emit_prog(50)

    surviving = []
    outlier_members = list(zero_target_idx)
    for raw_id, member_indices in clusters_by_raw.items():
        sources = {
            str(target_sources[i]).strip()
            for i in member_indices
            if target_sources[i] and str(target_sources[i]).strip()
        }
        has_enough_articles = len(member_indices) >= min_articles
        has_enough_sources = (len(sources) >= min_sources) if min_sources > 1 and any(target_sources) else True
        if has_enough_articles and has_enough_sources:
            surviving.append((raw_id, member_indices, sources))
        else:
            outlier_members.extend(member_indices)

    centroid_rows = []
    centroid_sims = {}
    for _, member_indices, _ in surviving:
        sub = T[member_indices]
        mean_vec = sub.mean(axis=0)
        centroid = normalize(csr_matrix(mean_vec), norm="l2")
        centroid_rows.append(centroid)
        sims = (sub @ centroid.T).toarray().ravel() if issparse(sub) else (sub @ centroid.toarray().ravel())
        for pos, row_idx in enumerate(member_indices):
            centroid_sims[row_idx] = float(sims[pos])

    if centroid_rows:
        C = vstack(centroid_rows)
        novelties = score_novelty(C, B, top_m=top_m)
        soft_mat = (T @ C.T).toarray() if issparse(T) else (T @ C.T)
    else:
        novelties = np.array([], dtype=float)
        soft_mat = None
    _emit_prog(52)

    allowed_statuses = {
        s.lower() for s in (append_baseline_statuses or ("ongoing", "resurfacing", "decaying"))
    }
    matched_base_by_orig = {}
    rules_by_orig = {}
    if append_baseline_related and has_baseline and centroid_rows and B is not None:
        matched_base_by_orig, rules_by_orig = _build_confidence_baseline_matches(
            surviving=surviving,
            T=T,
            B=B,
            vectorizer=vectorizer,
            C=C,
            min_cos_sim=baseline_match_similarity,
            target_titles=target_titles,
            baseline_titles=baseline_titles,
            progress_cb=progress_cb,
            prog_start=52,
            prog_end=82,
        )
    _emit_prog(82)

    order_map = []
    for idx_orig, (raw_id, member_indices, sources) in enumerate(surviving):
        nov = float(novelties[idx_orig]) if len(novelties) > idx_orig else float("nan")
        order_map.append((idx_orig, member_indices, sources, nov))
    order_map.sort(key=lambda item: (-len(item[1]), -(item[3] if not math.isnan(item[3]) else -1.0)))

    themes = []
    assignments = {}
    baseline_assignments = {}
    timeline_rows = []
    used_labels = set()

    total_themes = max(1, len(order_map))
    last_theme_pct = 82
    for theme_num, (idx_orig, member_indices, sources, nov) in enumerate(order_map, start=1):
        cur_pct = 82 + int((theme_num / total_themes) * 17)
        if cur_pct > last_theme_pct:
            last_theme_pct = cur_pct
            _emit_prog(cur_pct)
        theme_id = f"T{theme_num:03d}"
        soft_col = soft_mat[:, idx_orig] if soft_mat is not None else None
        base_matches = matched_base_by_orig.get(idx_orig, [])
        is_emerging_nov = has_baseline and not math.isnan(nov) and nov >= novelty_threshold
        use_base_for_status = bool(
            append_baseline_related
            and base_matches
            and (not is_emerging_nov or "emerging" in allowed_statuses)
        )
        extra_tl_items = []
        if use_base_for_status and baseline_dates and baseline_sources:
            for b_pos, b_sim in base_matches:
                b_d = baseline_dates[b_pos] if b_pos < len(baseline_dates) else None
                b_s = baseline_sources[b_pos] if b_pos < len(baseline_sources) else ""
                extra_tl_items.append((b_d, b_s, b_sim))

        tl, decay_state, cur_a, pk_a, vel, partial_cnt = _compute_awareness_timeline(
            member_indices,
            soft_col,
            target_dates or [],
            target_sources,
            half_life_days=half_life_days,
            partial_thresh=partial_thresh,
            extra_items=extra_tl_items,
        )

        if not has_baseline or math.isnan(nov):
            status = "unverified"
        elif nov >= novelty_threshold:
            status = "emerging"
        elif detect_passed:
            status = decay_state
        else:
            status = "ongoing"

        append_this_theme = bool(append_baseline_related and base_matches and status in allowed_statuses)
        if use_base_for_status and not append_this_theme:
            tl, _, cur_a, pk_a, vel, partial_cnt = _compute_awareness_timeline(
                member_indices,
                soft_col,
                target_dates or [],
                target_sources,
                half_life_days=half_life_days,
                partial_thresh=partial_thresh,
                extra_items=None,
            )

        c_texts = [target_texts[i] for i in member_indices]
        if method in ("tfcluster", "nmf", "bertopic"):
            fallback_label, top_terms = label_cluster_ctfidf(
                c_texts, b_counts, n_b_tokens, min_term_df=min_term_df
            )
        else:
            fallback_label, top_terms = label_cluster_contrastive(c_texts, b_counts, n_b_tokens)

        theme_label = fallback_label
        if target_titles:
            latest_idx = max(
                member_indices,
                key=lambda i: (
                    target_timestamps[i] if target_timestamps and target_timestamps[i] is not None else -1.0,
                    centroid_sims.get(i, 0.0),
                ),
            )
            raw_title = str(target_titles[latest_idx] or "").strip()
            if raw_title:
                if len(raw_title) > 95:
                    theme_label = raw_title[:92].rstrip() + "..."
                else:
                    theme_label = raw_title
        if theme_label in used_labels:
            theme_label = f"{theme_label} ({theme_id})"
        used_labels.add(theme_label)

        ner_counter = Counter()
        if target_ners:
            for i in member_indices:
                for tok in target_ners[i].split():
                    ner_counter[tok] += 1
        top_ners = ", ".join(ent.replace("_", " ") for ent, _ in ner_counter.most_common())

        theme_baseline_members = []
        if append_this_theme and baseline_indices:
            for b_pos, b_sim in base_matches:
                if b_pos < len(baseline_indices):
                    orig_b_idx = baseline_indices[b_pos]
                    theme_baseline_members.append((orig_b_idx, float(b_sim)))
                    baseline_assignments[orig_b_idx] = {
                        "theme_id": theme_id,
                        "theme_label": theme_label,
                        "theme_status": status,
                        "centroid_similarity": b_sim,
                        "novelty_score": nov,
                        "mention_type": "baseline",
                        "mention_weight": b_sim,
                    }

        themes.append({
            "theme_id": theme_id,
            "theme_label": theme_label,
            "theme_status": status,
            "article_count": len(member_indices),
            "partial_count": partial_cnt,
            "unique_sources": len(sources),
            "novelty_score": nov,
            "current_awareness": cur_a,
            "peak_awareness": pk_a,
            "velocity": vel,
            "top_ners": top_ners,
            "top_terms": top_terms,
            "member_indices": sorted(member_indices),
            "baseline_members": theme_baseline_members,
            "baseline_rule": rules_by_orig.get(idx_orig),
            "burst_intervals": "",
            "changepoint_dates": "",
            "top_word_shift": "",
        })

        for d_str, a_val, m_cnt, p_cnt, src_cnt, st_t in tl:
            ratio = round(a_val / pk_a, 4) if pk_a > 0 else 0.0
            timeline_rows.append({
                "date": d_str,
                "theme_id": theme_id,
                "theme_label": theme_label,
                "awareness_score": a_val,
                "max_awareness": round(pk_a, 3),
                "strength_ratio": ratio,
                "main_mentions": m_cnt,
                "partial_mentions": p_cnt,
                "unique_sources": src_cnt,
                "state_at_t": st_t,
            })

        for row_idx in member_indices:
            assignments[row_idx] = {
                "theme_id": theme_id,
                "theme_label": theme_label,
                "theme_status": status,
                "centroid_similarity": centroid_sims.get(row_idx, 1.0),
                "novelty_score": nov,
                "mention_type": "main",
                "mention_weight": 1.0,
            }



    for row_idx in outlier_members:
        best_weight = 0.0
        best_theme = None
        if soft_mat is not None and len(themes) > 0:
            row_sims = soft_mat[row_idx]
            best_pos = int(np.argmax(row_sims))
            if float(row_sims[best_pos]) >= partial_thresh:
                best_weight = float(row_sims[best_pos])
                for th in themes:
                    if row_idx not in th["member_indices"]:
                        best_theme = th
                        break
        assignments[row_idx] = {
            "theme_id": "OUTLIER",
            "theme_label": "Outlier",
            "theme_status": "outlier",
            "centroid_similarity": best_weight,
            "novelty_score": float("nan"),
            "mention_type": "partial" if best_weight >= partial_thresh and best_theme is not None else "none",
            "mention_weight": best_weight if best_weight >= partial_thresh else 0.0,
        }

    if detect_bursts and themes and target_dates:
        _attach_burst_and_drift_overlays(
            themes,
            target_dates,
            target_texts,
            burst_s=burst_s,
            burst_gamma=burst_gamma,
        )

    return themes, assignments, baseline_counts_cache, timeline_rows, baseline_assignments
