from AnyQt.QtCore import Qt

from Orange.data import Table, StringVariable
from Orange.widgets.settings import Setting
from Orange.widgets.widget import Input, Output, Msg

from Addons.Czech_journals.utils.signals import Corpus, RelationshipTable

from Addons.Czech_journals.widgets.core_ui import CzechJournalsWidgetBase
from Addons.Czech_journals.utils.corpus import detect_corpus_attributes
from Addons.Czech_journals.utils.funcs import mark_workflow_unsaved
from .article_similarity.simhash import cluster_articles_by_method
from .article_similarity.workers import SimHashWorker, ReclusterWorker
from .article_similarity.ui_builder import build_article_similarity_ui
from .article_similarity.controller import (
    handle_header_click,
    render_folders,
    emit_outputs,
    emit_selected_corpus,
    open_item_in_drawer,
)


class OWArticleSimilarity(CzechJournalsWidgetBase):
    name = "Article Similarity"
    help = "widgets/article_similarity"
    description = "Group near-duplicate and syndicated articles using 128-bit SimHash and inspect canonical folders."
    icon = "icons/article_similarity.svg"
    priority = 66
    category = "Czech Journals"

    want_main_area = False
    resizing_enabled = True

    similarity_method = Setting("simhash", schema_only=True)
    preset_name = Setting("BALANCED", schema_only=True)
    max_dist = Setting(16, schema_only=True)
    jaccard_threshold = Setting(0.50, schema_only=True)
    containment_threshold = Setting(0.65, schema_only=True)
    tfidf_threshold = Setting(0.45, schema_only=True)
    embedding_threshold = Setting(0.76, schema_only=True)
    min_cluster_size = Setting(2, schema_only=True)
    lead_words = Setting(180, schema_only=True)
    selected_fields = Setting([], schema_only=True)
    cross_source_only = Setting(False, schema_only=True)
    omit_same_authors = Setting(False, schema_only=True)
    unique_co_authors = Setting(False, schema_only=True)
    canonical_mode = Setting("oldest", schema_only=True)
    shingle_simhash_prefilter = Setting(False, schema_only=True)

    _PRESETS = {
        "STRICT": {
            "max_dist": 8,
            "jaccard_threshold": 0.70,
            "containment_threshold": 0.80,
            "tfidf_threshold": 0.65,
            "embedding_threshold": 0.86,
            "lead_words": 250,
        },
        "BALANCED": {
            "max_dist": 16,
            "jaccard_threshold": 0.50,
            "containment_threshold": 0.65,
            "tfidf_threshold": 0.45,
            "embedding_threshold": 0.76,
            "lead_words": 180,
        },
        "LOOSE": {
            "max_dist": 24,
            "jaccard_threshold": 0.35,
            "containment_threshold": 0.50,
            "tfidf_threshold": 0.35,
            "embedding_threshold": 0.66,
            "lead_words": 150,
        },
    }

    class Inputs:
        data = Input("Corpus", Corpus) if Corpus else None

    class Outputs:
        selected_corpus = Output("Selected Corpus", Corpus, default=True) if Corpus else None
        deduplicated_corpus = Output("Deduplicated Corpus", Corpus) if Corpus else None
        clusters_table = Output("Clusters Table", Table)
        syndication_graph = Output("Syndication Graph", RelationshipTable)

    class Error(CzechJournalsWidgetBase.Error):
        processing_error = Msg("Similarity computation failed: {}")

    class Warning(CzechJournalsWidgetBase.Warning):
        no_text = Msg("Input Corpus lacks title/body text columns.")
        unprocessed_text = Msg("No lemmatized/cleaned text column selected; SimHash is using unprocessed text.")

    _PROCESSED_TEXT_CANDIDATES = (
        "filtered_content",
        "lemmatized_text",
        "cleaned_content",
        "lemmas",
        "lemma_text",
    )

    def _find_processed_col(self, text_cols):
        lower_map = {c.lower(): c for c in text_cols}
        for cand in self._PROCESSED_TEXT_CANDIDATES:
            if cand in lower_map:
                return lower_map[cand]
        return None

    def _update_unprocessed_warning(self):
        if self.similarity_method != "simhash" or not self.selected_fields:
            self.Warning.unprocessed_text.clear()
            return
        processed_set = set(self._PROCESSED_TEXT_CANDIDATES)
        if any(f.lower() in processed_set for f in self.selected_fields):
            self.Warning.unprocessed_text.clear()
        else:
            self.Warning.unprocessed_text()

    corpus_requirements = {"text": "required"}

    def __init__(self):
        super().__init__()
        self.corpus = None
        self.worker = None
        self._records = []
        self._clusters = []
        self._canonical_indices = []
        self._cluster_meta = {}
        self._attr_vars = {}
        self._folder_sort_col = 1
        self._folder_sort_order = Qt.DescendingOrder
        self._inner_sort_col = 4
        self._inner_sort_order = Qt.AscendingOrder
        self._needs_recompute = False
        self._needs_recluster = False

        build_article_similarity_ui(self)
        self._update_threshold_labels()
        self._update_method_visibility()
        self._set_applied()

    def _set_apply_pending(self):
        self.set_action_pending(self.btn_apply, "Recalculate", font_size=12)

    def _set_applied(self):
        self.set_action_applied(self.btn_apply, "Applied", font_size=12)

    def _set_recalculating(self):
        self.set_action_applied(self.btn_apply, "Recalculating...", font_size=12)

    def on_apply_clicked(self):
        if self.corpus is None or len(self.corpus) == 0:
            return
        if self._needs_recompute or not self._records:
            self._start_worker()
            return
        self._recluster_cached()

    def _stop_worker(self):
        self.stop_worker("worker")

    def _update_threshold_labels(self):
        pct = ((128 - self.max_dist) / 128.0) * 100.0
        if self.similarity_method == "shingle":
            self.lbl_dist.setText(f"SimHash Pre-filter (Max Bits): {self.max_dist} / 128 ({pct:.1f}%)")
        else:
            self.lbl_dist.setText(f"Max Bit Distance: {self.max_dist} / 128 ({pct:.1f}% match)")
        if hasattr(self, "lbl_jaccard"):
            self.lbl_jaccard.setText(f"5-Gram Jaccard >= {self.jaccard_threshold:.2f}")
        if hasattr(self, "lbl_containment"):
            self.lbl_containment.setText(f"Containment >= {self.containment_threshold:.2f}")
        if hasattr(self, "lbl_tfidf"):
            self.lbl_tfidf.setText(f"TF-IDF Cosine >= {self.tfidf_threshold:.2f}")
        if hasattr(self, "lbl_embedding"):
            self.lbl_embedding.setText(f"Embedding Cosine >= {self.embedding_threshold:.2f}")

    def _update_method_visibility(self):
        m = self.similarity_method
        show_prefilter = (m == "shingle")
        if hasattr(self, "chk_simhash_prefilter"):
            self.chk_simhash_prefilter.setVisible(show_prefilter)
        if hasattr(self, "panel_simhash"):
            self.panel_simhash.setVisible(m == "simhash" or (m == "shingle" and bool(self.shingle_simhash_prefilter)))
        if hasattr(self, "panel_shingle"):
            self.panel_shingle.setVisible(m == "shingle")
        if hasattr(self, "panel_tfidf"):
            self.panel_tfidf.setVisible(m == "tfidf")
        if hasattr(self, "panel_embedding"):
            self.panel_embedding.setVisible(m == "embedding")
        if hasattr(self, "lbl_dist"):
            self._update_threshold_labels()

    def _set_custom_preset(self):
        if self.preset_name != "CUSTOM":
            self.preset_name = "CUSTOM"
            if hasattr(self, "combo_preset"):
                self.combo_preset.blockSignals(True)
                self.combo_preset.setCurrentText("CUSTOM")
                self.combo_preset.blockSignals(False)

    def on_method_changed(self):
        if hasattr(self, "combo_method"):
            self.similarity_method = self.combo_method.currentData() or "simhash"
        self._update_method_visibility()
        self._update_unprocessed_warning()
        mark_workflow_unsaved(self)
        needs_simhash = self.similarity_method == "simhash" or (
            self.similarity_method == "shingle" and bool(self.shingle_simhash_prefilter)
        )
        if needs_simhash and self._records and any(
            not r.get("simhash_ready", True) for r in self._records
        ):
            self._needs_recompute = True
        elif self.similarity_method == "embedding" and self._records and any(
            r.get("embedding") is None for r in self._records
        ):
            self._needs_recompute = True
        else:
            self._needs_recluster = True
        self._set_apply_pending()

    def on_simhash_prefilter_toggled(self):
        self._update_method_visibility()
        mark_workflow_unsaved(self)
        if self.shingle_simhash_prefilter and self._records and any(
            not r.get("simhash_ready", True) for r in self._records
        ):
            self._needs_recompute = True
        else:
            self._needs_recluster = True
        self._set_apply_pending()

    def on_preset_changed(self, text):
        if text not in self._PRESETS:
            self.preset_name = "CUSTOM"
            return
        self.preset_name = text
        cfg = self._PRESETS[text]
        self.max_dist = cfg["max_dist"]
        self.jaccard_threshold = cfg["jaccard_threshold"]
        self.containment_threshold = cfg["containment_threshold"]
        self.tfidf_threshold = cfg["tfidf_threshold"]
        self.embedding_threshold = cfg["embedding_threshold"]
        lead_changed = (self.lead_words != cfg["lead_words"])
        self.lead_words = cfg["lead_words"]
        for slider, val in (
            (self.slider_dist, self.max_dist),
            (self.slider_jaccard, int(round(self.jaccard_threshold * 100))),
            (self.slider_containment, int(round(self.containment_threshold * 100))),
            (self.slider_tfidf, int(round(self.tfidf_threshold * 100))),
            (self.slider_embedding, int(round(self.embedding_threshold * 100))),
        ):
            slider.blockSignals(True)
            slider.setValue(val)
            slider.blockSignals(False)
        self._update_threshold_labels()
        if hasattr(self, "spin_lead_words") and self.spin_lead_words is not None:
            self.spin_lead_words.blockSignals(True)
            self.spin_lead_words.setValue(self.lead_words)
            self.spin_lead_words.blockSignals(False)
        mark_workflow_unsaved(self)
        uses_simhash = self.similarity_method == "simhash" or (
            self.similarity_method == "shingle" and bool(self.shingle_simhash_prefilter)
        )
        if lead_changed and uses_simhash:
            self._needs_recompute = True
        else:
            self._needs_recluster = True
        self._set_apply_pending()

    @Inputs.data
    def set_data(self, data):
        self._stop_worker()
        self.Error.clear()
        self.Warning.no_text.clear()
        self.Warning.unprocessed_text.clear()
        self.corpus = data
        self._records = []
        self._clusters = []
        self._canonical_indices = []
        self._cluster_meta = {}
        self.drawer.hide()

        if not self.validate_corpus():
            self.fields_dropdown.blockSignals(True)
            self.fields_dropdown.set_options([], [])
            self.fields_dropdown.blockSignals(False)
            self.folder_tree.clear()
            return

        self._attr_vars = detect_corpus_attributes(self.corpus)
        all_vars = list(self.corpus.domain.metas) + list(self.corpus.domain.attributes)
        text_cols = [v.name for v in all_vars if isinstance(v, StringVariable)]
        if not text_cols:
            text_cols = [v.name for v in all_vars]

        processed_col = self._find_processed_col(text_cols)
        active_fields = [f for f in self.selected_fields if f in text_cols]
        if not active_fields:
            if self.similarity_method == "simhash" and processed_col:
                active_fields = [processed_col]
            else:
                defaults = []
                for key in ("title", "body"):
                    var = self._attr_vars.get(key)
                    if var is not None and var.name in text_cols and var.name not in defaults:
                        defaults.append(var.name)
                active_fields = defaults if defaults else (text_cols[:1] if text_cols else [])
        elif (
            self.similarity_method == "simhash"
            and processed_col
            and not any(f.lower() in set(self._PROCESSED_TEXT_CANDIDATES) for f in active_fields)
        ):
            active_fields = [processed_col]

        self.selected_fields = active_fields
        self.fields_dropdown.blockSignals(True)
        self.fields_dropdown.set_options(text_cols, active_fields)
        self.fields_dropdown.blockSignals(False)

        if not text_cols:
            self.Warning.no_text()
        else:
            self._update_unprocessed_warning()

        self._start_worker()

    def _clear_outputs(self):
        super()._clear_outputs()

    def _start_worker(self):
        if self.corpus is None or len(self.corpus) == 0:
            return
        self._stop_worker()
        self.Error.clear()
        self._set_recalculating()
        self.progressBarInit()

        self.worker = SimHashWorker(
            self.corpus,
            selected_fields=self.selected_fields,
            method=self.similarity_method,
            max_dist=self.max_dist,
            jaccard_threshold=self.jaccard_threshold,
            containment_threshold=self.containment_threshold,
            tfidf_threshold=self.tfidf_threshold,
            embedding_threshold=self.embedding_threshold,
            min_cluster_size=self.min_cluster_size,
            lead_words=self.lead_words,
            cross_source_only=self.cross_source_only,
            omit_same_authors=self.omit_same_authors,
            unique_co_authors=self.unique_co_authors,
            canonical_mode=self.canonical_mode,
            use_simhash_prefilter=self.shingle_simhash_prefilter,
        )
        self.worker.progress.connect(self.progressBarSet)
        self.worker.finished.connect(self._on_worker_finished)
        self.worker.error.connect(self._on_worker_error)
        self.worker.start()

    def _on_worker_finished(self, records, clusters, canonical_indices, cluster_meta):
        self.progressBarFinished()
        self._records = records
        self._clusters = clusters
        self._canonical_indices = canonical_indices
        self._cluster_meta = cluster_meta
        self._needs_recompute = False
        self._needs_recluster = False
        self._set_applied()
        self._render_folders()
        self._emit_outputs()

    def _on_worker_error(self, err_msg):
        self.progressBarFinished()
        self._clear_outputs()
        self._set_apply_pending()
        self.Error.worker_failed(f"Similarity computation failed: {err_msg}")

    def _recluster_cached(self):
        if not self._records:
            return
        self._stop_worker()
        self.Error.clear()
        self._set_recalculating()
        self.progressBarInit()
        self.worker = ReclusterWorker(
            self._records,
            method=self.similarity_method,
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
            use_simhash_prefilter=self.shingle_simhash_prefilter,
        )
        self.worker.progress.connect(self.progressBarSet)
        self.worker.finished.connect(self._on_worker_finished)
        self.worker.error.connect(self._on_worker_error)
        self.worker.start()

    def on_dist_slider_changed(self, value):
        self.max_dist = int(value)
        self._set_custom_preset()
        self._update_threshold_labels()
        mark_workflow_unsaved(self)
        self._needs_recluster = True
        self._set_apply_pending()

    def on_jaccard_slider_changed(self, value):
        self.jaccard_threshold = int(value) / 100.0
        self._set_custom_preset()
        self._update_threshold_labels()
        mark_workflow_unsaved(self)
        self._needs_recluster = True
        self._set_apply_pending()

    def on_containment_slider_changed(self, value):
        self.containment_threshold = int(value) / 100.0
        self._set_custom_preset()
        self._update_threshold_labels()
        mark_workflow_unsaved(self)
        self._needs_recluster = True
        self._set_apply_pending()

    def on_tfidf_slider_changed(self, value):
        self.tfidf_threshold = int(value) / 100.0
        self._set_custom_preset()
        self._update_threshold_labels()
        mark_workflow_unsaved(self)
        self._needs_recluster = True
        self._set_apply_pending()

    def on_embedding_slider_changed(self, value):
        self.embedding_threshold = int(value) / 100.0
        self._set_custom_preset()
        self._update_threshold_labels()
        mark_workflow_unsaved(self)
        self._needs_recluster = True
        self._set_apply_pending()

    def on_recluster_param_changed(self):
        mark_workflow_unsaved(self)
        self._needs_recluster = True
        self._set_apply_pending()

    def on_canonical_mode_changed(self):
        mode = self.combo_canonical.currentData()
        if mode:
            self.canonical_mode = mode
        mark_workflow_unsaved(self)
        self._needs_recluster = True
        self._set_apply_pending()

    def on_recompute_param_changed(self):
        self._update_unprocessed_warning()
        mark_workflow_unsaved(self)
        self._needs_recompute = True
        self._set_apply_pending()

    def on_fields_changed(self, selected):
        self.selected_fields = list(selected)
        mark_workflow_unsaved(self)
        self._needs_recompute = True
        self._set_apply_pending()

    def expand_all_folders(self):
        self.folder_tree.expandAll()

    def collapse_all_folders(self):
        self.folder_tree.collapseAll()

    def on_header_clicked(self, col):
        handle_header_click(self, col)

    def _render_folders(self):
        render_folders(self)

    def _emit_outputs(self):
        emit_outputs(self)

    def on_tree_selection_changed(self):
        emit_selected_corpus(self)

    def on_tree_item_clicked(self, item, _col):
        open_item_in_drawer(self, item)

    def send_report(self):
        self.report_items("Article Similarity (128-bit SimHash)", [
            ("Articles", len(self._records)),
            ("Folders", len(self._clusters)),
            ("Canonical Articles", len(self._canonical_indices)),
            ("Max Bit Distance", f"{self.max_dist} / 128"),
            ("Min Folder Size", self.min_cluster_size),
            ("Lead Words", self.lead_words),
        ])
        if self._clusters:
            rows_html = []
            for cl in self._clusters[:30]:
                can = cl["canonical"]
                rows_html.append(
                    f"<tr><td>{cl['cluster_id']}</td><td>{cl['count']}</td>"
                    f"<td>{can.get('date_str', '')}</td><td>{can.get('source', '')}</td>"
                    f"<td>{can.get('title', '')}</td></tr>"
                )
            self.report_raw(
                "<table><thead><tr><th>Cluster</th><th>Count</th><th>Oldest Date</th>"
                "<th>Source</th><th>Canonical Title</th></tr></thead>"
                f"<tbody>{''.join(rows_html)}</tbody></table>"
            )
