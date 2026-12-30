from AnyQt.QtCore import QThread, pyqtSignal

from Addons.Czech_journals.utils.corpus import (
    detect_corpus_attributes,
    extract_column,
    find_corpus_variable,
    parse_date_value,
)
from .simhash import (
    combine_text_fields,
    compute_simhash_128,
    cluster_articles_by_method,
)


class SimHashWorker(QThread):
    progress = pyqtSignal(int)
    finished = pyqtSignal(list, list, list, dict)
    error = pyqtSignal(str)

    def __init__(
        self,
        corpus,
        selected_fields=None,
        method="simhash",
        max_dist=16,
        jaccard_threshold=0.50,
        containment_threshold=0.65,
        tfidf_threshold=0.45,
        embedding_threshold=0.76,
        min_cluster_size=2,
        lead_words=180,
        cross_source_only=False,
        omit_same_authors=False,
        unique_co_authors=False,
        canonical_mode="oldest",
        use_simhash_prefilter=False,
    ):
        super().__init__()
        self.corpus = corpus
        self.selected_fields = list(selected_fields or [])
        self.method = method
        self.max_dist = int(max_dist)
        self.jaccard_threshold = float(jaccard_threshold)
        self.containment_threshold = float(containment_threshold)
        self.tfidf_threshold = float(tfidf_threshold)
        self.embedding_threshold = float(embedding_threshold)
        self.min_cluster_size = int(min_cluster_size)
        self.lead_words = int(lead_words)
        self.cross_source_only = bool(cross_source_only)
        self.omit_same_authors = bool(omit_same_authors)
        self.unique_co_authors = bool(unique_co_authors)
        self.canonical_mode = str(canonical_mode or "oldest")
        self.use_simhash_prefilter = bool(use_simhash_prefilter)
        self._is_stopped = False

    def stop(self):
        self._is_stopped = True

    def run(self):
        try:
            if self.corpus is None or len(self.corpus) == 0:
                self.finished.emit([], [], [], {})
                return

            attrs = detect_corpus_attributes(self.corpus)
            var_title = attrs.get("title")
            var_source = attrs.get("source")
            var_author = attrs.get("author")
            var_date = attrs.get("date")
            var_body = attrs.get("body")

            all_vars = list(self.corpus.domain.variables) + list(self.corpus.domain.metas)
            var_scraped = find_corpus_variable(all_vars, ["scraped_at", "scraped", "created_at", "fetched_at"])
            var_by_name = {v.name: v for v in all_vars}
            compare_vars = [var_by_name[name] for name in self.selected_fields if name in var_by_name]
            if not compare_vars:
                compare_vars = [v for v in (var_title, var_body) if v is not None]

            total = len(self.corpus)
            titles_col = extract_column(self.corpus, var_title, "")
            sources_col = extract_column(self.corpus, var_source, "")
            authors_col = extract_column(self.corpus, var_author, "")
            dates_col = extract_column(self.corpus, var_date, None)
            scraped_col = extract_column(self.corpus, var_scraped, None) if var_scraped is not None else None
            compare_cols = [extract_column(self.corpus, v, "") for v in compare_vars]

            records = []
            step = max(1, total // 50)

            for idx in range(total):
                if self._is_stopped:
                    return
                title = str(titles_col[idx] or "").strip()
                if not title and compare_cols:
                    title = str(compare_cols[0][idx] or "").strip()[:120]
                source = str(sources_col[idx] or "").strip()
                author = str(authors_col[idx] or "").strip()

                raw_date = dates_col[idx]
                dt = parse_date_value(raw_date)
                if dt is None and scraped_col is not None:
                    raw_scraped = scraped_col[idx]
                    dt = parse_date_value(raw_scraped)
                    if dt is not None:
                        raw_date = raw_scraped
                if dt is not None:
                    ts = dt.timestamp()
                    date_str = dt.strftime("%Y-%m-%d %H:%M")
                else:
                    ts = None
                    raw_str = str(raw_date).strip() if raw_date is not None else ""
                    date_str = "" if raw_str.lower() in ("?", "nan", "none", "null", "unknown") else raw_str

                parts = [col[idx] for col in compare_cols]
                if self.method == "simhash" or (self.method == "shingle" and self.use_simhash_prefilter):
                    lead = combine_text_fields(parts, self.lead_words)
                    h = compute_simhash_128(lead)
                    simhash_ready = True
                else:
                    h = 0
                    simhash_ready = False
                full_text = combine_text_fields(parts, 2000)

                records.append({
                    "row_idx": idx,
                    "title": title or f"Article {idx + 1}",
                    "source": source,
                    "author": author,
                    "date_str": date_str,
                    "timestamp": ts,
                    "simhash": h,
                    "simhash_ready": simhash_ready,
                    "full_text": full_text,
                })

                if idx % step == 0:
                    prep_cap = 80 if self.method == "simhash" else 15
                    self.progress.emit(int(((idx + 1) / total) * prep_cap))

            if self._is_stopped:
                return

            prep_base = 80 if self.method == "simhash" else 15
            span = 100 - prep_base
            def _cluster_progress(pct):
                if not self._is_stopped:
                    self.progress.emit(min(99, int(prep_base + (pct / 100.0) * span)))

            clusters, all_groups, canonical_indices, cluster_meta = cluster_articles_by_method(
                records,
                method=self.method,
                max_dist=self.max_dist,
                jaccard_threshold=self.jaccard_threshold,
                containment_threshold=self.containment_threshold,
                tfidf_threshold=self.tfidf_threshold,
                embedding_threshold=self.embedding_threshold,
                min_cluster_size=self.min_cluster_size,
                cross_source_only=self.cross_source_only,
                omit_same_authors=self.omit_same_authors,
                unique_co_authors=self.unique_co_authors,
                canonical_mode=self.canonical_mode,
                use_simhash_prefilter=self.use_simhash_prefilter,
                progress_cb=_cluster_progress,
            )
            self.progress.emit(100)
            if not self._is_stopped:
                self.finished.emit(records, clusters, canonical_indices, cluster_meta)
        except Exception as exc:
            if not self._is_stopped:
                self.error.emit(str(exc))


class ReclusterWorker(QThread):
    progress = pyqtSignal(int)
    finished = pyqtSignal(list, list, list, dict)
    error = pyqtSignal(str)

    def __init__(
        self,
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
    ):
        super().__init__()
        self.records = records
        self.method = method
        self.max_dist = int(max_dist)
        self.jaccard_threshold = float(jaccard_threshold)
        self.containment_threshold = float(containment_threshold)
        self.tfidf_threshold = float(tfidf_threshold)
        self.embedding_threshold = float(embedding_threshold)
        self.min_cluster_size = int(min_cluster_size)
        self.cross_source_only = bool(cross_source_only)
        self.omit_same_authors = bool(omit_same_authors)
        self.unique_co_authors = bool(unique_co_authors)
        self.canonical_mode = str(canonical_mode or "oldest")
        self.use_simhash_prefilter = bool(use_simhash_prefilter)
        self._is_stopped = False

    def stop(self):
        self._is_stopped = True

    def run(self):
        try:
            def _recluster_progress(pct):
                if not self._is_stopped:
                    self.progress.emit(min(99, int(pct)))

            self.progress.emit(5)
            clusters, _, canonical_indices, cluster_meta = cluster_articles_by_method(
                self.records,
                method=self.method,
                max_dist=self.max_dist,
                jaccard_threshold=self.jaccard_threshold,
                containment_threshold=self.containment_threshold,
                tfidf_threshold=self.tfidf_threshold,
                embedding_threshold=self.embedding_threshold,
                min_cluster_size=self.min_cluster_size,
                cross_source_only=self.cross_source_only,
                omit_same_authors=self.omit_same_authors,
                unique_co_authors=self.unique_co_authors,
                canonical_mode=self.canonical_mode,
                use_simhash_prefilter=self.use_simhash_prefilter,
                progress_cb=_recluster_progress,
            )
            self.progress.emit(100)
            if not self._is_stopped:
                self.finished.emit(self.records, clusters, canonical_indices, cluster_meta)
        except Exception as exc:
            if not self._is_stopped:
                self.error.emit(str(exc))
