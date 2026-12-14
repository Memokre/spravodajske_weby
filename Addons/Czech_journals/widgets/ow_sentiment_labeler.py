import os
import sys

from AnyQt.QtWidgets import QMessageBox
from Orange.widgets.widget import Input, Output
from Orange.widgets.settings import Setting
from Orange.data import Table

from Addons.Czech_journals.utils.signals import Corpus

from Addons.Czech_journals.widgets.core_ui import CzechJournalsBaseWidget
from Addons.Czech_journals.widgets.sentiment.main_panel import setup_sentiment_ui
from Addons.Czech_journals.widgets.sentiment.workers import SentimentDownloadWorker, SentimentInferenceWorker
from Addons.Czech_journals.utils.models import is_sentiment_model_available
from Addons.Czech_journals.widgets.common.download_worker import update_download_progress
from Addons.Czech_journals.widgets.common.style import P

WIDGETS_DIR = os.path.dirname(os.path.abspath(__file__))


class OWCzechSentiment(CzechJournalsBaseWidget):
    name = "Sentiment Labeler"
    help = "widgets/sentiment_labeler"
    description = "Analyzes article sentiment polarity and 6 emotional tones using fine-tuned transformer models."
    icon = "icons/sentiment_labeler.svg"
    priority = 34
    category = "Czech Journals"

    want_main_area = False
    resizing_enabled = False
    width = 750
    height = 560

    analyze_polarity = Setting(True, schema_only=True)
    analyze_emotion = Setting(True, schema_only=True)
    polarity_model_idx = Setting(0, schema_only=True)
    emotion_model_idx = Setting(0, schema_only=True)
    polarity_model_key = Setting("", schema_only=True)
    emotion_model_key = Setting("", schema_only=True)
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

        self.polarity_options = ["RobeCzech Sentiment (3-class)"]
        self.polarity_keys = ["robeczech"]

        self.emotion_options = ["Emotion RoBERTa (6-class)"]
        self.emotion_keys = ["emotion_roberta"]

        self._sync_model_keys_and_indices()
        setup_sentiment_ui(self)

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
        if self.analyze_polarity:
            pol_key = self.polarity_keys[self.polarity_model_idx]
            if not is_sentiment_model_available(pol_key):
                missing.append(f"Polarity ({pol_key})")

        if self.analyze_emotion:
            emo_key = self.emotion_keys[self.emotion_model_idx]
            if not is_sentiment_model_available(emo_key):
                missing.append(f"Emotion ({emo_key})")

        if missing:
            if hasattr(self, "status_lbl"):
                self.status_lbl.setText(f"Missing models: {', '.join(missing)}")
                self.status_lbl.setStyleSheet(f"color: {P.DANGER}; font-weight: bold;")
            if hasattr(self, "download_btn"):
                self.download_btn.setVisible(True)
                self.download_btn.setEnabled(True)
            return False
        else:
            if hasattr(self, "status_lbl"):
                self.status_lbl.setText("Selected models ready for inference.")
                self.status_lbl.setStyleSheet(f"color: {P.GREEN_700}; font-weight: bold;")
            if hasattr(self, "download_btn"):
                self.download_btn.setVisible(False)
            return True

    def start_manual_download(self):
        models_to_download = []
        if self.analyze_polarity:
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

    def get_current_settings(self):
        return {
            "analyze_polarity": self.analyze_polarity,
            "analyze_emotion": self.analyze_emotion,
            "polarity_model_idx": self.polarity_model_idx,
            "emotion_model_idx": self.emotion_model_idx
        }

    def on_settings_changed(self):
        if hasattr(self, "combo_polarity"):
            self.combo_polarity.setEnabled(self.analyze_polarity)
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
            widgets_dir=WIDGETS_DIR
        )

        self.worker.progress.connect(lambda v, g=gen: self.set_inference_progress(v) if g == self._run_gen else None)
        self.worker.log_msg.connect(self.log_activity)
        self.worker.finished.connect(lambda rc, dt, g=gen: self.on_inference_finished(rc, dt, g))
        self.worker.error.connect(lambda err, g=gen: self.on_inference_error(err, g))
        self.worker.start()

    def set_inference_progress(self, val):
        self.progressBarSet(val)

    def on_inference_finished(self, result_corpus, details_table, gen=None):
        if gen is not None and gen != self._run_gen:
            return
        self.progressBarFinished()
        self.apply_btn.setEnabled(True)
        self.apply_btn.setText("START SENTIMENT ANALYSIS")
        if result_corpus:
            self.log_activity(f"Sentiment analysis completed successfully on {len(result_corpus)} articles.")
            self.Outputs.corpus.send(result_corpus)
            self.Outputs.sentiment_data.send(details_table)
        else:
            self.log_activity("Inference finished with empty output.")

    def on_inference_error(self, err_msg, gen=None):
        if gen is not None and gen != self._run_gen:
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
