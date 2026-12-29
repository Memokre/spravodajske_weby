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


_TRACKING_PARAM_PREFIXES = ("utm_", "fbclid", "gclid", "yclid", "mc_cid", "mc_eid", "ref")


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


from .clustering import (
    _CZECH_STOPS,
    _TOKEN_RE,
    BERTOPIC_MODEL_NAME,
    vectorize_tfidf,
    _online_centroid_clustering,
    cluster_target_vectors,
    cluster_target_nmf,
    is_bertopic_model_available,
    _resolve_embedding_cache_dir,
    _compute_sentence_embeddings,
    cluster_target_bertopic,
)
from .bursts import (
    _kleinberg_bursts,
    _detect_changepoints_l2,
    _compute_bin_term_shifts,
    _attach_burst_and_drift_overlays,
    _compute_awareness_timeline,
)
from .novelty import (
    score_novelty,
    _tokenize_ngrams,
    count_corpus_tokens,
    _select_non_overlapping_terms,
    label_cluster_contrastive,
    label_cluster_ctfidf,
    _czech_light_stem,
    _build_confidence_baseline_matches,
)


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
