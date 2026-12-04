from AnyQt.QtCore import Qt

from Orange.data import Table, StringVariable
from Orange.widgets.settings import Setting
from Orange.widgets.widget import OWWidget, Input, Output, Msg

try:
    from orangecontrib.text.corpus import Corpus
except ImportError:
    Corpus = Table

from Addons.Czech_journals.utils.corpus import detect_corpus_attributes
from Addons.Czech_journals.utils.funcs import mark_workflow_unsaved
from .article_similarity.simhash import cluster_articles
from .article_similarity.workers import SimHashWorker
from .article_similarity.ui_builder import build_article_similarity_ui
from .article_similarity.controller import (
    handle_header_click,
    render_folders,
    emit_outputs,
    emit_selected_corpus,
    open_item_in_drawer,
)


class OWArticleSimilarity(OWWidget):
    name = "Article Similarity"
    help = "widgets/article_similarity"
    description = "Group near-duplicate and syndicated articles using 128-bit SimHash and inspect canonical folders."
    icon = "icons/article_similarity.svg"
    priority = 66
    category = "Czech Journals"

    want_main_area = False
    resizing_enabled = True

    max_dist = Setting(6, schema_only=True)
    min_cluster_size = Setting(2, schema_only=True)
    lead_words = Setting(180, schema_only=True)
    selected_fields = Setting([], schema_only=True)
    cross_source_only = Setting(False, schema_only=True)
    omit_same_authors = Setting(False, schema_only=True)
    unique_co_authors = Setting(False, schema_only=True)

    class Inputs:
        data = Input("Corpus", Corpus) if Corpus else None

    class Outputs:
        selected_corpus = Output("Selected Corpus", Corpus, default=True) if Corpus else None
        deduplicated_corpus = Output("Deduplicated Corpus", Corpus) if Corpus else None
        clusters_table = Output("Clusters Table", Table)

    class Error(OWWidget.Error):
        processing_error = Msg("Similarity computation failed: {}")

    class Warning(OWWidget.Warning):
        no_text = Msg("Input Corpus lacks title/body text columns.")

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

        build_article_similarity_ui(self)
        self._update_dist_label()

    def _stop_worker(self):
        if self.worker is not None:
            if self.worker.isRunning():
                self.worker.stop()
                self.worker.wait(1000)
            self.worker = None

    def onDeleteWidget(self):
        self._stop_worker()
        super().onDeleteWidget()

    def _update_dist_label(self):
        pct = ((128 - self.max_dist) / 128.0) * 100.0
        self.lbl_dist.setText(f"Max Bit Distance: {self.max_dist} / 128 ({pct:.1f}% match)")

    @Inputs.data
    def set_data(self, data):
        self._stop_worker()
        self.Error.clear()
        self.Warning.clear()
        self.corpus = data
        self._records = []
        self._clusters = []
        self._canonical_indices = []
        self._cluster_meta = {}
        self.drawer.hide()

        if self.corpus is None or len(self.corpus) == 0:
            self.fields_dropdown.blockSignals(True)
            self.fields_dropdown.set_options([], [])
            self.fields_dropdown.blockSignals(False)
            self.folder_tree.clear()
            self._clear_outputs()
            return

        self._attr_vars = detect_corpus_attributes(self.corpus)
        all_vars = list(self.corpus.domain.metas) + list(self.corpus.domain.attributes)
        text_cols = [v.name for v in all_vars if isinstance(v, StringVariable)]
        if not text_cols:
            text_cols = [v.name for v in all_vars]

        active_fields = [f for f in self.selected_fields if f in text_cols]
        if not active_fields:
            defaults = []
            for key in ("title", "body"):
                var = self._attr_vars.get(key)
                if var is not None and var.name in text_cols and var.name not in defaults:
                    defaults.append(var.name)
            active_fields = defaults if defaults else (text_cols[:1] if text_cols else [])

        self.selected_fields = active_fields
        self.fields_dropdown.blockSignals(True)
        self.fields_dropdown.set_options(text_cols, active_fields)
        self.fields_dropdown.blockSignals(False)

        if not text_cols:
            self.Warning.no_text()

        self._start_worker()

    def _clear_outputs(self):
        if self.Outputs.selected_corpus:
            self.Outputs.selected_corpus.send(None)
        if self.Outputs.deduplicated_corpus:
            self.Outputs.deduplicated_corpus.send(None)
        self.Outputs.clusters_table.send(None)

    def _start_worker(self):
        if self.corpus is None or len(self.corpus) == 0:
            return
        self._stop_worker()
        self.Error.clear()
        self.progressBarInit()

        self.worker = SimHashWorker(
            self.corpus,
            selected_fields=self.selected_fields,
            max_dist=self.max_dist,
            min_cluster_size=self.min_cluster_size,
            lead_words=self.lead_words,
            cross_source_only=self.cross_source_only,
            omit_same_authors=self.omit_same_authors,
            unique_co_authors=self.unique_co_authors,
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
        self._render_folders()
        self._emit_outputs()

    def _on_worker_error(self, err_msg):
        self.progressBarFinished()
        self.Error.processing_error(err_msg)

    def _recluster_cached(self):
        if not self._records:
            return
        clusters, _, canonical_indices, cluster_meta = cluster_articles(
            self._records,
            max_dist=self.max_dist,
            min_cluster_size=self.min_cluster_size,
            cross_source_only=self.cross_source_only,
            omit_same_authors=self.omit_same_authors,
            unique_co_authors=self.unique_co_authors,
        )
        self._clusters = clusters
        self._canonical_indices = canonical_indices
        self._cluster_meta = cluster_meta
        self._render_folders()
        self._emit_outputs()

    def on_dist_slider_changed(self, value):
        self.max_dist = int(value)
        self._update_dist_label()
        mark_workflow_unsaved(self)
        self._recluster_cached()

    def on_recluster_param_changed(self):
        mark_workflow_unsaved(self)
        self._recluster_cached()

    def on_recompute_param_changed(self):
        mark_workflow_unsaved(self)
        self._start_worker()

    def on_fields_changed(self, selected):
        self.selected_fields = list(selected)
        mark_workflow_unsaved(self)
        self._start_worker()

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
