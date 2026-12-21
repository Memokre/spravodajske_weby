import math
from AnyQt.QtCore import Qt

from Orange.data import Table, StringVariable
from Orange.widgets.settings import Setting
from Orange.widgets.widget import OWWidget, Input, Output, Msg

from Addons.Czech_journals.utils.signals import Corpus

from Addons.Czech_journals.widgets.core_ui import CzechJournalsWidgetBase
from Addons.Czech_journals.widgets.common.download_worker import update_download_progress
from Addons.Czech_journals.widgets.common.style import P, make_dot_icon
from Addons.Czech_journals.utils.corpus import detect_corpus_attributes
from Addons.Czech_journals.utils.funcs import mark_workflow_unsaved
from .dynamic_themes.ui_builder import build_dynamic_themes_ui
from .dynamic_themes.controller import (
    handle_header_click,
    render_themes,
    emit_outputs,
    emit_selected_corpus,
    open_item_in_drawer,
)


_NEWS_PRESETS = {
    "DAILY NEWS": {
        "cluster_threshold": 0.40,
        "novelty_threshold": 0.90,
        "ner_weight": 0.45,
        "baseline_match_similarity": 0.30,
        "min_articles": 2,
        "min_sources": 2,
        "half_life_days": 2,
    },
    "ONGOING THEMES": {
        "cluster_threshold": 0.26,
        "novelty_threshold": 0.82,
        "ner_weight": 0.25,
        "baseline_match_similarity": 0.22,
        "min_articles": 3,
        "min_sources": 2,
        "half_life_days": 5,
    },
    "SPARSE THEMES": {
        "cluster_threshold": 0.35,
        "novelty_threshold": 0.88,
        "ner_weight": 0.40,
        "baseline_match_similarity": 0.26,
        "min_articles": 2,
        "min_sources": 1,
        "half_life_days": 3,
    },
}

_METHOD_PRESETS = {
    ("DAILY NEWS", "nmf"): {"nmf_topics": 35, "nmf_min_weight": 0.24},
    ("ONGOING THEMES", "nmf"): {"nmf_topics": 18, "nmf_min_weight": 0.26},
    ("SPARSE THEMES", "nmf"): {"nmf_topics": 25, "nmf_min_weight": 0.22},
    ("DAILY NEWS", "bertopic"): {"hdbscan_min_cluster": 4, "umap_neighbors": 10},
    ("ONGOING THEMES", "bertopic"): {"hdbscan_min_cluster": 8, "umap_neighbors": 20},
    ("SPARSE THEMES", "bertopic"): {"hdbscan_min_cluster": 3, "umap_neighbors": 8},
}


class OWDynamicThemes(CzechJournalsWidgetBase):
    name = "Dynamic Themes"
    help = "widgets/dynamic_themes"
    description = "Detect emerging and ongoing themes in target articles via TF-IDF clustering and contrastive novelty scoring."
    icon = "icons/dynamic_themes.svg"
    priority = 72
    category = "Czech Journals"

    want_main_area = False
    resizing_enabled = True

    theme_method = Setting("tfcluster", schema_only=True)
    preset_name = Setting("DAILY NEWS", schema_only=True)
    selected_fields = Setting([], schema_only=True)
    dedup_col = Setting("url", schema_only=True)
    source_col = Setting("source", schema_only=True)
    exclude_target_from_baseline = Setting(True, schema_only=True)
    append_baseline_related = Setting(False, schema_only=True)
    append_baseline_statuses = Setting(["ongoing", "resurfacing", "decaying"], schema_only=True)
    cluster_threshold = Setting(0.40, schema_only=True)
    nmf_topics = Setting(25, schema_only=True)
    nmf_min_weight = Setting(0.24, schema_only=True)
    hdbscan_min_cluster = Setting(5, schema_only=True)
    umap_neighbors = Setting(15, schema_only=True)
    cache_embeddings = Setting(True, schema_only=True)
    detect_bursts = Setting(True, schema_only=True)
    burst_s = Setting(2.0, schema_only=True)
    burst_gamma = Setting(1.0, schema_only=True)
    novelty_threshold = Setting(0.90, schema_only=True)
    min_articles = Setting(2, schema_only=True)
    min_sources = Setting(2, schema_only=True)
    min_term_df = Setting(2, schema_only=True)
    detect_passed = Setting(True, schema_only=True)
    ner_weight = Setting(0.45, schema_only=True)
    baseline_match_similarity = Setting(0.30, schema_only=True)
    half_life_days = Setting(2, schema_only=True)
    partial_thresh = Setting(0.18, schema_only=True)

    class Inputs:
        target_corpus = Input("Target Corpus", Corpus, default=True) if Corpus else None
        baseline_corpus = Input("Baseline Corpus", Corpus) if Corpus else None

    class Outputs:
        classified_target = Output("Classified Target (Corpus)", Corpus, default=True, replaces=["Classified Target"]) if Corpus else None
        themes_summary = Output("Themes Summary", Table)
        theme_timeline = Output("Theme Timeline", Table)
        selected_corpus = Output("Selected Corpus", Corpus) if Corpus else None

    class Error(CzechJournalsWidgetBase.Error):
        processing_error = Msg("Dynamic themes computation failed: {}")

    class Warning(CzechJournalsWidgetBase.Warning):
        no_baseline = Msg("No Baseline Corpus connected: novelty scores are unavailable.")
        missing_bertopic_model = Msg("BERTopic model not downloaded. Click 'Download MiniLM-L12-v2' in the sidebar.")

    corpus_requirements = {
        "text": "required",
        "ner": "recommended",
        "source": "recommended",
        "date": "recommended",
        "text_state": "cleaned",
    }

    def __init__(self):
        super().__init__()
        self.target_corpus = None
        self.baseline_corpus = None
        self.worker = None
        self.download_worker = None
        self._themes = []
        self._assignments = {}
        self._baseline_assignments = {}
        self._target_meta = []
        self._timeline_rows = []
        self._attr_vars = {}
        self._baseline_attr_vars = {}
        self._baseline_cache = None
        self._baseline_cache_sig = None
        self._sort_col = 2
        self._sort_order = Qt.DescendingOrder

        build_dynamic_themes_ui(self)
        self._sync_controls_to_state()
        self._update_method_visibility()
        self._update_bertopic_model_status()
        self._update_passed_visibility()
        self._update_bursts_visibility()
        self._update_baseline_dropdown_state()
        self._update_threshold_labels()

    def _stop_worker(self):
        self.stop_worker("worker")
        self.stop_worker("download_worker")

    def _update_threshold_labels(self):
        self.lbl_cluster_thresh.setText(f"Cluster Similarity: {self.cluster_threshold:.2f}")
        self.lbl_novelty_thresh.setText(f"Novelty Threshold: {self.novelty_threshold:.2f}")
        if hasattr(self, "lbl_ner_weight"):
            self.lbl_ner_weight.setText(f"NER Weight: {int(round(self.ner_weight * 100))}%")
        if hasattr(self, "lbl_baseline_sim"):
            self.lbl_baseline_sim.setText(f"Baseline Match Similarity: {self.baseline_match_similarity:.2f}")
        if hasattr(self, "lbl_nmf_topics"):
            self.lbl_nmf_topics.setText(f"NMF Topics (K): {int(self.nmf_topics)}")
        if hasattr(self, "lbl_nmf_min_weight"):
            self.lbl_nmf_min_weight.setText(f"NMF Min Weight: {self.nmf_min_weight:.2f}")
        if hasattr(self, "lbl_hdbscan_min"):
            self.lbl_hdbscan_min.setText(f"HDBSCAN Min Cluster: {int(self.hdbscan_min_cluster)}")
        if hasattr(self, "lbl_umap_neighbors"):
            self.lbl_umap_neighbors.setText(f"UMAP Neighbors: {int(self.umap_neighbors)}")
        if hasattr(self, "lbl_burst_s"):
            self.lbl_burst_s.setText(f"Burst Ratio (s): {self.burst_s:.1f}")
        if hasattr(self, "lbl_burst_gamma"):
            self.lbl_burst_gamma.setText(f"Burst Sensitivity (gamma): {self.burst_gamma:.1f}")

    def _clear_outputs(self):
        if self.Outputs.classified_target:
            self.Outputs.classified_target.send(None)
        self.Outputs.themes_summary.send(None)
        self.Outputs.theme_timeline.send(None)
        if self.Outputs.selected_corpus:
            self.Outputs.selected_corpus.send(None)

    def _populate_column_controls(self):
        if self.target_corpus is None or len(self.target_corpus) == 0:
            self.fields_dropdown.blockSignals(True)
            self.fields_dropdown.set_options([], [])
            self.fields_dropdown.blockSignals(False)
            self.combo_dedup.blockSignals(True)
            self.combo_dedup.clear()
            self.combo_dedup.blockSignals(False)
            self.combo_source.blockSignals(True)
            self.combo_source.clear()
            self.combo_source.blockSignals(False)
            return

        self._attr_vars = detect_corpus_attributes(self.target_corpus)
        all_vars = list(self.target_corpus.domain.metas) + list(self.target_corpus.domain.attributes)
        all_names = [v.name for v in all_vars]
        text_cols = [v.name for v in all_vars if isinstance(v, StringVariable)]
        if not text_cols:
            text_cols = list(all_names)

        active_fields = [f for f in self.selected_fields if f in text_cols]
        if not active_fields:
            defaults = []
            title_var = self._attr_vars.get("title")
            if title_var is not None and title_var.name in text_cols:
                defaults.append(title_var.name)
            lower_map = {c.lower(): c for c in text_cols}
            processed_order = (
                "lemmatized",
                "lemmas",
                "cleaned_text",
                "filtered_content",
                "text",
                "content",
                "body",
                "full_content",
            )
            picked_body = None
            for cand in processed_order:
                if cand in lower_map:
                    picked_body = lower_map[cand]
                    break
            if picked_body is None and self._attr_vars.get("body") is not None:
                b_name = self._attr_vars["body"].name
                if b_name in text_cols:
                    picked_body = b_name
            if picked_body and picked_body not in defaults:
                defaults.append(picked_body)
            active_fields = defaults if defaults else (text_cols[:1] if text_cols else [])

        self.selected_fields = active_fields
        self.fields_dropdown.blockSignals(True)
        self.fields_dropdown.set_options(text_cols, active_fields)
        self.fields_dropdown.blockSignals(False)

        self.combo_dedup.blockSignals(True)
        self.combo_dedup.clear()
        self.combo_dedup.addItems(all_names)
        if self.dedup_col in all_names:
            self.combo_dedup.setCurrentText(self.dedup_col)
        elif "url" in all_names:
            self.dedup_col = "url"
            self.combo_dedup.setCurrentText("url")
        elif all_names:
            self.dedup_col = all_names[0]
            self.combo_dedup.setCurrentText(all_names[0])
        self.combo_dedup.blockSignals(False)

        source_choices = ["(None)"] + all_names
        self.combo_source.blockSignals(True)
        self.combo_source.clear()
        self.combo_source.addItems(source_choices)
        if self.source_col in all_names:
            self.combo_source.setCurrentText(self.source_col)
        elif self._attr_vars.get("source") is not None:
            self.source_col = self._attr_vars["source"].name
            self.combo_source.setCurrentText(self.source_col)
        else:
            self.source_col = ""
            self.combo_source.setCurrentText("(None)")
        self.combo_source.blockSignals(False)

    @Inputs.target_corpus
    def set_target_corpus(self, data):
        self._stop_worker()
        self.Error.clear()
        self.Warning.clear()
        self.target_corpus = data
        self._themes = []
        self._assignments = {}
        self._baseline_assignments = {}
        self._target_meta = []
        self._timeline_rows = []
        self.drawer.hide()

        self._populate_column_controls()
        if not self.validate_corpus(corpus=self.target_corpus):
            self.theme_tree.clear()
            return

        self._start_worker()

    @Inputs.baseline_corpus
    def set_baseline_corpus(self, data):
        self._stop_worker()
        self.baseline_corpus = data
        self._baseline_attr_vars = detect_corpus_attributes(data) if data is not None else {}
        self._baseline_cache = None
        self._baseline_cache_sig = None
        if self.target_corpus is not None and len(self.target_corpus) > 0:
            self._start_worker()

    def _start_worker(self):
        if not self.validate_corpus(corpus=self.target_corpus):
            return
        self._stop_worker()
        self.Error.worker_failed.clear()
        self.Warning.no_baseline.clear()
        self.Warning.state_mismatch.clear()
        self.Warning.missing_bertopic_model.clear()

        if self.theme_method == "bertopic":
            from .dynamic_themes.engine import is_bertopic_model_available
            if not is_bertopic_model_available():
                self._update_bertopic_model_status()
                self.Warning.missing_bertopic_model()
                return

        if self.baseline_corpus is None or len(self.baseline_corpus) == 0:
            self.Warning.no_baseline()
        else:
            from Addons.Czech_journals.utils.corpus_checks import corpus_capabilities
            t_role = corpus_capabilities(self.target_corpus).get("text_role")
            b_role = corpus_capabilities(self.baseline_corpus).get("text_role")
            if t_role and b_role and t_role != b_role:
                self.Warning.state_mismatch(f"Target ({t_role}) and Baseline ({b_role}) text states differ; results may be skewed.")

        sig = (
            id(self.baseline_corpus),
            len(self.baseline_corpus) if self.baseline_corpus is not None else 0,
            tuple(self.selected_fields),
            self.dedup_col,
            self.exclude_target_from_baseline,
            len(self.target_corpus),
        )
        import copy
        cache_to_use = copy.deepcopy(self._baseline_cache) if sig == self._baseline_cache_sig and self._baseline_cache is not None else None
        self._baseline_cache_sig = sig

        self.progressBarInit()
        from .dynamic_themes.workers import DynamicThemesWorker
        self.worker = DynamicThemesWorker(
            target_corpus=self.target_corpus,
            baseline_corpus=self.baseline_corpus,
            selected_fields=self.selected_fields,
            dedup_col=self.dedup_col,
            source_col="" if self.source_col == "(None)" else self.source_col,
            exclude_target=self.exclude_target_from_baseline,
            method=self.theme_method,
            cluster_threshold=self.cluster_threshold,
            novelty_threshold=self.novelty_threshold,
            min_articles=self.min_articles,
            min_sources=self.min_sources,
            min_term_df=self.min_term_df,
            detect_passed=self.detect_passed,
            ner_weight=self.ner_weight,
            half_life_days=float(self.half_life_days),
            partial_thresh=self.partial_thresh,
            baseline_counts_cache=cache_to_use,
            append_baseline_related=self.append_baseline_related,
            append_baseline_statuses=self.append_baseline_statuses,
            baseline_match_similarity=self.baseline_match_similarity,
            nmf_topics=self.nmf_topics,
            nmf_min_weight=self.nmf_min_weight,
            hdbscan_min_cluster=self.hdbscan_min_cluster,
            umap_neighbors=self.umap_neighbors,
            cache_embeddings=self.cache_embeddings,
            detect_bursts=self.detect_bursts,
            burst_s=self.burst_s,
            burst_gamma=self.burst_gamma,
        )
        self.worker.progress.connect(self.progressBarSet)
        self.worker.finished.connect(self._on_worker_finished)
        self.worker.error.connect(self._on_worker_error)
        self.worker.start()

    def _on_worker_finished(self, themes, assignments, target_meta, updated_cache, timeline_rows, baseline_assignments):
        self.progressBarFinished()
        self._themes = themes
        self._assignments = assignments
        self._baseline_assignments = baseline_assignments
        self._target_meta = target_meta
        self._timeline_rows = timeline_rows
        self._baseline_cache = updated_cache
        render_themes(self)
        emit_outputs(self)

    def _on_worker_error(self, err_msg):
        self.progressBarFinished()
        self._clear_outputs()
        self.Error.worker_failed(f"Dynamic themes computation failed: {err_msg}")

    def _sync_controls_to_state(self):
        self.slider_cluster.blockSignals(True)
        self.slider_cluster.setValue(max(10, min(75, int(round(self.cluster_threshold * 100)))))
        self.slider_cluster.blockSignals(False)

        self.slider_novelty.blockSignals(True)
        self.slider_novelty.setValue(max(50, min(98, int(round(self.novelty_threshold * 100)))))
        self.slider_novelty.blockSignals(False)

        self.slider_ner_weight.blockSignals(True)
        self.slider_ner_weight.setValue(max(0, min(50, int(round(self.ner_weight * 100)))))
        self.slider_ner_weight.blockSignals(False)

        if hasattr(self, "slider_baseline_sim"):
            self.slider_baseline_sim.blockSignals(True)
            self.slider_baseline_sim.setValue(max(10, min(60, int(round(self.baseline_match_similarity * 100)))))
            self.slider_baseline_sim.blockSignals(False)

        for slider_attr, lo, hi, val in (
            ("slider_nmf_topics", 5, 80, int(self.nmf_topics)),
            ("slider_nmf_min_weight", 5, 50, int(round(self.nmf_min_weight * 100))),
            ("slider_hdbscan_min", 2, 40, int(self.hdbscan_min_cluster)),
            ("slider_umap_neighbors", 5, 50, int(self.umap_neighbors)),
            ("slider_burst_s", 12, 35, int(round(self.burst_s * 10))),
            ("slider_burst_gamma", 3, 25, int(round(self.burst_gamma * 10))),
        ):
            sldr = getattr(self, slider_attr, None)
            if sldr is not None:
                sldr.blockSignals(True)
                sldr.setValue(max(lo, min(hi, val)))
                sldr.blockSignals(False)

        for spin_attr, val in (
            ("spin_min_articles_box", self.min_articles),
            ("spin_min_sources_box", self.min_sources),
            ("spin_fade_days_box", self.half_life_days),
        ):
            box = getattr(self, spin_attr, None)
            if box is not None:
                box.blockSignals(True)
                box.setValue(int(val))
                box.blockSignals(False)

        self._update_threshold_labels()

    def _update_method_visibility(self):
        if hasattr(self, "panel_tfcluster"):
            self.panel_tfcluster.setVisible(self.theme_method == "tfcluster")
        if hasattr(self, "panel_nmf"):
            self.panel_nmf.setVisible(self.theme_method == "nmf")
        if hasattr(self, "panel_bertopic"):
            self.panel_bertopic.setVisible(self.theme_method == "bertopic")
        if self.theme_method == "bertopic":
            self._update_bertopic_model_status()

    def _update_bertopic_model_status(self):
        if not hasattr(self, "lbl_bertopic_model_status"):
            return
        from .dynamic_themes.engine import is_bertopic_model_available
        ready = is_bertopic_model_available()
        if hasattr(self, "combo_method"):
            idx_bt = self.combo_method.findData("bertopic")
            if idx_bt >= 0:
                self.combo_method.setItemIcon(idx_bt, make_dot_icon(P.EMERALD_500 if ready else P.ACCENT))
        if ready:
            self.lbl_bertopic_model_status.setText(
                f'<span style="color: {P.EMERALD_500}; font-size: 13px;">●</span> MiniLM-L12-v2 ready locally'
            )
            self.lbl_bertopic_model_status.setVisible(False)
            self.btn_download_bertopic.setVisible(False)
            self.Warning.missing_bertopic_model.clear()
        else:
            self.lbl_bertopic_model_status.setVisible(True)
            self.lbl_bertopic_model_status.setText(
                f'<span style="color: {P.DANGER}; font-size: 13px;">●</span> MiniLM-L12-v2 not downloaded'
            )
            self.btn_download_bertopic.setVisible(True)
            self.btn_download_bertopic.setEnabled(True)

    def start_bertopic_download(self):
        if self.download_worker is not None and self.download_worker.isRunning():
            return
        self.btn_download_bertopic.setEnabled(False)
        self.bar_bertopic_download.setVisible(True)
        update_download_progress(self.bar_bertopic_download, 0)
        self.lbl_bertopic_model_status.setText(
            f'<span style="color: {P.INFO}; font-size: 13px;">●</span> Downloading MiniLM-L12-v2 from Hugging Face...'
        )
        from .dynamic_themes.workers import BertModelDownloadWorker
        self.download_worker = BertModelDownloadWorker()
        self.download_worker.progress.connect(
            lambda v, bar=self.bar_bertopic_download: update_download_progress(bar, v)
        )
        self.download_worker.finished.connect(self._on_bertopic_download_finished)
        self.download_worker.start()

    def _on_bertopic_download_finished(self, success, err_msg):
        self.bar_bertopic_download.setVisible(False)
        self.btn_download_bertopic.setEnabled(True)
        self._update_bertopic_model_status()
        if success:
            if self.target_corpus is not None and len(self.target_corpus) > 0:
                self._start_worker()
        else:
            self.Error.worker_failed(f"MiniLM-L12-v2 download failed: {err_msg}")

    def _update_bursts_visibility(self):
        if hasattr(self, "panel_bursts"):
            self.panel_bursts.setVisible(bool(self.detect_bursts))

    def _apply_preset_profile(self, preset_name):
        profile = _NEWS_PRESETS.get(preset_name)
        if profile is None:
            return False
        self.cluster_threshold = profile["cluster_threshold"]
        self.novelty_threshold = profile["novelty_threshold"]
        self.ner_weight = profile["ner_weight"]
        self.baseline_match_similarity = profile["baseline_match_similarity"]
        self.min_articles = profile["min_articles"]
        self.min_sources = profile["min_sources"]
        self.half_life_days = profile["half_life_days"]
        m_profile = _METHOD_PRESETS.get((preset_name, self.theme_method))
        if m_profile is not None:
            for k, v in m_profile.items():
                setattr(self, k, v)
        return True

    def on_method_changed(self, _index):
        new_method = self.combo_method.currentData()
        if not new_method or new_method == self.theme_method:
            return
        self.theme_method = new_method
        self._baseline_cache = None
        if self.preset_name != "CUSTOM":
            self._apply_preset_profile(self.preset_name)
        self._sync_controls_to_state()
        self._update_method_visibility()
        mark_workflow_unsaved(self)
        self._start_worker()

    def _mark_custom_preset(self):
        if self.preset_name != "CUSTOM":
            self.preset_name = "CUSTOM"
            self.combo_preset.blockSignals(True)
            self.combo_preset.setCurrentText("CUSTOM")
            self.combo_preset.blockSignals(False)

    def on_preset_changed(self, text):
        if text == self.preset_name:
            return
        self.preset_name = text
        if self._apply_preset_profile(text):
            self._sync_controls_to_state()
            mark_workflow_unsaved(self)
            self._start_worker()

    def on_fields_changed(self, selected):
        self.selected_fields = list(selected)
        self._baseline_cache = None
        mark_workflow_unsaved(self)
        self._start_worker()

    def on_dedup_col_changed(self, text):
        self.dedup_col = text
        self._baseline_cache = None
        mark_workflow_unsaved(self)
        self._start_worker()

    def on_source_col_changed(self, text):
        self.source_col = "" if text == "(None)" else text
        mark_workflow_unsaved(self)
        self._start_worker()

    def on_baseline_param_changed(self):
        self._baseline_cache = None
        mark_workflow_unsaved(self)
        self._start_worker()

    def on_cluster_slider_changed(self, val):
        self.cluster_threshold = round(val / 100.0, 2)
        self._update_threshold_labels()
        self._mark_custom_preset()
        mark_workflow_unsaved(self)
        self._start_worker()

    def on_nmf_topics_changed(self, val):
        self.nmf_topics = int(val)
        self._update_threshold_labels()
        self._mark_custom_preset()
        mark_workflow_unsaved(self)
        self._start_worker()

    def on_nmf_min_weight_changed(self, val):
        self.nmf_min_weight = round(val / 100.0, 2)
        self._update_threshold_labels()
        self._mark_custom_preset()
        mark_workflow_unsaved(self)
        self._start_worker()

    def on_hdbscan_min_changed(self, val):
        self.hdbscan_min_cluster = int(val)
        self._update_threshold_labels()
        self._mark_custom_preset()
        mark_workflow_unsaved(self)
        self._start_worker()

    def on_umap_neighbors_changed(self, val):
        self.umap_neighbors = int(val)
        self._update_threshold_labels()
        self._mark_custom_preset()
        mark_workflow_unsaved(self)
        self._start_worker()

    def on_bursts_toggled(self):
        self._update_bursts_visibility()
        mark_workflow_unsaved(self)
        self._start_worker()

    def on_burst_s_changed(self, val):
        self.burst_s = round(val / 10.0, 1)
        self._update_threshold_labels()
        mark_workflow_unsaved(self)
        self._start_worker()

    def on_burst_gamma_changed(self, val):
        self.burst_gamma = round(val / 10.0, 1)
        self._update_threshold_labels()
        mark_workflow_unsaved(self)
        self._start_worker()

    def on_novelty_slider_changed(self, val):
        self.novelty_threshold = round(val / 100.0, 2)
        self._update_threshold_labels()
        self._mark_custom_preset()
        mark_workflow_unsaved(self)
        self._start_worker()

    def on_manual_param_changed(self):
        self._mark_custom_preset()
        mark_workflow_unsaved(self)
        self._start_worker()

    def on_spin_param_changed(self, attr, val):
        setattr(self, attr, int(val))
        self._mark_custom_preset()
        mark_workflow_unsaved(self)
        self._start_worker()

    def on_recompute_param_changed(self):
        mark_workflow_unsaved(self)
        self._start_worker()

    def _update_baseline_dropdown_state(self):
        enabled = bool(self.append_baseline_related)
        if hasattr(self, "baseline_status_dropdown") and self.baseline_status_dropdown is not None:
            self.baseline_status_dropdown.setEnabled(enabled)
        if hasattr(self, "panel_baseline_sim") and self.panel_baseline_sim is not None:
            self.panel_baseline_sim.setVisible(enabled)

    def on_append_baseline_toggled(self):
        self._update_baseline_dropdown_state()
        mark_workflow_unsaved(self)
        self._start_worker()

    def on_baseline_statuses_changed(self, selected):
        self.append_baseline_statuses = list(selected)
        mark_workflow_unsaved(self)
        if self.append_baseline_related:
            self._start_worker()

    def on_ner_weight_changed(self, val):
        self.ner_weight = round(val / 100.0, 2)
        self._update_threshold_labels()
        self._mark_custom_preset()
        mark_workflow_unsaved(self)
        self._start_worker()

    def on_baseline_sim_slider_changed(self, val):
        self.baseline_match_similarity = round(val / 100.0, 2)
        self._update_threshold_labels()
        self._mark_custom_preset()
        mark_workflow_unsaved(self)
        if self.append_baseline_related:
            self._start_worker()

    def _update_passed_visibility(self):
        enabled = bool(self.detect_passed)
        if hasattr(self, "spin_fade_days_box") and self.spin_fade_days_box is not None:
            self.spin_fade_days_box.setEnabled(enabled)
        if hasattr(self, "lbl_half_life") and self.lbl_half_life is not None:
            self.lbl_half_life.setEnabled(enabled)

    def on_passed_toggled(self):
        self._update_passed_visibility()
        mark_workflow_unsaved(self)
        self._start_worker()

    def expand_all_themes(self):
        self.theme_tree.expandAll()

    def collapse_all_themes(self):
        self.theme_tree.collapseAll()

    def on_header_clicked(self, col):
        handle_header_click(self, col)

    def on_tree_selection_changed(self):
        emit_selected_corpus(self)

    def on_tree_item_clicked(self, item, _col):
        open_item_in_drawer(self, item)

    def send_report(self):
        self.report_items("Dynamic Themes (TF-IDF)", [
            ("Target Articles", len(self.target_corpus) if self.target_corpus is not None else 0),
            ("Baseline Articles", len(self.baseline_corpus) if self.baseline_corpus is not None else 0),
            ("Detected Themes", len(self._themes)),
            ("Cluster Similarity", f"{self.cluster_threshold:.2f}"),
            ("Novelty Threshold", f"{self.novelty_threshold:.2f}"),
        ])
        if self._themes:
            rows_html = []
            for th in self._themes[:30]:
                nov = th.get("novelty_score", float("nan"))
                nov_str = "-" if math.isnan(nov) else f"{nov:.2f}"
                rows_html.append(
                    f"<tr><td>{th['theme_id']}</td><td>{th['theme_label']}</td>"
                    f"<td>{th['theme_status']}</td><td>{th['article_count']}</td>"
                    f"<td>{th['unique_sources']}</td><td>{nov_str}</td></tr>"
                )
            self.report_raw(
                "<table><thead><tr><th>ID</th><th>Theme</th><th>Status</th>"
                "<th>Articles</th><th>Sources</th><th>Novelty</th></tr></thead>"
                f"<tbody>{''.join(rows_html)}</tbody></table>"
            )
