import hashlib
import re
from collections import Counter, defaultdict

import numpy as np


_WORD_RE = re.compile(r"\w{3,}", re.UNICODE)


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
        ordered = sorted(members, key=lambda m: _oldest_sort_key(records[m]))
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
