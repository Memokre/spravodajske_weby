import numpy as np

TITLES = {
    "prezident", "prezidenta", "prezidentem", "prezidentovi",
    "premiér", "premiéra", "premiérem", "premiérovi",
    "ministr", "ministra", "ministrem", "ministrovi",
    "poslanec", "poslance", "poslancem", "poslanci",
    "senátor", "senátora", "senátorem", "senátorovi",
    "předseda", "předsedy", "předsedou", "předsedovi",
    "kancléř", "kancléře", "kancléřem", "kancléři",
    "primátor", "primátora", "starosta", "starosty",
    "pan", "pana", "panem", "paní",
    "dr", "ing", "prof", "doc", "generál", "král", "princ"
}


def _fold_diacritics(text: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFKD", str(text or "").strip().lower())
    return "".join(ch for ch in s if not unicodedata.combining(ch))


class EntitySuggester:
    def __init__(self, entities_data):
        from sklearn.feature_extraction.text import TfidfVectorizer
        self.entities_data = entities_data or []
        self.vocabulary = [e["name"] for e in self.entities_data]
        self.vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4))
        if self.vocabulary:
            self.vocab_matrix = self.vectorizer.fit_transform([_fold_diacritics(v) for v in self.vocabulary])
        else:
            self.vocab_matrix = None

    def compute_alignment_confidence(self, query_parts, cand_parts, main_type):
        if not query_parts or not cand_parts:
            return 0.0
        from sklearn.metrics.pairwise import linear_kernel
        n = len(query_parts)
        m = len(cand_parts)

        token_matrix = self.vectorizer.transform(query_parts + cand_parts)
        sim_matrix = linear_kernel(token_matrix[:n], token_matrix[n:])

        if main_type == "PER" and n == 1 and m >= 2:
            return 0.0

        if main_type == "PER" and n >= 2 and m >= 2:
            surname_sim = sim_matrix[n - 1, m - 1]
            if surname_sim < 0.45:
                return 0.0
            first_sim = sim_matrix[0, 0]
            q0 = query_parts[0].rstrip(".")
            c0 = cand_parts[0].rstrip(".")
            initial_match = (len(q0) == 1 and c0.startswith(q0)) or (len(c0) == 1 and q0.startswith(c0))
            if n == 2 and m == 2 and not initial_match:
                if cand_parts[0] not in TITLES and first_sim < 0.45:
                    return 0.0

        cand_best = np.max(sim_matrix, axis=0)
        query_best = np.max(sim_matrix, axis=1)

        if m == 1:
            best_query_idx = int(np.argmax(sim_matrix[:, 0]))
            if main_type == "PER":
                if best_query_idx == n - 1 and n > 1:
                    return float(cand_best[0])
                return 0.0
            if n >= 2 and any(
                p.isdigit() for i, p in enumerate(query_parts) if i != best_query_idx
            ):
                return 0.0
            if best_query_idx == n - 1 and n > 1:
                return float(cand_best[0])
            return float(cand_best[0] * 0.70)

        unaligned_count = sum(1 for s in cand_best if s < 0.25)
        penalty = unaligned_count * 0.25
        sym_score = 0.5 * (float(np.mean(cand_best)) + float(np.mean(query_best)))
        return max(0.0, sym_score - penalty)

    def suggest_variants(self, main_name, main_type, threshold=0.45, excluded_lookup=None):
        if self.vocab_matrix is None or not self.vocabulary:
            return []
        excluded = excluded_lookup or set()
        clean_main = _fold_diacritics(main_name)
        query_parts = [t for t in clean_main.split() if t.strip(".")]
        query_tokens = [clean_main] + query_parts
        unique_tokens = list(dict.fromkeys(query_tokens))
        if not unique_tokens:
            return []
        from sklearn.metrics.pairwise import linear_kernel
        query_matrix = self.vectorizer.transform(unique_tokens)
        cosine_similarities = linear_kernel(query_matrix, self.vocab_matrix)
        matched_indices = set()
        for i in range(cosine_similarities.shape[0]):
            hits = np.where(cosine_similarities[i] >= threshold)[0]
            matched_indices.update(hits)
        candidates = []
        for idx in sorted(matched_indices):
            ent = self.entities_data[idx]
            uid = ent.get("unique_id", f"{ent['name']} [{ent['type']}]")
            if ent.get("type") != main_type:
                continue
            cand_clean = _fold_diacritics(ent["name"])
            if cand_clean == clean_main:
                continue
            if uid in excluded:
                continue

            cand_parts = [t for t in cand_clean.split() if t.strip(".")]
            confidence = self.compute_alignment_confidence(query_parts, cand_parts, main_type)

            if confidence >= threshold:
                freq = ent.get("freq", 0)
                candidates.append((uid, confidence, freq))

        candidates.sort(key=lambda x: (-x[1], -x[2], x[0]))
        return [c[0] for c in candidates]
