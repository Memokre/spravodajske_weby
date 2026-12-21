import os
import sys

from AnyQt.QtWidgets import QMessageBox
from Orange.widgets.widget import Input, Output
from Orange.widgets.settings import Setting
from Orange.data import Table

from Addons.Czech_journals.utils.signals import Corpus, table_to_corpus

from Addons.Czech_journals.widgets.core_ui import CzechJournalsTwoColumnWidget
from Addons.Czech_journals.widgets.sentiment.main_panel import setup_sentiment_ui
from Addons.Czech_journals.widgets.sentiment.workers import SentimentDownloadWorker, SentimentInferenceWorker
from Addons.Czech_journals.utils.models import is_sentiment_model_available
from Addons.Czech_journals.widgets.common.download_worker import update_download_progress
from Addons.Czech_journals.widgets.common.style import P, make_dot_icon

WIDGETS_DIR = os.path.dirname(os.path.abspath(__file__))


class OWCzechSentiment(CzechJournalsTwoColumnWidget):
    name = "Sentiment Labeler"
    help = "widgets/sentiment_labeler"
    description = "Analyzes article sentiment polarity and 6 emotional tones using fine-tuned transformer models."
    icon = "icons/sentiment_labeler.svg"
    priority = 34
    category = "Czech Journals"

    default_width = 1080
    default_height = 640
    width = 750
    height = 700

    sentiment_method = Setting("transformer", schema_only=True)
    ml_classifier = Setting("logreg", schema_only=True)
    analyze_polarity = Setting(True, schema_only=True)
    analyze_emotion = Setting(True, schema_only=True)
    polarity_model_idx = Setting(0, schema_only=True)
    emotion_model_idx = Setting(0, schema_only=True)
    polarity_model_key = Setting("", schema_only=True)
    emotion_model_key = Setting("", schema_only=True)
    CALIBRATION_PRESETS = {
        "STANDARD": {"temperature": 1.00, "neutral_prior_boost": 1.00, "uncertain_threshold": 0.00},
        "BALANCED NEWS": {"temperature": 1.00, "neutral_prior_boost": 0.70, "uncertain_threshold": 0.00},
        "EXPRESSIVE": {"temperature": 0.90, "neutral_prior_boost": 0.55, "uncertain_threshold": 0.00},
        "STRICT (Neutral-safe)": {"temperature": 1.20, "neutral_prior_boost": 1.25, "uncertain_threshold": 0.00},
    }

    calibration_preset = Setting("STANDARD", schema_only=True)
    temperature = Setting(1.0, schema_only=True)
    neutral_prior_boost = Setting(1.0, schema_only=True)
    uncertain_threshold = Setting(0.0, schema_only=True)
    use_subjectivity_filter = Setting(False, schema_only=True)
    subjectivity_threshold = Setting(0.15, schema_only=True)
    include_sentence_evidence = Setting(False, schema_only=True)
    is_multi = Setting(True, schema_only=True)
    num_threads = Setting(4, schema_only=True)

    class Inputs:
        corpus = Input("Corpus", Corpus) if Corpus else None

    class Outputs:
        corpus = Output("Corpus", Corpus, default=True) if Corpus else None
        sentiment_data = Output("Sentiment Data", Table)

    corpus_requirements = {"text": "required", "text_state": "raw"}

    def __init__(self):
        super().__init__()
        self.corpus = None
        self.worker = None
        self.downloader = None
        self._run_gen = 0

        self.polarity_options = [
            "RobeCzech Sentiment (3-class)",
        ]
        self.polarity_keys = [
            "robeczech",
        ]

        self.emotion_options = ["Emotion RoBERTa (6-class)"]
        self.emotion_keys = ["emotion_roberta"]

        self._sync_model_keys_and_indices()
        setup_sentiment_ui(self)
        self._update_method_visibility()

        self.toggle_multithread()
        self.check_models_status()

    def _sync_model_keys_and_indices(self):
        if self.polarity_model_key in self.polarity_keys:
            self.polarity_model_idx = self.polarity_keys.index(self.polarity_model_key)
        else:
            if not (0 <= self.polarity_model_idx < len(self.polarity_keys)):
                self.Warning.processing_warning("Saved polarity model index was out of range; reset to default.")
                self.polarity_model_idx = 0
            self.polarity_model_key = self.polarity_keys[self.polarity_model_idx]
        if self.emotion_model_key in self.emotion_keys:
            self.emotion_model_idx = self.emotion_keys.index(self.emotion_model_key)
        else:
            if not (0 <= self.emotion_model_idx < len(self.emotion_keys)):
                self.Warning.processing_warning("Saved emotion model index was out of range; reset to default.")
                self.emotion_model_idx = 0
            self.emotion_model_key = self.emotion_keys[self.emotion_model_idx]

    def toggle_multithread(self):
        if hasattr(self, "spin_threads"):
            self.spin_threads.setEnabled(self.is_multi)

    def check_models_status(self):
        if 0 <= self.polarity_model_idx < len(self.polarity_keys):
            self.polarity_model_key = self.polarity_keys[self.polarity_model_idx]
        if 0 <= self.emotion_model_idx < len(self.emotion_keys):
            self.emotion_model_key = self.emotion_keys[self.emotion_model_idx]
        missing = []
        if self.analyze_polarity and self.sentiment_method == "transformer":
            pol_key = self.polarity_keys[self.polarity_model_idx]
            if not is_sentiment_model_available(pol_key):
                missing.append(f"Polarity ({pol_key})")

        if self.analyze_emotion:
            emo_key = self.emotion_keys[self.emotion_model_idx]
            if not is_sentiment_model_available(emo_key):
                missing.append(f"Emotion ({emo_key})")

        if hasattr(self, "combo_polarity"):
            for i, pol_key in enumerate(self.polarity_keys):
                ready = is_sentiment_model_available(pol_key)
                self.combo_polarity.setItemIcon(i, make_dot_icon(P.EMERALD_500 if ready else P.ACCENT))
        if hasattr(self, "combo_emotion"):
            for i, emo_key in enumerate(self.emotion_keys):
                ready = is_sentiment_model_available(emo_key)
                self.combo_emotion.setItemIcon(i, make_dot_icon(P.EMERALD_500 if ready else P.ACCENT))

        if missing:
            if hasattr(self, "box_model_status"):
                self.box_model_status.setVisible(True)
            if hasattr(self, "status_lbl"):
                self.status_lbl.setText(f"Missing models: {', '.join(missing)}")
                self.status_lbl.setStyleSheet(f"color: {P.DANGER}; font-weight: bold;")
            if hasattr(self, "download_btn"):
                self.download_btn.setVisible(True)
                self.download_btn.setEnabled(True)
            return False
        else:
            if hasattr(self, "box_model_status"):
                self.box_model_status.setVisible(False)
            if hasattr(self, "status_lbl"):
                self.status_lbl.setText("Selected models ready for inference.")
                self.status_lbl.setStyleSheet(f"color: {P.GREEN_700}; font-weight: bold;")
            if hasattr(self, "download_btn"):
                self.download_btn.setVisible(False)
            return True

    def start_manual_download(self):
        models_to_download = []
        if self.analyze_polarity and self.sentiment_method == "transformer":
            pol_key = self.polarity_keys[self.polarity_model_idx]
            if not is_sentiment_model_available(pol_key):
                models_to_download.append(pol_key)

        if self.analyze_emotion:
            emo_key = self.emotion_keys[self.emotion_model_idx]
            if not is_sentiment_model_available(emo_key):
                models_to_download.append(emo_key)

        if not models_to_download:
            self.check_models_status()
            return

        self._download_queue = models_to_download
        self._download_next()

    def _download_next(self):
        if not hasattr(self, "_download_queue") or not self._download_queue:
            self.download_progress.setVisible(False)
            self.check_models_status()
            self.on_settings_changed()
            return

        next_model = self._download_queue.pop(0)
        self.download_btn.setEnabled(False)
        self.download_progress.setVisible(True)
        self.download_progress.setValue(0)
        self.log_activity(f"Downloading model {next_model}...")

        self.downloader = SentimentDownloadWorker(next_model, widgets_dir=WIDGETS_DIR)
        self.downloader.progress.connect(
            lambda v, bar=self.download_progress: update_download_progress(bar, v)
        )
        self.downloader.log_msg.connect(self.log_activity)
        self.downloader.finished.connect(self.on_download_finished)
        self.downloader.start()

    def on_download_finished(self, model_key, success):
        if success:
            self.Error.processing_error.clear()
            self.log_activity(f"Download complete: {model_key}")
        else:
            self.log_activity(f"Download failed for {model_key}")
            self.Error.processing_error(f"Failed to download {model_key}. Check internet connection.")
            self._download_queue = []
        self._download_next()

    def _stop_running_worker(self):
        self._run_gen += 1
        if self.worker and self.worker.isRunning():
            self.log_activity("Aborting previous inference process...")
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
        self.Error.worker_failed.clear()
        self.Error.processing_error.clear()
        if not self.validate_corpus():
            self.progressBarFinished()
            self.apply_btn.setEnabled(False)
            self.apply_btn.setText("START SENTIMENT ANALYSIS")
            self.on_settings_changed()
            return
        self.log_activity(f"Received {len(self.corpus)} articles for sentiment analysis. Starting...")
        self.on_settings_changed()
        if self.check_models_status() and (self.analyze_polarity or self.analyze_emotion):
            self.commit()

    def _update_method_visibility(self):
        is_bert = self.sentiment_method == "transformer"
        is_classic = self.sentiment_method == "classical_ml"
        needs_neural = (self.analyze_polarity and is_bert) or self.analyze_emotion

        if hasattr(self, "ml_row_widget"):
            self.ml_row_widget.setVisible(is_classic)
        if hasattr(self, "combo_polarity"):
            target_pol = getattr(self.combo_polarity, "box", self.combo_polarity)
            target_pol.setVisible(bool(self.analyze_polarity and is_bert))
        if hasattr(self, "combo_emotion"):
            target_emo = getattr(self.combo_emotion, "box", self.combo_emotion)
            target_emo.setVisible(bool(self.analyze_emotion))
        if hasattr(self, "box_model_status"):
            self.box_model_status.setVisible(bool(needs_neural))
        if hasattr(self, "box_calibration"):
            self.box_calibration.setVisible(bool(self.analyze_polarity))
        if hasattr(self, "row_temperature_widget"):
            self.row_temperature_widget.setVisible(self.sentiment_method != "lexicon")
        if hasattr(self, "chk_subjectivity"):
            self.chk_subjectivity.setVisible(bool(self.include_sentence_evidence))
            if not self.include_sentence_evidence and self.use_subjectivity_filter:
                self.use_subjectivity_filter = False
        if hasattr(self, "box_perf"):
            self.box_perf.setVisible(bool(needs_neural or is_classic))

    def on_method_changed(self):
        if hasattr(self, "combo_method"):
            self.sentiment_method = self.combo_method.currentData() or "transformer"
        self._update_method_visibility()
        self.on_settings_changed()

    def on_ml_classifier_changed(self):
        if hasattr(self, "combo_ml_classifier"):
            self.ml_classifier = self.combo_ml_classifier.currentData() or "logreg"
        self.on_settings_changed()

    def on_preset_changed(self, text):
        if text not in self.CALIBRATION_PRESETS:
            self.calibration_preset = "CUSTOM"
            return
        self.calibration_preset = text
        cfg = self.CALIBRATION_PRESETS[text]
        self.temperature = float(cfg["temperature"])
        self.neutral_prior_boost = float(cfg["neutral_prior_boost"])
        self.uncertain_threshold = float(cfg["uncertain_threshold"])
        for spin, val in (
            (getattr(self, "spin_temperature", None), self.temperature),
            (getattr(self, "spin_neutral_boost", None), self.neutral_prior_boost),
            (getattr(self, "spin_uncertain", None), self.uncertain_threshold),
        ):
            if spin is not None:
                spin.blockSignals(True)
                spin.setValue(val)
                spin.blockSignals(False)
        self.on_settings_changed()

    def on_calibration_changed(self):
        if hasattr(self, "spin_temperature"):
            self.temperature = float(self.spin_temperature.value())
        if hasattr(self, "spin_neutral_boost"):
            self.neutral_prior_boost = float(self.spin_neutral_boost.value())
        if hasattr(self, "spin_uncertain"):
            self.uncertain_threshold = float(self.spin_uncertain.value())
        self.calibration_preset = "CUSTOM"
        if hasattr(self, "combo_preset"):
            self.combo_preset.blockSignals(True)
            self.combo_preset.setCurrentText("CUSTOM")
            self.combo_preset.blockSignals(False)
        self.on_settings_changed()

    def get_current_settings(self):
        return {
            "sentiment_method": self.sentiment_method,
            "ml_classifier": self.ml_classifier,
            "analyze_polarity": self.analyze_polarity,
            "analyze_emotion": self.analyze_emotion,
            "polarity_model_idx": self.polarity_model_idx,
            "emotion_model_idx": self.emotion_model_idx,
            "temperature": round(float(self.temperature), 3),
            "neutral_prior_boost": round(float(self.neutral_prior_boost), 3),
            "uncertain_threshold": round(float(self.uncertain_threshold), 3),
            "use_subjectivity_filter": bool(self.use_subjectivity_filter),
            "subjectivity_threshold": round(float(self.subjectivity_threshold), 3),
            "include_sentence_evidence": bool(self.include_sentence_evidence),
        }

    def on_settings_changed(self):
        self._update_method_visibility()
        if hasattr(self, "combo_polarity"):
            self.combo_polarity.setEnabled(self.analyze_polarity and self.sentiment_method == "transformer")
        if hasattr(self, "combo_emotion"):
            self.combo_emotion.setEnabled(self.analyze_emotion)

        models_ok = self.check_models_status()
        tasks_selected = self.analyze_polarity or self.analyze_emotion

        if hasattr(self, "apply_btn"):
            if self.corpus and models_ok and tasks_selected:
                current_settings = self.get_current_settings()
                if not hasattr(self, "_last_applied_settings") or self._last_applied_settings != current_settings:
                    self.apply_btn.setEnabled(True)
                    self.apply_btn.setText("START SENTIMENT ANALYSIS")
                else:
                    self.apply_btn.setEnabled(False)
            else:
                self.apply_btn.setEnabled(False)
                if not tasks_selected:
                    self.apply_btn.setText("SELECT AT LEAST ONE TASK")
                else:
                    self.apply_btn.setText("START SENTIMENT ANALYSIS")

        if hasattr(self, "settingsHandler") and self.settingsHandler:
            try:
                self.saveSettings()
            except Exception:
                pass

    def commit(self):
        if not self.corpus:
            return

        if not (self.analyze_polarity or self.analyze_emotion):
            self.Warning.processing_warning("Select at least one task (Polarity or Emotion).")
            return

        if not self.check_models_status():
            self.Warning.processing_warning("Required models are not downloaded. Download them first.")
            return

        self.Warning.processing_warning.clear()
        self.Error.processing_error.clear()

        self._stop_running_worker()
        gen = self._run_gen

        self._last_applied_settings = self.get_current_settings()
        self.apply_btn.setEnabled(False)
        self.apply_btn.setText("ANALYZING...")
        self.progressBarInit()
        self.log_activity("Starting sentiment and emotion inference...")

        pol_key = self.polarity_keys[self.polarity_model_idx]
        emo_key = self.emotion_keys[self.emotion_model_idx]
        self.polarity_model_key = pol_key
        self.emotion_model_key = emo_key

        self.worker = SentimentInferenceWorker(
            corpus=self.corpus,
            analyze_polarity=self.analyze_polarity,
            polarity_model_key=pol_key,
            analyze_emotion=self.analyze_emotion,
            emotion_model_key=emo_key,
            is_multi=self.is_multi,
            num_threads=self.num_threads,
            clear_article_cache=False,
            widgets_dir=WIDGETS_DIR,
            sentiment_method=self.sentiment_method,
            ml_classifier=self.ml_classifier,
            temperature=self.temperature,
            neutral_prior_boost=self.neutral_prior_boost,
            uncertain_threshold=self.uncertain_threshold,
            use_subjectivity_filter=self.use_subjectivity_filter,
            subjectivity_threshold=self.subjectivity_threshold,
            include_sentence_evidence=self.include_sentence_evidence,
        )

        self.worker.progress.connect(lambda v, g=gen: self.set_inference_progress(v) if not getattr(self, "_is_deleted", False) and g == self._run_gen else None)
        self.worker.log_msg.connect(self.log_activity)
        self.worker.finished.connect(lambda rc, dt, g=gen: self.on_inference_finished(rc, dt, g))
        self.worker.error.connect(lambda err, g=gen: self.on_inference_error(err, g))
        self.worker.start()

    def set_inference_progress(self, val):
        self.progressBarSet(val)

    def on_inference_finished(self, result_corpus, details_table, gen=None):
        if getattr(self, "_is_deleted", False) or (gen is not None and gen != self._run_gen):
            return
        self.progressBarFinished()
        self.apply_btn.setEnabled(True)
        self.apply_btn.setText("START SENTIMENT ANALYSIS")
        if result_corpus:
            self.log_activity(f"Sentiment analysis completed successfully on {len(result_corpus)} articles.")
            out_corpus = table_to_corpus(result_corpus)
            self.Outputs.corpus.send(out_corpus)
            self.Outputs.sentiment_data.send(details_table)
            if hasattr(self, "preview_panel"):
                self.preview_panel.set_table(
                    out_corpus,
                    priority_cols=["title", "polarity", "polarity_score", "emotion"],
                )
        else:
            self.log_activity("Inference finished with empty output.")

    def on_inference_error(self, err_msg, gen=None):
        if getattr(self, "_is_deleted", False) or (gen is not None and gen != self._run_gen):
            return
        self.progressBarFinished()
        self.apply_btn.setEnabled(True)
        self.apply_btn.setText("START SENTIMENT ANALYSIS")
        self._clear_outputs()
        self.log_activity(f"[C-15] ERROR: {err_msg}")
        self.Error.worker_failed(f"Sentiment inference error: {err_msg}")

    def closeEvent(self, event):
        if hasattr(self, "settingsHandler") and self.settingsHandler:
            try:
                self.saveSettings()
            except Exception:
                pass
        super().closeEvent(event)
