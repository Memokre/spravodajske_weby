import os
import sys
from AnyQt.QtCore import pyqtSignal, QThread
from AnyQt.QtWidgets import QMessageBox, QLabel, QPushButton, QProgressBar

from Orange.widgets import gui
from Orange.widgets.widget import Input, Output, Msg
from Orange.widgets.settings import Setting
from Addons.Czech_journals.utils.signals import Corpus
from Addons.Czech_journals.utils.corpus import detect_corpus_attributes, corpus_state, require_corpus

from Addons.Czech_journals.widgets.core_ui import CzechJournalsBaseWidget
from Addons.Czech_journals.widgets.common.download_worker import SubprocessDownloadWorker
from Addons.Czech_journals.widgets.lemmatizer.main_tab import LemmatizerLogic
from Addons.Czech_journals.utils.models.stanza_utils import clear_stanza_locks

class LemmatizerWorker(QThread):
    finished = pyqtSignal(object)
    error = pyqtSignal(str)
    progress = pyqtSignal(float)

    def __init__(self, logic_instance, corpus, settings):
        super().__init__()
        self.logic = logic_instance
        self.corpus = corpus
        self.settings = settings
        self.is_stopped = False

    def should_stop_check(self):
        return self.is_stopped

    def stop(self):
        self.is_stopped = True
        if self.logic.current_pool:
            try:
                self.logic.current_pool.terminate()
            except Exception:
                pass

    def run(self):
        try:
            self.logic.should_stop_check = self.should_stop_check
            result_corpus = self.logic.perform_lemmatization(self.corpus, self.settings, self.progress.emit)
            if not self.is_stopped:
                self.finished.emit(result_corpus)
        except Exception as e:
            self.error.emit(str(e))


class OWCzechLemmatizer(CzechJournalsBaseWidget):
    name = "Lemmatizer"
    help = "widgets/lemmatizer"
    description = "Runs Stanza NLP pipeline to extract lemmas and POS tags and caches them."
    icon = "icons/lemmatizer.svg"
    priority = 20
    category = "Czech Journals"
    
    want_main_area = False
    width = 750
    height = 400

    do_lemma = Setting(True, schema_only=True)
    do_pos = Setting(True, schema_only=True)
    is_multi = Setting(False, schema_only=True)
    num_threads = Setting(2, schema_only=True)

    class Warning(CzechJournalsBaseWidget.Warning):
        no_text = Msg("Input lacks a recognized text column (e.g. 'full_content', 'filtered_content', 'body').")

    class Inputs:
        corpus = Input("Corpus", Corpus)

    class Outputs:
        corpus = Output("Corpus", Corpus, default=True)

    def __init__(self):
        super().__init__()
        self.corpus = None
        self.worker = None
        self.downloader = None
        self.logic = LemmatizerLogic(self.log_activity, lambda: False)
        
        box = gui.widgetBox(self.controls_panel, "Lemmatization & POS Settings")

        gui.checkBox(box, self, "do_lemma", "LEMMATIZATION", callback=self.on_settings_changed)
        chk_pos = gui.checkBox(box, self, "do_pos", "POS TAGGING", callback=self.on_settings_changed)
        chk_pos.setToolTip("Extracts Universal POS tags (NOUN, VERB, ADJ...) used by Corpus Cleaner.")
        gui.checkBox(box, self, "is_multi", "MULTIPROCESS", callback=self.toggle_multithread)

        self.spin_threads = gui.spin(
            box, self, "num_threads", 1, 16, step=1,
            label="WORKERS:"
        )
        self.toggle_multithread()

        box_model = gui.widgetBox(self.controls_panel, "Model Status & Download")
        self.status_lbl = QLabel("Checking model status...")
        self.status_lbl.setStyleSheet("font-size: 11px; font-weight: 500; padding: 4px 0;")
        box_model.layout().addWidget(self.status_lbl)

        self.download_btn = QPushButton("Download Stanza Czech Model")
        self.download_btn.setStyleSheet(
            "background-color: #2b5797; color: white; padding: 6px; border-radius: 4px; font-weight: bold;"
        )
        self.download_btn.clicked.connect(self.start_manual_download)
        self.download_btn.setVisible(False)
        box_model.layout().addWidget(self.download_btn)

        self.download_progress = QProgressBar()
        self.download_progress.setRange(0, 100)
        self.download_progress.setValue(0)
        self.download_progress.setVisible(False)
        box_model.layout().addWidget(self.download_progress)

        self.controls_layout.addSpacing(20)
        self.controls_layout.addStretch()
        self.apply_btn = self.build_action_button("START PROCESSING")
        self.apply_btn.setEnabled(False)
        self.apply_btn.clicked.connect(self.commit)
        self.controls_layout.addWidget(self.apply_btn)

        self.update_model_status_ui()

    def _is_stanza_ready(self):
        res_dir = clear_stanza_locks()
        return os.path.exists(os.path.join(res_dir, "cs"))

    def update_model_status_ui(self):
        if self._is_stanza_ready():
            self.status_lbl.setText('<span style="color: #4CAF50; font-size: 13px;">●</span> Stanza Czech model ready locally')
            self.download_btn.setVisible(False)
            if self.corpus is not None:
                self.apply_btn.setEnabled(True)
        else:
            self.status_lbl.setText('<span style="color: #F44336; font-size: 13px;">●</span> Stanza Czech model not downloaded')
            self.download_btn.setVisible(True)
            self.apply_btn.setEnabled(False)

    def start_manual_download(self):
        self.download_btn.setEnabled(False)
        self.download_progress.setVisible(True)
        self.download_progress.setValue(0)
        self.status_lbl.setText('<span style="color: #2196F3; font-size: 13px;">●</span> Downloading Stanza Czech model...')
        checker_script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lemmatizer", "stanza_checker.py")
        self.downloader = SubprocessDownloadWorker("cs", checker_script)
        self.downloader.progress.connect(self.download_progress.setValue)
        self.downloader.log_msg.connect(self.log_activity)
        self.downloader.finished.connect(self.on_download_finished)
        self.downloader.start()

    def on_download_finished(self, model_key, success):
        self.download_btn.setEnabled(True)
        self.download_progress.setVisible(False)
        if success:
            self.log_activity("Stanza Czech model downloaded successfully!")
            self.update_model_status_ui()
            if self.corpus is not None:
                self.commit()
        else:
            self.log_activity("Stanza Czech model download failed.")
            self.update_model_status_ui()

    def toggle_multithread(self):
        self.spin_threads.setEnabled(self.is_multi)

    def on_settings_changed(self):
        if not self.corpus:
            return
            
        current_settings = self.get_current_settings()
        if not hasattr(self, '_last_applied_settings') or self._last_applied_settings != current_settings:
            self.apply_btn.setEnabled(True)
            self.apply_btn.setText("START PROCESSING")
        else:
            self.apply_btn.setEnabled(False)
            self.apply_btn.setText("START PROCESSING")

    def get_current_settings(self):
        return {
            "do_lemma": self.do_lemma,
            "do_pos": self.do_pos,
        }

    class Information(CzechJournalsBaseWidget.Information):
        already_tagged = Msg("Input corpus already has 'tagged_content'. Existing tokens will be reused.")

    corpus_requirements = {"text": "required"}

    @Inputs.corpus
    def set_corpus(self, corpus):
        self.corpus = require_corpus(corpus)
        self.Warning.no_text.clear()
        self.Information.already_tagged.clear()
        self.Error.processing_error.clear()
        if not self.validate_corpus():
            self.apply_btn.setEnabled(False)
            self.apply_btn.setText("START PROCESSING")
            return

        from Addons.Czech_journals.utils.corpus_checks import corpus_capabilities
        caps = corpus_capabilities(self.corpus)
        lemmas_cap = caps.get("features", {}).get("lemmas")
        if lemmas_cap is not None and lemmas_cap.status in ("present", "partial"):
            self.Information.already_tagged()

        if not self._is_stanza_ready():
            self.Error.missing_upstream("Stanza Czech model is not downloaded. Click Download Model first.")
            self._clear_outputs()
            self.apply_btn.setEnabled(False)
            return

        self.log_activity(f"Received {len(self.corpus)} articles. Starting...")
        self.commit()

    def commit(self):
        if not self.validate_corpus():
            return
        if not self._is_stanza_ready():
            self.Error.missing_upstream("Stanza Czech model is not downloaded. Click Download Model first.")
            self._clear_outputs()
            return

        if self.worker and self.worker.isRunning():
            self.log_activity("Aborting previous process...")
            self.worker.stop()
            self.worker.terminate()
            self.worker.wait(1000)

        self._last_applied_settings = self.get_current_settings()
        self.apply_btn.setEnabled(False)
        self.apply_btn.setText("START PROCESSING")
        self.progressBarInit()

        settings = {
            "do_lemma": self.do_lemma,
            "do_pos": self.do_pos,
            "is_multi": self.is_multi,
            "num_threads": self.num_threads,
        }
        
        self.worker = LemmatizerWorker(self.logic, self.corpus, settings)
        self.worker.progress.connect(self.progressBarSet)
        self.worker.finished.connect(self.on_finished)
        self.worker.error.connect(self.on_error)
        self.worker.start()

    def on_finished(self, result_corpus):
        self.Error.processing_error.clear()
        self.progressBarFinished()
        self.apply_btn.setEnabled(True)
        if result_corpus:
            self.Outputs.corpus.send(result_corpus)
        else:
            self.log_activity("Lemmatization aborted or returned no data.")
            self.Outputs.corpus.send(None)

    def on_error(self, err_msg):
        self.progressBarFinished()
        self.apply_btn.setEnabled(True)
        self.log_activity(f"ERROR: {err_msg}")
        self.Outputs.corpus.send(None)
        self.update_model_status_ui()
        self.Error.processing_error(f"Lemmatization error: {err_msg}")
