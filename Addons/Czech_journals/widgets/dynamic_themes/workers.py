from AnyQt.QtCore import QThread, pyqtSignal

from Addons.Czech_journals.utils.corpus import (
    detect_corpus_attributes,
    find_corpus_variable,
    get_instance_value,
    parse_date_value,
    split_ner_tokens,
)
from .engine import (
    BERTOPIC_MODEL_NAME,
    filter_baseline_indices,
    run_dynamic_themes,
)


def _extract_combined_text(inst, vars_list, title_var=None):
    parts = []
    for v in vars_list:
        val = get_instance_value(inst, v, "")
        if val is not None:
            s = str(val).strip()
            if s:
                parts.append(s)
                if title_var is not None and v.name == title_var.name:
                    parts.append(s)
    return " ".join(parts)


def _extract_ner_string(inst, ner_vars):
    tokens = []
    for v in ner_vars:
        if v is None:
            continue
        val = get_instance_value(inst, v, None)
        for ent in split_ner_tokens(val):
            tokens.append(ent.replace(" ", "_").lower())
    return " ".join(tokens)


class BertModelDownloadWorker(QThread):
    progress = pyqtSignal(int)
    finished = pyqtSignal(bool, str)

    def __init__(self, model_name=BERTOPIC_MODEL_NAME):
        super().__init__()
        self.model_name = model_name

    def run(self):
        try:
            from huggingface_hub import snapshot_download

            self.progress.emit(10)
            snapshot_download(repo_id=self.model_name)
            self.progress.emit(100)
            self.finished.emit(True, "")
        except Exception as exc:
            self.finished.emit(False, str(exc))


class DynamicThemesWorker(QThread):
    progress = pyqtSignal(int)
    finished = pyqtSignal(list, dict, list, object, list, dict)
    error = pyqtSignal(str)

    def __init__(
        self,
        target_corpus,
        baseline_corpus=None,
        selected_fields=None,
        dedup_col="url",
        source_col="",
        exclude_target=True,
        method="tfcluster",
        cluster_threshold=0.22,
        novelty_threshold=0.80,
        min_articles=2,
        min_sources=2,
        min_term_df=2,
        detect_passed=True,
        fade_days=5,
        ner_weight=0.35,
        half_life_days=3.0,
        partial_thresh=0.18,
        baseline_counts_cache=None,
        append_baseline_related=False,
        append_baseline_statuses=None,
        baseline_top_anchors=5,
        baseline_top_broad=7,
        baseline_min_anchors=1,
        baseline_min_total=3,
        baseline_match_similarity=0.30,
        nmf_topics=25,
        nmf_min_weight=0.24,
        hdbscan_min_cluster=5,
        umap_neighbors=15,
        cache_embeddings=True,
        detect_bursts=True,
        burst_s=2.0,
        burst_gamma=1.0,
    ):
        super().__init__()
        self.target_corpus = target_corpus
        self.baseline_corpus = baseline_corpus
        self.selected_fields = list(selected_fields or [])
        self.dedup_col = dedup_col
        self.source_col = source_col
        self.exclude_target = exclude_target
        self.method = method
        self.cluster_threshold = cluster_threshold
        self.novelty_threshold = novelty_threshold
        self.min_articles = min_articles
        self.min_sources = min_sources
        self.min_term_df = min_term_df
        self.detect_passed = detect_passed
        self.fade_days = fade_days
        self.ner_weight = ner_weight
        self.half_life_days = half_life_days
        self.partial_thresh = partial_thresh
        self.baseline_counts_cache = baseline_counts_cache
        self.append_baseline_related = append_baseline_related
        self.append_baseline_statuses = list(append_baseline_statuses or ("ongoing", "resurfacing", "decaying"))
        self.baseline_top_anchors = baseline_top_anchors
        self.baseline_top_broad = baseline_top_broad
        self.baseline_min_anchors = baseline_min_anchors
        self.baseline_min_total = baseline_min_total
        self.baseline_match_similarity = baseline_match_similarity
        self.nmf_topics = nmf_topics
        self.nmf_min_weight = nmf_min_weight
        self.hdbscan_min_cluster = hdbscan_min_cluster
        self.umap_neighbors = umap_neighbors
        self.cache_embeddings = cache_embeddings
        self.detect_bursts = detect_bursts
        self.burst_s = burst_s
        self.burst_gamma = burst_gamma
        self._is_stopped = False

    def stop(self):
        self._is_stopped = True

    def _resolve_vars(self, corpus):
        all_vars = list(corpus.domain.variables) + list(corpus.domain.metas)
        by_name = {v.name: v for v in all_vars}
        attrs = detect_corpus_attributes(corpus)

        text_vars = [by_name[name] for name in self.selected_fields if name in by_name]
        if not text_vars:
            for k in ("title", "body"):
                if attrs.get(k) is not None:
                    text_vars.append(attrs[k])

        ner_vars = [
            attrs.get(k)
            for k in ("ner_per", "ner_org", "ner_loc", "ner_misc")
            if attrs.get(k) is not None
        ]
        dedup_var = by_name.get(self.dedup_col) if self.dedup_col else None
        source_var = by_name.get(self.source_col) if self.source_col else attrs.get("source")
        return text_vars, dedup_var, source_var, ner_vars, attrs

    def run(self):
        try:
            if self.target_corpus is None or len(self.target_corpus) == 0:
                self.finished.emit([], {}, [], None, [], {})
                return

            t_text_vars, t_dedup_var, t_source_var, t_ner_vars, t_attrs = self._resolve_vars(self.target_corpus)
            var_title = t_attrs.get("title")
            var_date = t_attrs.get("date")
            var_scraped = find_corpus_variable(
                list(self.target_corpus.domain.variables) + list(self.target_corpus.domain.metas),
                ["scraped_at"],
            )
            var_author = t_attrs.get("author")

            target_texts = []
            target_ners = []
            target_sources = []
            target_dates = []
            target_dedup_keys = []
            target_meta = []

            n_t = len(self.target_corpus)
            last_t_pct = 1
            for idx in range(n_t):
                if self._is_stopped:
                    return
                if n_t > 0 and idx % 200 == 0:
                    pct = 1 + int((idx / n_t) * 9)
                    if pct > last_t_pct:
                        last_t_pct = pct
                        self.progress.emit(pct)
                inst = self.target_corpus[idx]
                txt = _extract_combined_text(inst, t_text_vars, title_var=var_title)
                ner_str = _extract_ner_string(inst, t_ner_vars)
                src = str(get_instance_value(inst, t_source_var, "") or "").strip()
                auth = str(get_instance_value(inst, var_author, "") or "").strip()
                title = str(get_instance_value(inst, var_title, "") or "").strip()
                if not title and txt:
                    title = txt[:120]

                raw_date = get_instance_value(inst, var_date, None)
                dt = parse_date_value(raw_date)
                if dt is None and var_scraped is not None:
                    raw_scraped = get_instance_value(inst, var_scraped, None)
                    dt = parse_date_value(raw_scraped)
                    if dt is not None:
                        raw_date = raw_scraped
                date_str = dt.strftime("%Y-%m-%d %H:%M") if dt is not None else (
                    str(raw_date).strip() if raw_date is not None else ""
                )

                target_texts.append(txt)
                target_ners.append(ner_str)
                target_sources.append(src)
                target_dates.append(dt.date() if dt is not None else None)
                target_dedup_keys.append(get_instance_value(inst, t_dedup_var, None) if t_dedup_var else None)
                target_meta.append({
                    "row_idx": idx,
                    "title": title or f"Article {idx + 1}",
                    "source": src,
                    "author": auth,
                    "date_str": date_str,
                    "timestamp": dt.timestamp() if dt is not None else None,
                })

            self.progress.emit(10)
            if self._is_stopped:
                return

            baseline_texts = []
            baseline_ners = []
            baseline_dates = []
            baseline_sources = []
            baseline_titles = []
            kept_indices = []
            if self.baseline_corpus is not None and len(self.baseline_corpus) > 0:
                b_text_vars, b_dedup_var, b_source_var, b_ner_vars, b_attrs = self._resolve_vars(self.baseline_corpus)
                b_title_var = b_attrs.get("title")
                b_date_var = b_attrs.get("date")
                b_scraped_var = find_corpus_variable(
                    list(self.baseline_corpus.domain.variables) + list(self.baseline_corpus.domain.metas),
                    ["scraped_at"],
                )
                n_b = len(self.baseline_corpus)

                if t_dedup_var is not None and b_dedup_var is not None and self.exclude_target:
                    b_keys = [
                        get_instance_value(self.baseline_corpus[i], b_dedup_var, None)
                        for i in range(n_b)
                    ]
                    is_url = "url" in self.dedup_col.lower()
                    kept_indices = filter_baseline_indices(
                        b_keys,
                        target_dedup_keys,
                        is_url=is_url,
                        exclude_target=True,
                    )
                else:
                    kept_indices = list(range(n_b))

                n_kept = len(kept_indices)
                last_b_pct = 10
                for pos, b_idx in enumerate(kept_indices):
                    if self._is_stopped:
                        return
                    if n_kept > 0 and pos % 500 == 0:
                        pct = 10 + int((pos / n_kept) * 15)
                        if pct > last_b_pct:
                            last_b_pct = pct
                            self.progress.emit(pct)
                    inst = self.baseline_corpus[b_idx]
                    baseline_texts.append(_extract_combined_text(inst, b_text_vars, title_var=b_title_var))
                    baseline_ners.append(_extract_ner_string(inst, b_ner_vars))
                    if self.append_baseline_related:
                        b_dt = parse_date_value(get_instance_value(inst, b_date_var, None))
                        if b_dt is None and b_scraped_var is not None:
                            b_dt = parse_date_value(get_instance_value(inst, b_scraped_var, None))
                        baseline_dates.append(b_dt.date() if b_dt is not None else None)
                        baseline_sources.append(str(get_instance_value(inst, b_source_var, "") or "").strip())
                        baseline_titles.append(str(get_instance_value(inst, b_title_var, "") or "").strip())

            self.progress.emit(25)
            if self._is_stopped:
                return

            themes, assignments, updated_cache, timeline_rows, baseline_assignments = run_dynamic_themes(
                target_texts=target_texts,
                target_sources=target_sources,
                baseline_texts=baseline_texts,
                method=self.method,
                cluster_threshold=self.cluster_threshold,
                novelty_threshold=self.novelty_threshold,
                min_articles=self.min_articles,
                min_sources=self.min_sources,
                min_term_df=self.min_term_df,
                baseline_counts_cache=self.baseline_counts_cache,
                target_titles=[m["title"] for m in target_meta],
                target_timestamps=[m["timestamp"] for m in target_meta],
                target_dates=target_dates,
                target_ners=target_ners,
                baseline_ners=baseline_ners,
                ner_weight=self.ner_weight,
                half_life_days=self.half_life_days,
                partial_thresh=self.partial_thresh,
                detect_passed=self.detect_passed,
                fade_days=self.fade_days,
                baseline_dates=baseline_dates,
                baseline_sources=baseline_sources,
                baseline_indices=kept_indices,
                append_baseline_related=self.append_baseline_related,
                append_baseline_statuses=self.append_baseline_statuses,
                baseline_titles=baseline_titles,
                baseline_top_anchors=self.baseline_top_anchors,
                baseline_top_broad=self.baseline_top_broad,
                baseline_min_anchors=self.baseline_min_anchors,
                baseline_min_total=self.baseline_min_total,
                baseline_match_similarity=self.baseline_match_similarity,
                nmf_topics=self.nmf_topics,
                nmf_min_weight=self.nmf_min_weight,
                hdbscan_min_cluster=self.hdbscan_min_cluster,
                umap_neighbors=self.umap_neighbors,
                cache_embeddings=self.cache_embeddings,
                detect_bursts=self.detect_bursts,
                burst_s=self.burst_s,
                burst_gamma=self.burst_gamma,
                progress_cb=self.progress.emit,
            )
            self.progress.emit(100)
            if not self._is_stopped:
                self.finished.emit(themes, assignments, target_meta, updated_cache, timeline_rows, baseline_assignments)
        except Exception as exc:
            if not self._is_stopped:
                self.error.emit(str(exc))
