import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel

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


class EntitySuggester:
    def __init__(self, entities_data):
        self.entities_data = entities_data or []
        self.vocabulary = [e["name"] for e in self.entities_data]
        self.vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4))
        if self.vocabulary:
            self.vocab_matrix = self.vectorizer.fit_transform([v.lower() for v in self.vocabulary])
        else:
            self.vocab_matrix = None

    def compute_alignment_confidence(self, query_parts, cand_parts, main_type):
        if not query_parts or not cand_parts:
            return 0.0
        n = len(query_parts)
        m = len(cand_parts)

        token_matrix = self.vectorizer.transform(query_parts + cand_parts)
        sim_matrix = linear_kernel(token_matrix[:n], token_matrix[n:])

        if main_type == "PER" and n >= 2 and m >= 2:
            surname_sim = sim_matrix[n - 1, m - 1]
            if surname_sim < 0.45:
                return 0.0
            first_sim = sim_matrix[0, 0]
            if n == 2 and m == 2:
                if cand_parts[0] not in TITLES and first_sim < 0.45:
                    return 0.0

        cand_best = np.max(sim_matrix, axis=0)

        if m == 1:
            best_query_idx = int(np.argmax(sim_matrix[:, 0]))
            if best_query_idx == n - 1 and n > 1:
                return float(cand_best[0])
            return float(cand_best[0] * 0.70)

        unaligned_count = sum(1 for s in cand_best if s < 0.25)
        penalty = unaligned_count * 0.25
        avg_score = float(np.mean(cand_best)) - penalty
        return max(0.0, avg_score)

    def suggest_variants(self, main_name, main_type, threshold=0.45, excluded_lookup=None):
        if self.vocab_matrix is None or not self.vocabulary:
            return []
        excluded = excluded_lookup or set()
        clean_main = main_name.strip().lower()
        query_parts = [t.lower() for t in main_name.split() if len(t) >= 2]
        query_tokens = [clean_main] + query_parts
        unique_tokens = list(dict.fromkeys(query_tokens))
        if not unique_tokens:
            return []
        query_matrix = self.vectorizer.transform(unique_tokens)
        cosine_similarities = linear_kernel(query_matrix, self.vocab_matrix)
        matched_indices = set()
        for i in range(cosine_similarities.shape[0]):
            hits = np.where(cosine_similarities[i] >= threshold)[0]
            matched_indices.update(hits)
        candidates = []
        for idx in matched_indices:
            ent = self.entities_data[idx]
            uid = ent.get("unique_id", f"{ent['name']} [{ent['type']}]")
            if ent.get("type") != main_type:
                continue
            cand_clean = ent["name"].strip().lower()
            if cand_clean == clean_main:
                continue
            if uid in excluded:
                continue

            cand_parts = [t.lower() for t in cand_clean.split() if len(t) >= 2]
            confidence = self.compute_alignment_confidence(query_parts, cand_parts, main_type)

            if confidence >= threshold:
                freq = ent.get("freq", 0)
                candidates.append((uid, confidence, freq))

        candidates.sort(key=lambda x: (x[1], x[2]), reverse=True)
        return [c[0] for c in candidates]
