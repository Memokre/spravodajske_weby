import hashlib
import re
from collections import Counter, defaultdict

import numpy as np


_WORD_RE = re.compile(r"\w{3,}", re.UNICODE)
_SHINGLE_WORD_RE = re.compile(r"\w+", re.UNICODE)


def combine_text_fields(parts, max_words=180):
    cleaned = [str(p).strip() for p in parts if p is not None and str(p).strip()]
    if not cleaned:
        return ""
    combined = " ".join(cleaned)
    if max_words > 0:
        words = combined.split()
        if len(words) > max_words:
            combined = " ".join(words[:max_words])
    return combined


_BIT_WEIGHTS = 1 << np.arange(128, dtype=object)


def compute_simhash_128(text):
    if not text:
        return 0
    tokens = _WORD_RE.findall(text.lower())
    if not tokens:
        return 0

    counts = Counter(tokens)
    votes = np.zeros(128, dtype=np.int64)
    for token, cnt in counts.items():
        digest = hashlib.blake2b(token.encode("utf-8"), digest_size=16).digest()
        bits = np.unpackbits(np.frombuffer(digest[::-1], dtype=np.uint8), bitorder="little")
        votes += np.where(bits, cnt, -cnt)

    pos_bits = np.flatnonzero(votes > 0)
    fingerprint = 0
    for bit_idx in pos_bits:
        fingerprint |= 1 << int(bit_idx)
    return fingerprint


def split_bands_128_13(h):
    bands = []
    for i in range(12):
        bands.append((h >> (i * 10)) & 0x3FF)
    bands.append((h >> 120) & 0xFF)
    return bands


def hamming_distance_128(h1, h2):
    return (h1 ^ h2).bit_count()


class _DisjointSet:
    def __init__(self, n):
        self.parent = list(range(n))
        self.rank = [0] * n

    def find(self, x):
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a, b):
        ra = self.find(a)
        rb = self.find(b)
        if ra == rb:
            return
        if self.rank[ra] < self.rank[rb]:
            self.parent[ra] = rb
        elif self.rank[ra] > self.rank[rb]:
            self.parent[rb] = ra
        else:
            self.parent[rb] = ra
            self.rank[ra] += 1


def _oldest_sort_key(rec):
    ts = rec.get("timestamp")
    if ts is not None:
        return (0, ts, rec["row_idx"])
    return (1, 0.0, rec["row_idx"])


def _canonical_sort_key(rec, mode="oldest"):
    ts = rec.get("timestamp")
    has_ts = 0 if ts is not None else 1
    ts_val = ts if ts is not None else 0.0
    row_idx = rec["row_idx"]
    if mode == "newest":
        return (has_ts, -ts_val if has_ts == 0 else 0.0, row_idx)
    if mode == "longest":
        text_len = len(rec.get("full_text") or rec.get("title") or "")
        return (-text_len, has_ts, ts_val, row_idx)
    if mode == "shortest":
        text_len = len(rec.get("full_text") or rec.get("title") or "")
        return (text_len, has_ts, ts_val, row_idx)
    return (has_ts, ts_val, row_idx)


_COAUTHOR_SPLIT_RE = re.compile(r"[,;/&+]+|\s+\ba\b\s+", re.UNICODE)


def _extract_author_tokens(raw_author, split_coauthors=False):
    auth = str(raw_author or "").strip().lower()
    if not auth or auth in ("?", "nan", "none", "-"):
        return []
    if not split_coauthors:
        return [auth]
    parts = [p.strip() for p in _COAUTHOR_SPLIT_RE.split(auth) if p.strip()]
    tokens = []
    for p in parts:
        if p not in ("?", "nan", "none", "-"):
            tokens.append(p)
    return tokens or [auth]


def _dedupe_cluster_members(
    ordered,
    records,
    cross_source_only=False,
    omit_same_authors=False,
    unique_co_authors=False,
):
    if not cross_source_only and not omit_same_authors and not unique_co_authors:
        return ordered
    seen_sources = set()
    seen_authors = set()
    filtered = []
    for m in ordered:
        rec = records[m]
        if cross_source_only:
            src = str(rec.get("source", "") or "").strip().lower()
            if src:
                if src in seen_sources:
                    continue
                seen_sources.add(src)
        if omit_same_authors or unique_co_authors:
            raw_auth = str(rec.get("author", "") or "").strip().lower()
            tokens = _extract_author_tokens(raw_auth, split_coauthors=unique_co_authors)
            if tokens:
                is_dup = any(t in seen_authors for t in tokens)
                if not is_dup and unique_co_authors:
                    words = set(re.findall(r"\w+", raw_auth))
                    is_dup = any((" " not in sa and sa in words) for sa in seen_authors)
                if is_dup:
                    continue
                seen_authors.update(tokens)
        filtered.append(m)
    return filtered


def cluster_articles(
    records,
    max_dist=6,
    min_cluster_size=2,
    cross_source_only=False,
    omit_same_authors=False,
    unique_co_authors=False,
    canonical_mode="oldest",
    use_simhash_prefilter=False,
    progress_cb=None,
):
    n = len(records)
    if n == 0:
        return [], [], [], {}

    dsu = _DisjointSet(n)

    if max_dist <= 12:
        buckets = [defaultdict(list) for _ in range(13)]
        for idx, rec in enumerate(records):
            h = rec["simhash"]
            if h == 0:
                continue
            bands = split_bands_128_13(h)
            seen_candidates = set()
            for b_idx, b_val in enumerate(bands):
                for cand in buckets[b_idx].get(b_val, ()):
                    if cand in seen_candidates:
                        continue
                    seen_candidates.add(cand)
                    if cross_source_only:
                        src_a = rec.get("source", "")
                        src_b = records[cand].get("source", "")
                        if src_a and src_b and src_a == src_b:
                            continue
                    if hamming_distance_128(h, records[cand]["simhash"]) <= max_dist:
                        dsu.union(idx, cand)
            for b_idx, b_val in enumerate(bands):
                buckets[b_idx][b_val].append(idx)
    else:
        for idx in range(n):
            h = records[idx]["simhash"]
            if h == 0:
                continue
            src_a = records[idx].get("source", "") if cross_source_only else ""
            for cand in range(idx + 1, n):
                if dsu.find(idx) == dsu.find(cand):
                    continue
                h_cand = records[cand]["simhash"]
                if h_cand == 0:
                    continue
                if cross_source_only:
                    src_b = records[cand].get("source", "")
                    if src_a and src_b and src_a == src_b:
                        continue
                if (h ^ h_cand).bit_count() <= max_dist:
                    dsu.union(idx, cand)

    groups = defaultdict(list)
    for idx in range(n):
        groups[dsu.find(idx)].append(idx)

    all_clusters = []
    canonical_indices = []
    cluster_meta_by_row = {}

    sorted_groups = sorted(
        groups.values(),
        key=lambda members: (
            -len(members),
            _oldest_sort_key(records[min(members, key=lambda m: _oldest_sort_key(records[m]))]),
        ),
    )

    cluster_num = 1
    for members in sorted_groups:
        ordered = sorted(members, key=lambda m: _canonical_sort_key(records[m], canonical_mode))
        ordered = _dedupe_cluster_members(
            ordered,
            records,
            cross_source_only=cross_source_only,
            omit_same_authors=omit_same_authors,
            unique_co_authors=unique_co_authors,
        )
        if not ordered:
            continue
        canonical_pos = ordered[0]
        canonical_rec = records[canonical_pos]
        canonical_hash = canonical_rec["simhash"]
        canonical_indices.append(canonical_rec["row_idx"])

        cluster_id = f"C{cluster_num:04d}" if len(ordered) >= 2 else "UNIQUE"
        dup_count = len(ordered)
        for m in ordered:
            cluster_meta_by_row[records[m]["row_idx"]] = (cluster_id, dup_count)

        if len(ordered) >= min_cluster_size:
            member_items = []
            max_pair_dist = 0
            for idx_a, m_a in enumerate(ordered):
                h_a = records[m_a]["simhash"]
                for m_b in ordered[idx_a + 1:]:
                    d_ab = hamming_distance_128(h_a, records[m_b]["simhash"])
                    if d_ab > max_pair_dist:
                        max_pair_dist = d_ab
            for m in ordered:
                dist = hamming_distance_128(canonical_hash, records[m]["simhash"])
                member_items.append({
                    "row_idx": records[m]["row_idx"],
                    "title": records[m]["title"],
                    "source": records[m]["source"],
                    "author": records[m].get("author", ""),
                    "date_str": records[m]["date_str"],
                    "timestamp": records[m]["timestamp"],
                    "dist": dist,
                })
            all_clusters.append({
                "cluster_id": cluster_id,
                "canonical": member_items[0],
                "members": member_items,
                "count": len(member_items),
                "max_dist": max_pair_dist,
            })

        if len(ordered) >= 2:
            cluster_num += 1

    canonical_indices.sort()
    return all_clusters, sorted_groups, canonical_indices, cluster_meta_by_row


def _format_lag(ts_canon, ts_member):
    if ts_canon is None or ts_member is None:
        return ""
    mins = int(round((ts_member - ts_canon) / 60.0))
    if mins <= 0:
        return ""
    if mins < 60:
        return f"+{mins}m"
    hrs, rem = divmod(mins, 60)
    if hrs < 24:
        return f"+{hrs}h {rem}m" if rem else f"+{hrs}h"
    days, rem_h = divmod(hrs, 24)
    return f"+{days}d {rem_h}h" if rem_h else f"+{days}d"


def _word_shingles(text, k=5):
    tokens = _SHINGLE_WORD_RE.findall((text or "").lower())
    if len(tokens) < k:
        return {" ".join(tokens)} if tokens else set()
    return {" ".join(tokens[i:i + k]) for i in range(len(tokens) - k + 1)}


def _build_clusters_from_adj(
    records,
    adj,
    min_cluster_size=2,
    cross_source_only=False,
    omit_same_authors=False,
    unique_co_authors=False,
    canonical_mode="oldest",
    score_formatter=None,
):
    n = len(records)
    ordered_nodes = sorted(range(n), key=lambda idx: _canonical_sort_key(records[idx], canonical_mode))
    assigned = set()
    all_clusters = []
    canonical_indices = []
    cluster_meta_by_row = {}

    for anchor in ordered_nodes:
        if anchor in assigned:
            continue
        nbrs = [(nbr, info) for nbr, info in adj.get(anchor, {}).items() if nbr not in assigned]
        grp = [anchor] + [nbr for nbr, _ in sorted(nbrs, key=lambda x: -x[1]["score"])]
        if len(grp) == 1:
            canonical_indices.append(anchor)
            cluster_meta_by_row[anchor] = ("UNIQUE", 1)
            assigned.add(anchor)
            continue

        filtered = _dedupe_cluster_members(
            grp,
            records,
            cross_source_only=cross_source_only,
            omit_same_authors=omit_same_authors,
            unique_co_authors=unique_co_authors,
        )
        filtered = sorted(filtered, key=lambda idx: _canonical_sort_key(records[idx], canonical_mode))
        canonical_idx = filtered[0]
        for idx in grp:
            assigned.add(idx)

        if len(filtered) < min_cluster_size:
            canonical_indices.append(canonical_idx)
            cluster_meta_by_row[canonical_idx] = ("UNIQUE", 1)
            continue

        canonical_indices.append(canonical_idx)
        canon_rec = records[canonical_idx]
        ts_c = canon_rec.get("timestamp")
        members = []
        max_cluster_dist = 0
        for m in filtered:
            rec_m = records[m]
            d = 0 if (m == canonical_idx or not canon_rec.get("simhash") or not rec_m.get("simhash")) else hamming_distance_128(canon_rec["simhash"], rec_m["simhash"])
            if d > max_cluster_dist:
                max_cluster_dist = d
            info = adj.get(anchor, {}).get(m, {})
            lag_str = "" if m == canonical_idx else _format_lag(ts_c, rec_m.get("timestamp"))
            score_lbl = "Canonical" if m == canonical_idx else (
                score_formatter(info, d, lag_str) if score_formatter else f"{d} bits"
            )
            members.append({
                "row_idx": rec_m["row_idx"],
                "title": rec_m["title"],
                "source": rec_m["source"],
                "author": rec_m["author"],
                "date_str": rec_m["date_str"],
                "timestamp": rec_m["timestamp"],
                "dist": d,
                "lag_str": lag_str,
                "score_label": score_lbl,
                "is_canonical": (m == canonical_idx),
            })

        cid = f"C_{len(all_clusters) + 1:04d}"
        for m in filtered:
            cluster_meta_by_row[m] = (cid, len(filtered))

        all_clusters.append({
            "cluster_id": cid,
            "count": len(filtered),
            "max_dist": max_cluster_dist,
            "canonical": members[0],
            "members": members,
        })

    canonical_indices.sort()
    all_clusters.sort(key=lambda c: (-c["count"], _oldest_sort_key(c["canonical"])))
    return all_clusters, [], canonical_indices, cluster_meta_by_row


def cluster_articles_by_method(
    records,
    method="simhash",
    max_dist=16,
    jaccard_threshold=0.50,
    containment_threshold=0.65,
    tfidf_threshold=0.45,
    embedding_threshold=0.76,
    min_cluster_size=2,
    cross_source_only=False,
    omit_same_authors=False,
    unique_co_authors=False,
    canonical_mode="oldest",
    use_simhash_prefilter=False,
    progress_cb=None,
):
    if method == "simhash":
        clusters, groups, canonical_indices, meta = cluster_articles(
            records,
            max_dist=max_dist,
            min_cluster_size=min_cluster_size,
            cross_source_only=cross_source_only,
            omit_same_authors=omit_same_authors,
            unique_co_authors=unique_co_authors,
            canonical_mode=canonical_mode,
        )
        for cl in clusters:
            ts_c = cl["canonical"].get("timestamp")
            for m in cl["members"]:
                if not m.get("is_canonical"):
                    lag = _format_lag(ts_c, m.get("timestamp"))
                    m["lag_str"] = lag
                    m["score_label"] = f"{m['dist']} bits ({lag})" if lag else f"{m['dist']} bits"
        return clusters, groups, canonical_indices, meta

    n = len(records)
    if n == 0:
        return [], [], [], {}

    adj = defaultdict(dict)

    if method == "shingle":
        shingles = []
        for rec in records:
            sh = rec.get("shingles")
            if sh is None:
                sh = _word_shingles(rec.get("full_text", rec.get("title", "")), k=5)
                rec["shingles"] = sh
            shingles.append(sh)

        for i in range(n):
            if progress_cb is not None and (i == 0 or i % max(1, n // 25) == 0):
                progress_cb(int((i / max(1, n)) * 90))
            hi = records[i]["simhash"] if use_simhash_prefilter else 0
            si = shingles[i]
            if not si:
                continue
            src_i = records[i].get("source", "")
            for j in range(i + 1, n):
                if use_simhash_prefilter:
                    hj = records[j]["simhash"]
                    if hi and hj and hamming_distance_128(hi, hj) > max_dist:
                        continue
                if cross_source_only and src_i and src_i == records[j].get("source", ""):
                    continue
                sj = shingles[j]
                if not sj:
                    continue
                inter = len(si & sj)
                if inter == 0:
                    continue
                union = len(si) + len(sj) - inter
                jac = inter / union if union else 0.0
                cont = inter / min(len(si), len(sj))
                if jac >= jaccard_threshold or cont >= containment_threshold:
                    sc = max(jac, cont)
                    info = {"score": sc, "jac": jac, "cont": cont}
                    adj[i][j] = info
                    adj[j][i] = info

        def _fmt_sh(info, _d, lag):
            base = f"J:{info.get('jac', 0):.2f} C:{info.get('cont', 0):.2f}"
            return f"{base} ({lag})" if lag else base

        return _build_clusters_from_adj(
            records,
            adj,
            min_cluster_size=min_cluster_size,
            cross_source_only=cross_source_only,
            omit_same_authors=omit_same_authors,
            unique_co_authors=unique_co_authors,
            canonical_mode=canonical_mode,
            score_formatter=_fmt_sh,
        )

    if method == "embedding":
        from Addons.Czech_journals.widgets.dynamic_themes.clustering import (
            _compute_sentence_embeddings,
            is_bertopic_model_available,
        )
        if not is_bertopic_model_available():
            raise RuntimeError("MiniLM-L12-v2 model is not downloaded. Download it in Dynamic Themes first.")
        if all(rec.get("embedding") is not None for rec in records):
            E = np.vstack([rec["embedding"] for rec in records])
            if progress_cb is not None:
                progress_cb(85)
        else:
            texts = [rec.get("full_text", rec.get("title", "")) or "" for rec in records]
            emb_cb = (lambda p: progress_cb(int(p * 0.85))) if progress_cb is not None else None
            E = _compute_sentence_embeddings(texts, use_cache=True, progress_cb=emb_cb)
            for i, rec in enumerate(records):
                rec["embedding"] = E[i]

        batch_size = 500
        for start in range(0, n, batch_size):
            end = min(n, start + batch_size)
            block = E[start:end] @ E.T
            if progress_cb is not None:
                progress_cb(85 + int((end / max(1, n)) * 12))
            for local_i in range(end - start):
                i = start + local_i
                src_i = records[i].get("source", "")
                row_sims = block[local_i]
                hits = np.where(row_sims >= embedding_threshold)[0]
                for j in hits:
                    j = int(j)
                    if j <= i:
                        continue
                    if cross_source_only and src_i and src_i == records[j].get("source", ""):
                        continue
                    sc = float(row_sims[j])
                    info = {"score": sc}
                    adj[i][j] = info
                    adj[j][i] = info

        def _fmt_emb(info, _d, lag):
            base = f"{info.get('score', 0):.2f} emb"
            return f"{base} ({lag})" if lag else base

        return _build_clusters_from_adj(
            records,
            adj,
            min_cluster_size=min_cluster_size,
            cross_source_only=cross_source_only,
            omit_same_authors=omit_same_authors,
            unique_co_authors=unique_co_authors,
            canonical_mode=canonical_mode,
            score_formatter=_fmt_emb,
        )

    from sklearn.feature_extraction.text import TfidfVectorizer
    texts = [rec.get("full_text", rec.get("title", "")) or "" for rec in records]
    vec = TfidfVectorizer(
        ngram_range=(1, 2),
        min_df=2 if n >= 5 else 1,
        max_df=0.75 if n >= 5 else 1.0,
        max_features=25000,
        sublinear_tf=True,
    )
    try:
        X = vec.fit_transform(texts)
    except ValueError:
        return [], [], list(range(n)), {i: ("UNIQUE", 1) for i in range(n)}

    batch_size = 500
    for start in range(0, n, batch_size):
        end = min(n, start + batch_size)
        block = (X[start:end] @ X.T).toarray()
        for local_i in range(end - start):
            i = start + local_i
            src_i = records[i].get("source", "")
            row_sims = block[local_i]
            hits = np.where(row_sims >= tfidf_threshold)[0]
            for j in hits:
                j = int(j)
                if j <= i:
                    continue
                if cross_source_only and src_i and src_i == records[j].get("source", ""):
                    continue
                sc = float(row_sims[j])
                info = {"score": sc}
                adj[i][j] = info
                adj[j][i] = info

    def _fmt_tf(info, _d, lag):
        base = f"{info.get('score', 0):.2f} cos"
        return f"{base} ({lag})" if lag else base

    return _build_clusters_from_adj(
        records,
        adj,
        min_cluster_size=min_cluster_size,
        cross_source_only=cross_source_only,
        omit_same_authors=omit_same_authors,
        unique_co_authors=unique_co_authors,
        canonical_mode=canonical_mode,
        score_formatter=_fmt_tf,
    )
