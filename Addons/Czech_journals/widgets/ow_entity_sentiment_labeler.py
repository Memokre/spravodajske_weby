import os
import sys

from AnyQt.QtWidgets import QMessageBox, QTableWidgetItem
from Orange.widgets.widget import Input, Output, Msg
from Orange.widgets.settings import Setting
from Orange.data import Table

from Addons.Czech_journals.utils.signals import Corpus

from Addons.Czech_journals.widgets.core_ui import CzechJournalsTwoColumnWidget
from Addons.Czech_journals.widgets.entity_sentiment.main_panel import setup_entity_sentiment_ui
from Addons.Czech_journals.widgets.entity_sentiment.workers import EntitySentimentWorker
from Addons.Czech_journals.widgets.entity_sentiment.data_processor import extract_entity_list
from Addons.Czech_journals.widgets.sentiment.workers import SentimentDownloadWorker
from Addons.Czech_journals.utils.models import is_sentiment_model_available
from Addons.Czech_journals.widgets.common.download_worker import update_download_progress
from Addons.Czech_journals.widgets.common.style import P, make_dot_icon


class OWEntitySentimentLabeler(CzechJournalsTwoColumnWidget):
    name = "Entity Sentiment Labeler"
    help = "widgets/entity_sentiment_labeler"
    description = "Extracts target-dependent sentiment polarity for named entities using syntax-guided clausal ABSA or local context windows."
    icon = "icons/entity_sentiment_labeler.svg"
    priority = 36
    category = "Czech Journals"

    resizing_enabled = True
    default_width = 1080
    default_height = 640

    min_freq = Setting(1, schema_only=True)
    analysis_mode_idx = Setting(0, schema_only=True)
    mentions_format_idx = Setting(0, schema_only=True)
    window_radius = Setting(0, schema_only=True)
    is_multi = Setting(True, schema_only=True)
    num_threads = Setting(4, schema_only=True)
    target_col_name = Setting("Auto-detect", schema_only=True)
    text_col_name = Setting("Auto-detect", schema_only=True)
    track_roles = Setting(True, schema_only=True)
    track_anaphora = Setting(True, schema_only=True)
    selected_entity_names = Setting([], schema_only=True)

    class Warning(CzechJournalsTwoColumnWidget.Warning):
        no_entities = Msg("Input lacks NER metadata or Entities Table. Add an NER Labeler widget or connect an Entities Table before this step.")

    corpus_requirements = {"text": "required", "text_state": "raw"}

    class Inputs:
        corpus = Input("Corpus", Corpus)
        entities_table = Input("Named Entities (Table)", Table, replaces=["Entities Table"])

    class Outputs:
        corpus = Output("Corpus", Corpus, default=True)
        entity_sentiment_data = Output("Entity Sentiment (Table)", Table)
        mentions_data = Output("Mentions (Table)", Table)

    def __init__(self):
        super().__init__()
        self.corpus = None
        self.entities_table = None
        self.worker = None
        self.downloader = None
        self._aggregated_rows = []
        self._mention_rows = []

        setup_entity_sentiment_ui(self)
        self._update_method_visibility()
        self.check_models_status()
        self.toggle_multithread()

    def _clear_outputs(self):
        self.Outputs.entity_sentiment_data.send(None)
        self.Outputs.mentions_data.send(None)
        self.Outputs.corpus.send(None)

    def _has_ner_metadata(self):
        if self.corpus is None or self.corpus.domain is None:
            return False
        from Addons.Czech_journals.utils.corpus_checks import corpus_capabilities
        ner_cap = corpus_capabilities(self.corpus).get("features", {}).get("ner")
        return ner_cap is not None and ner_cap.status in ("present", "partial")

    def _stop_running_worker(self):
        self._run_gen = getattr(self, "_run_gen", 0) + 1
        if self.worker is not None and self.worker.isRunning():
            self.worker.stop()
            if not self.worker.wait(500):
                self.worker.terminate()
                self.worker.wait(500)
            self.progressBarFinished()
        self.worker = None

    @Inputs.corpus
    def set_corpus(self, corpus):
        self._stop_running_worker()
        self.corpus = corpus
        self.Warning.no_entities.clear()
        self.Error.worker_failed.clear()
        self.update_entity_source_ui()
        self.check_models_status()
        if not self.validate_corpus():
            self._set_applied()
            return
        has_table = self.entities_table is not None and len(self.entities_table) > 0
        has_ner = self._has_ner_metadata()
        if not has_table and not has_ner:
            self.Error.missing_upstream("Input lacks NER metadata or Entities Table. Add an NER Labeler widget or connect an Entities Table.")
            self._clear_outputs()
            self._set_applied()
            return
        if self.check_models_status():
            self.commit()
        else:
            self.on_settings_changed()

    @Inputs.entities_table
    def set_entities_table(self, table):
        self.entities_table = table
        self.Warning.no_entities.clear()
        self.update_entity_source_ui()
        self.check_models_status()
        if self.corpus is not None and len(self.corpus) > 0:
            has_table = self.entities_table is not None and len(self.entities_table) > 0
            has_ner = self._has_ner_metadata()
            if not has_table and not has_ner:
                self.Warning.no_entities()
                self._clear_outputs()
                self._set_applied()
                return
            if has_table and self.check_models_status():
                self.commit()

    def _set_apply_pending(self):
        if hasattr(self, "apply_btn"):
            self.set_action_pending(self.apply_btn, "ANALYZE ENTITY SENTIMENT", font_size=12)

    def _set_applied(self):
        if hasattr(self, "apply_btn"):
            self.set_action_applied(self.apply_btn, "Applied", font_size=12)

    def _set_analyzing(self):
        if hasattr(self, "apply_btn"):
            self.set_action_applied(self.apply_btn, "ANALYZING...", font_size=12)

    def toggle_multithread(self):
        if hasattr(self, "spin_threads"):
            self.spin_threads.setEnabled(self.is_multi)

    def on_text_col_changed(self):
        self.on_settings_changed()

    def on_target_col_changed(self):
        self.update_entity_source_ui()
        self.on_settings_changed()

    def _get_selected_method(self):
        if self.analysis_mode_idx == 1:
            return "lexicon"
        if self.analysis_mode_idx == 2:
            return "hybrid"
        return "robeczech"

    def _update_method_visibility(self):
        method = self._get_selected_method()
        is_lex = method == "lexicon"
        if hasattr(self, "box_syntax_options"):
            self.box_syntax_options.setVisible(not is_lex)
        if hasattr(self, "box_performance"):
            self.box_performance.setVisible(not is_lex)
        if hasattr(self, "chk_disagree_only"):
            self.chk_disagree_only.setVisible(method == "hybrid")
        if hasattr(self, "box_model_status"):
            self.box_model_status.setVisible((not is_lex) and (not is_sentiment_model_available("robeczech")))
        if hasattr(self, "tbl_mention_evidence"):
            self.tbl_mention_evidence.setColumnHidden(2, method == "lexicon")
            self.tbl_mention_evidence.setColumnHidden(3, method == "robeczech")
            self.tbl_mention_evidence.setColumnHidden(4, method != "hybrid")
            self.tbl_mention_evidence.setColumnHidden(5, method == "robeczech")

    def on_method_changed(self):
        self._update_method_visibility()
        self.check_models_status()
        self.on_settings_changed()

    def get_current_settings(self):
        return {
            "text_col": self.text_col_name,
            "target_col": self.target_col_name,
            "mentions_format_idx": self.mentions_format_idx,
            "analysis_mode_idx": self.analysis_mode_idx,
            "track_roles": self.track_roles,
            "track_anaphora": self.track_anaphora,
            "min_freq": int(self.min_freq),
            "window_radius": int(self.window_radius),
        }

    def on_settings_changed(self):
        models_ok = self.check_models_status()
        if not hasattr(self, "apply_btn"):
            return
        if self.corpus is not None and len(self.corpus) > 0 and models_ok:
            current_settings = self.get_current_settings()
            if not hasattr(self, "_last_applied_settings") or self._last_applied_settings != current_settings:
                self._set_apply_pending()
            else:
                self._set_applied()
        else:
            self._set_applied()

    def update_entity_source_ui(self):
        if not hasattr(self, "cb_target_col"):
            return

        self.cb_target_col.blockSignals(True)
        self.cb_target_col.clear()

        if self.entities_table is not None and len(self.entities_table) > 0:
            dom = self.entities_table.domain
            all_cols = [v.name for v in list(dom.metas) + list(dom.attributes)]
            items = ["Auto-detect"] + all_cols
            self.cb_target_col.addItems(items)
            self.cb_target_col.setEnabled(True)

            idx = self.cb_target_col.findText(self.target_col_name)
            if idx >= 0:
                self.cb_target_col.setCurrentIndex(idx)
            else:
                self.cb_target_col.setCurrentIndex(0)
                self.target_col_name = "Auto-detect"

            extracted = extract_entity_list(
                self.corpus,
                entities_table=self.entities_table,
                target_col=self.target_col_name
            )
            count = len(extracted)
            col_info = f"column: {self.target_col_name}" if self.target_col_name != "Auto-detect" else "auto-detected"
            self.lbl_entity_stats.setText(f"Loaded {count} unique target entities ({col_info}).")
            self.lbl_entity_stats.setStyleSheet(f"color: {P.GREEN_700}; font-size: 10px; font-weight: 500; margin-top: 2px; margin-bottom: 4px;")
        elif self.corpus is not None and len(self.corpus) > 0:
            self.cb_target_col.addItem("(From Corpus NER)")
            self.cb_target_col.setCurrentIndex(0)
            self.cb_target_col.setEnabled(False)

            extracted = extract_entity_list(self.corpus, min_freq=self.min_freq)
            count = len(extracted)
            self.lbl_entity_stats.setText(f"Found {count} entities in corpus NER (freq >= {self.min_freq}).")
            self.lbl_entity_stats.setStyleSheet(f"color: {P.INDIGO_800}; font-size: 10px; font-weight: 500; margin-top: 2px; margin-bottom: 4px;")
        if hasattr(self, "cb_text_col"):
            self.cb_text_col.blockSignals(True)
            self.cb_text_col.clear()
            if self.corpus is not None and len(self.corpus) > 0:
                dom = self.corpus.domain
                text_candidates = ["Auto-detect"]
                for v in list(dom.metas) + list(dom.attributes):
                    if v.is_string or getattr(v, "is_primitive", False) is False:
                        if v.name not in text_candidates:
                            text_candidates.append(v.name)
                if hasattr(self.corpus, "text_features") and self.corpus.text_features:
                    for tf in self.corpus.text_features:
                        if tf.name not in text_candidates:
                            text_candidates.append(tf.name)
                self.cb_text_col.addItems(text_candidates)
                self.cb_text_col.setEnabled(True)
                idx = self.cb_text_col.findText(self.text_col_name)
                if idx >= 0:
                    self.cb_text_col.setCurrentIndex(idx)
                else:
                    self.cb_text_col.setCurrentIndex(0)
                    self.text_col_name = "Auto-detect"
            else:
                self.cb_text_col.addItem("(No Corpus)")
                self.cb_text_col.setCurrentIndex(0)
                self.cb_text_col.setEnabled(False)
            self.cb_text_col.blockSignals(False)

        self.cb_target_col.blockSignals(False)

    def check_models_status(self):
        is_ready = is_sentiment_model_available("robeczech")
        if hasattr(self, "cb_method"):
            dot_bert = make_dot_icon(P.EMERALD_500 if is_ready else P.ACCENT)
            self.cb_method.setItemIcon(0, dot_bert)
            self.cb_method.setItemIcon(1, make_dot_icon(P.EMERALD_500))
            self.cb_method.setItemIcon(2, dot_bert)

        method = self._get_selected_method()
        if method == "lexicon":
            if hasattr(self, "box_model_status"):
                self.box_model_status.setVisible(False)
            if hasattr(self, "apply_btn") and self.corpus is not None:
                self.apply_btn.setEnabled(True)
            return True

        if not is_ready:
            if hasattr(self, "box_model_status"):
                self.box_model_status.setVisible(True)
            if hasattr(self, "status_lbl"):
                self.status_lbl.setText("Missing model: RobeCzech Sentiment")
                self.status_lbl.setStyleSheet(f"color: {P.DANGER}; font-weight: bold;")
            if hasattr(self, "download_btn"):
                self.download_btn.setVisible(True)
                self.download_btn.setEnabled(True)
            if hasattr(self, "apply_btn"):
                self.apply_btn.setEnabled(False)
            return False

        if hasattr(self, "box_model_status"):
            self.box_model_status.setVisible(False)
        if hasattr(self, "download_btn"):
            self.download_btn.setVisible(False)
        return True

    def start_manual_download(self):
        self.download_btn.setEnabled(False)
        self.download_progress.setVisible(True)
        self.download_progress.setValue(0)
        self.log_activity("Downloading RobeCzech model...")

        self.downloader = SentimentDownloadWorker("robeczech")
        self.downloader.progress.connect(
            lambda v, bar=self.download_progress: update_download_progress(bar, v)
        )
        self.downloader.log_msg.connect(self.log_activity)
        self.downloader.finished.connect(self.on_download_finished)
        self.downloader.start()

    def on_download_finished(self, model_key, success):
        self.download_progress.setVisible(False)
        if success:
            self.Error.processing_error.clear()
            self.log_activity("RobeCzech model downloaded successfully!")
            self.check_models_status()
        else:
            self.log_activity(f"Failed to download {model_key} model.")
            self.download_btn.setEnabled(True)
            self.Error.processing_error(f"Could not download model {model_key}.")

    def commit(self):
        if not self.validate_corpus():
            return
        has_table = self.entities_table is not None and len(self.entities_table) > 0
        if not has_table and not self._has_ner_metadata():
            self.Error.missing_upstream("Input lacks NER metadata or Entities Table. Add an NER Labeler widget or connect an Entities Table.")
            self._clear_outputs()
            return
        self.Warning.no_entities.clear()
        self.Warning.processing_warning.clear()
        self.Error.processing_error.clear()

        self._stop_running_worker()
        gen = self._run_gen

        self._last_applied_settings = self.get_current_settings()
        self._set_analyzing()
        self.progressBarInit()
        self.log_activity("Starting Entity Sentiment Analysis...")

        threads_count = self.num_threads if self.is_multi else 1
        mentions_fmt = "per_article" if self.mentions_format_idx == 1 else "per_sentence"
        method = self._get_selected_method()

        self.worker = EntitySentimentWorker(
            corpus=self.corpus,
            entities_table=self.entities_table,
            selected_entity_names=self.selected_entity_names,
            min_freq=self.min_freq,
            use_syntax=True,
            window_size=int(self.window_radius),
            macro_average=True,
            num_threads=threads_count,
            target_col=self.target_col_name,
            text_col=self.text_col_name,
            mentions_format=mentions_fmt,
            track_roles=self.track_roles,
            track_anaphora=self.track_anaphora,
            method=method
        )
        self.worker.progress.connect(lambda v, g=gen: self.set_inference_progress(v) if not getattr(self, "_is_deleted", False) and g == self._run_gen else None)
        self.worker.log_msg.connect(self.log_activity)
        self.worker.finished.connect(lambda et, mt, ec, agg, mnts, g=gen: self.on_worker_finished(et, mt, ec, agg, mnts, g))
        self.worker.error.connect(lambda msg, g=gen: self.on_worker_error(msg, g))
        self.worker.start()

    def set_inference_progress(self, val):
        self.progressBarSet(val)

    def refresh_evidence_tables(self):
        if hasattr(self, "tbl_entity_summary"):
            tbl = self.tbl_entity_summary
            tbl.setSortingEnabled(False)
            tbl.setRowCount(len(self._aggregated_rows))
            for r_idx, row in enumerate(self._aggregated_rows):
                vals = [
                    str(row.get("entity", "")),
                    str(row.get("type", "")),
                    str(row.get("mentions", 0)),
                    str(row.get("articles", 0)),
                    f"{row.get('pos_share', 0.0) * 100:.1f}",
                    f"{row.get('neu_share', 0.0) * 100:.1f}",
                    f"{row.get('neg_share', 0.0) * 100:.1f}",
                    f"{row.get('subjective_rate', 0.0) * 100:.1f}",
                    f"{row.get('dispersion', 0.0):.2f}",
                    f"{row.get('avg_polarity', 0.0):+.3f}",
                    f"{row.get('shrunk_net', 0.0):+.3f}",
                    str(row.get("primary_role", "MENTION")),
                ]
                for c_idx, txt in enumerate(vals):
                    tbl.setItem(r_idx, c_idx, QTableWidgetItem(txt))
            tbl.setSortingEnabled(True)

        if hasattr(self, "tbl_mention_evidence"):
            q = self.txt_mention_filter.text().strip().lower() if hasattr(self, "txt_mention_filter") else ""
            dis_only = bool(self.chk_disagree_only.isChecked()) if hasattr(self, "chk_disagree_only") else False
            filtered = []
            for m in self._mention_rows:
                if dis_only and not m.get("disagreement"):
                    continue
                if q:
                    hay = f"{m.get('entity', '')} {m.get('clause', '')} {m.get('lex_evidence', '')}".lower()
                    if q not in hay:
                        continue
                filtered.append(m)
            mtbl = self.tbl_mention_evidence
            mtbl.setRowCount(min(len(filtered), 500))
            for r_idx, m in enumerate(filtered[:500]):
                rob_txt = f"{m.get('polarity_label', '')} ({m.get('polarity_score', 0.0):+.2f})"
                lex_lbl = m.get("lex_label", "")
                lex_txt = f"{lex_lbl} ({m.get('lex_score', 0.0):+.2f})" if lex_lbl else "-"
                vals = [
                    str(m.get("entity", "")),
                    str(m.get("role", "MENTION")),
                    rob_txt,
                    lex_txt,
                    "YES" if m.get("disagreement") else "",
                    str(m.get("lex_evidence", "")),
                    str(m.get("clause", ""))[:220],
                ]
                for c_idx, txt in enumerate(vals):
                    mtbl.setItem(r_idx, c_idx, QTableWidgetItem(txt))
        self._update_method_visibility()

    def on_worker_finished(self, ent_table, ment_table, enriched_corpus, aggregated=None, mentions=None, gen=None):
        if getattr(self, "_is_deleted", False) or (gen is not None and gen != self._run_gen):
            return
        self.progressBarFinished()
        self._set_applied()
        self._aggregated_rows = list(aggregated or [])
        self._mention_rows = list(mentions or [])
        self.refresh_evidence_tables()

        if ent_table is not None:
            ment_cnt = len(ment_table) if ment_table is not None else 0
            self.log_activity(f"Analysis complete: {len(ent_table)} entities, {ment_cnt} mentions.")
            self.Outputs.entity_sentiment_data.send(ent_table)
            self.Outputs.mentions_data.send(ment_table)
            self.Outputs.corpus.send(enriched_corpus)
        else:
            self.log_activity("Analysis produced no output.")
            self.Outputs.entity_sentiment_data.send(None)
            self.Outputs.mentions_data.send(None)
            self.Outputs.corpus.send(None)

    def on_worker_error(self, message, gen=None):
        if getattr(self, "_is_deleted", False) or (gen is not None and gen != self._run_gen):
            return
        self.progressBarFinished()
        self._set_apply_pending()
        self.log_activity(f"[C-15] ERROR: {message}")
        self._clear_outputs()
        self.Error.worker_failed(f"Entity sentiment error: {message}")
