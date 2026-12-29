import math
import re
from collections import Counter, defaultdict
import numpy as np
from scipy.sparse import issparse
from scipy.spatial.distance import jensenshannon
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.preprocessing import normalize

from .clustering import _CZECH_STOPS, _TOKEN_RE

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
