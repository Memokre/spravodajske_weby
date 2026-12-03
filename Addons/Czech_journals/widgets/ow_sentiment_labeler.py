import os
import sys

from AnyQt.QtWidgets import QMessageBox
from Orange.widgets.widget import Input, Output
from Orange.widgets.settings import Setting
from Orange.data import Table

try:
    from orangecontrib.text.corpus import Corpus
except ImportError:
    Corpus = None

from Addons.Czech_journals.widgets.core_ui import CzechJournalsBaseWidget
from Addons.Czech_journals.widgets.sentiment.main_panel import setup_sentiment_ui
from Addons.Czech_journals.widgets.sentiment.workers import SentimentDownloadWorker, SentimentInferenceWorker
from Addons.Czech_journals.utils.models import is_sentiment_model_available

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
    is_multi = Setting(True, schema_only=True)
    num_threads = Setting(4, schema_only=True)

    class Inputs:
        corpus = Input("Corpus", Corpus) if Corpus else None

    class Outputs:
        corpus = Output("Corpus", Corpus, default=True) if Corpus else None
        sentiment_data = Output("Sentiment Data", Table)

    def __init__(self):
        super().__init__()
        self.corpus = None
        self.worker = None
        self.downloader = None

        self.polarity_options = ["RobeCzech Sentiment (3-class)"]
        self.polarity_keys = ["robeczech"]

        self.emotion_options = ["Emotion RoBERTa (6-class)"]
        self.emotion_keys = ["emotion_roberta"]

        setup_sentiment_ui(self)

        self.toggle_multithread()
        self.check_models_status()

    def toggle_multithread(self):
        if hasattr(self, "spin_threads"):
            self.spin_threads.setEnabled(self.is_multi)

    def check_models_status(self):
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
                self.status_lbl.setStyleSheet("color: #d9534f; font-weight: bold;")
            if hasattr(self, "download_btn"):
                self.download_btn.setVisible(True)
                self.download_btn.setEnabled(True)
            return False
        else:
            if hasattr(self, "status_lbl"):
                self.status_lbl.setText("Selected models ready for inference.")
                self.status_lbl.setStyleSheet("color: #3c763d; font-weight: bold;")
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
        self.downloader.progress.connect(self.download_progress.setValue)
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

    @Inputs.corpus
    def set_corpus(self, corpus):
        self.corpus = corpus
        if self.corpus is not None:
            self.log_activity(f"Received {len(self.corpus)} articles for sentiment analysis. Starting...")
            self.on_settings_changed()
            if self.check_models_status() and (self.analyze_polarity or self.analyze_emotion):
                self.commit()
        else:
            self.log_activity("Corpus cleared.")
            self.Outputs.corpus.send(None)
            self.Outputs.sentiment_data.send(None)
            self.progressBarFinished()
            self.apply_btn.setEnabled(False)
            self.apply_btn.setText("START SENTIMENT ANALYSIS")
            self.on_settings_changed()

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

        if self.worker and self.worker.isRunning():
            self.log_activity("Aborting previous inference process...")
            self.worker.stop()
            self.worker.terminate()
            self.worker.wait(1000)
            self.progressBarFinished()

        self._last_applied_settings = self.get_current_settings()
        self.apply_btn.setEnabled(False)
        self.apply_btn.setText("ANALYZING...")
        self.progressBarInit()
        self.log_activity("Starting sentiment and emotion inference...")

        pol_key = self.polarity_keys[self.polarity_model_idx]
        emo_key = self.emotion_keys[self.emotion_model_idx]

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

        self.worker.progress.connect(self.set_inference_progress)
        self.worker.log_msg.connect(self.log_activity)
        self.worker.finished.connect(self.on_inference_finished)
        self.worker.error.connect(self.on_inference_error)
        self.worker.start()

    def set_inference_progress(self, val):
        self.progressBarSet(val)

    def on_inference_finished(self, result_corpus, details_table):
        self.progressBarFinished()
        self.apply_btn.setEnabled(True)
        self.apply_btn.setText("START SENTIMENT ANALYSIS")
        if result_corpus:
            self.log_activity(f"Sentiment analysis completed successfully on {len(result_corpus)} articles.")
            self.Outputs.corpus.send(result_corpus)
            self.Outputs.sentiment_data.send(details_table)
        else:
            self.log_activity("Inference finished with empty output.")

    def on_inference_error(self, err_msg):
        self.progressBarFinished()
        self.apply_btn.setEnabled(True)
        self.apply_btn.setText("START SENTIMENT ANALYSIS")
        self.log_activity(f"ERROR: {err_msg}")
        self.Error.processing_error(f"Sentiment inference error: {err_msg}")

    def closeEvent(self, event):
        if hasattr(self, "settingsHandler") and self.settingsHandler:
            try:
                self.saveSettings()
            except Exception:
                pass
        super().closeEvent(event)

    def onDeleteWidget(self):
        if self.worker and self.worker.isRunning():
            self.worker.stop()
            self.worker.wait()
            self.progressBarFinished()
        if self.downloader and self.downloader.isRunning():
            self.downloader.terminate()
            self.downloader.wait()
        super().onDeleteWidget()
