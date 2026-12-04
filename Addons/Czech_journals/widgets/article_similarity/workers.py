from AnyQt.QtCore import QThread, pyqtSignal

from Addons.Czech_journals.utils.corpus import (
    detect_corpus_attributes,
    get_instance_value,
    parse_date_value,
)
from .simhash import (
    combine_text_fields,
    compute_simhash_128,
    cluster_articles,
)


class SimHashWorker(QThread):
    progress = pyqtSignal(int)
    finished = pyqtSignal(list, list, list, dict)
    error = pyqtSignal(str)

    def __init__(
        self,
        corpus,
        selected_fields=None,
        max_dist=6,
        min_cluster_size=2,
        lead_words=180,
        cross_source_only=False,
        omit_same_authors=False,
        unique_co_authors=False,
    ):
        super().__init__()
        self.corpus = corpus
        self.selected_fields = list(selected_fields or [])
        self.max_dist = max_dist
        self.min_cluster_size = min_cluster_size
        self.lead_words = lead_words
        self.cross_source_only = cross_source_only
        self.omit_same_authors = omit_same_authors
        self.unique_co_authors = unique_co_authors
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
            var_by_name = {v.name: v for v in all_vars}
            compare_vars = [var_by_name[name] for name in self.selected_fields if name in var_by_name]
            if not compare_vars:
                compare_vars = [v for v in (var_title, var_body) if v is not None]

            total = len(self.corpus)
            records = []
            step = max(1, total // 50)

            for idx in range(total):
                if self._is_stopped:
                    return
                inst = self.corpus[idx]
                title = str(get_instance_value(inst, var_title, "") or "").strip()
                if not title and compare_vars:
                    title = str(get_instance_value(inst, compare_vars[0], "") or "").strip()[:120]
                source = str(get_instance_value(inst, var_source, "") or "").strip()
                author = str(get_instance_value(inst, var_author, "") or "").strip()

                raw_date = get_instance_value(inst, var_date, None)
                dt = parse_date_value(raw_date)
                if dt is not None:
                    ts = dt.timestamp()
                    date_str = dt.strftime("%Y-%m-%d %H:%M")
                else:
                    ts = None
                    date_str = str(raw_date).strip() if raw_date is not None else ""

                parts = [get_instance_value(inst, v, "") for v in compare_vars]
                lead = combine_text_fields(parts, self.lead_words)
                h = compute_simhash_128(lead)

                records.append({
                    "row_idx": idx,
                    "title": title or f"Article {idx + 1}",
                    "source": source,
                    "author": author,
                    "date_str": date_str,
                    "timestamp": ts,
                    "simhash": h,
                })

                if idx % step == 0:
                    self.progress.emit(int(((idx + 1) / total) * 80))

            if self._is_stopped:
                return

            clusters, all_groups, canonical_indices, cluster_meta = cluster_articles(
                records,
                max_dist=self.max_dist,
                min_cluster_size=self.min_cluster_size,
                cross_source_only=self.cross_source_only,
                omit_same_authors=self.omit_same_authors,
                unique_co_authors=self.unique_co_authors,
            )
            self.progress.emit(100)
            if not self._is_stopped:
                self.finished.emit(records, clusters, canonical_indices, cluster_meta)
        except Exception as exc:
            if not self._is_stopped:
                self.error.emit(str(exc))
