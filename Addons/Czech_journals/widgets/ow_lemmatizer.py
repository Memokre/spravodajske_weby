import os
import sys
from AnyQt.QtCore import Qt, pyqtSignal, QThread
from AnyQt.QtWidgets import QHBoxLayout, QLabel, QPushButton, QProgressBar

from Orange.widgets import gui
from Orange.widgets.widget import Input, Output, Msg
from Orange.widgets.settings import Setting
from Addons.Czech_journals.utils.signals import Corpus

from Addons.Czech_journals.widgets.core_ui import CzechJournalsTwoColumnWidget
from Addons.Czech_journals.widgets.common.download_worker import SubprocessDownloadWorker, update_download_progress
from Addons.Czech_journals.widgets.lemmatizer.main_tab import LemmatizerLogic
from Addons.Czech_journals.utils.models.stanza_utils import clear_stanza_locks
from Addons.Czech_journals.widgets.common.style import P, style_combo, style_button_info, make_dot_icon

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
        pool = getattr(self.logic, "current_pool", None)
        if pool is not None:
            try:
                pool.terminate()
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


class OWCzechLemmatizer(CzechJournalsTwoColumnWidget):
    name = "Lemmatizer"
    help = "widgets/lemmatizer"
    description = "Runs Stanza NLP pipeline to extract form-level lemmas and POS tags (cached per surface form)."
    icon = "icons/lemmatizer.svg"
    priority = 20
    category = "Czech Journals"
    
    resizing_enabled = True
    width = 960
    height = 580

    do_lemma = Setting(True, schema_only=True)
    do_pos = Setting(True, schema_only=True)
    lemmatize_mode = Setting(0, schema_only=True)
    is_multi = Setting(False, schema_only=True)
    num_threads = Setting(2, schema_only=True)

    class Warning(CzechJournalsTwoColumnWidget.Warning):
        no_text = Msg("Input lacks a recognized text column (e.g. 'full_content', 'filtered_content', 'body').")

    class Inputs:
        corpus = Input("Corpus", Corpus)

    class Outputs:
        corpus = Output("Corpus", Corpus, default=True)

    def __init__(self):
        super().__init__()
        self.resize(self.width, self.height)
        self.corpus = None
        self.worker = None
        self.downloader = None
        self.logic = LemmatizerLogic(self.log_activity, lambda: False)

        _, mode_layout = self.add_sidebar_card("Processing Mode")
        self.combo_mode = gui.comboBox(
            None,
            self,
            "lemmatize_mode",
            items=[
                "Fast Mode (Word Cache)",
                "Detailed Mode (Sentence Context)",
            ],
            callback=self.on_settings_changed,
        )
        style_combo(self.combo_mode)
        mode_layout.addWidget(self.combo_mode)

        self.download_btn = QPushButton("Download Stanza Czech Model")
        self.download_btn.setFixedHeight(30)
        style_button_info(self.download_btn, font_size=12)
        self.download_btn.clicked.connect(self.start_manual_download)
        self.download_btn.setVisible(False)
        mode_layout.addWidget(self.download_btn)

        self.download_progress = QProgressBar()
        self.download_progress.setRange(0, 100)
        self.download_progress.setValue(0)
        self.download_progress.setVisible(False)
        mode_layout.addWidget(self.download_progress)

        _, box_layout = self.add_sidebar_card("Lemmatization & POS Settings")
        cb_lemma = gui.checkBox(None, self, "do_lemma", "LEMMATIZATION", callback=self.on_settings_changed)
        cb_pos = gui.checkBox(None, self, "do_pos", "POS TAGGING", callback=self.on_settings_changed)
        cb_pos.setToolTip("Extracts Universal POS tags (NOUN, VERB, ADJ...) used by Corpus Cleaner.")
        cb_multi = gui.checkBox(None, self, "is_multi", "MULTIPROCESS", callback=self.toggle_multithread)
        self.spin_threads = gui.spin(None, self, "num_threads", 1, 16, step=1, label="WORKERS:")
        box_layout.addWidget(cb_lemma)
        box_layout.addWidget(cb_pos)
        box_layout.addWidget(cb_multi)
        box_layout.addWidget(self.spin_threads)
        self.toggle_multithread()

        self.controls_layout.addStretch(1)

        self.apply_btn = self.build_action_button("START PROCESSING")
        self.apply_btn.setEnabled(False)
        self.apply_btn.clicked.connect(self.commit)
        self.set_sidebar_action_button(self.apply_btn)

        self.preview_panel = self.add_preview_tab("Outputs Preview")
        self.ensure_log_tab()

        self.update_model_status_ui()

    def _is_stanza_ready(self):
        res_dir = clear_stanza_locks()
        return os.path.exists(os.path.join(res_dir, "cs"))

    def update_model_status_ui(self):
        ready = self._is_stanza_ready()
        dot = make_dot_icon(P.EMERALD_500 if ready else P.ACCENT)
        for idx in range(self.combo_mode.count()):
            self.combo_mode.setItemIcon(idx, dot)
        if ready:
            self.combo_mode.setToolTip("Stanza Czech model ready locally")
            self.download_btn.setVisible(False)
            if self.corpus is not None:
                self.apply_btn.setEnabled(True)
        else:
            self.combo_mode.setToolTip("Stanza Czech model not downloaded")
            self.download_btn.setVisible(True)
            self.apply_btn.setEnabled(False)

    def start_manual_download(self):
        self.download_btn.setEnabled(False)
        self.download_progress.setVisible(True)
        self.download_progress.setValue(0)
        checker_script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lemmatizer", "stanza_checker.py")
        self.downloader = SubprocessDownloadWorker("cs", checker_script)
        self.downloader.progress.connect(
            lambda v, bar=self.download_progress: update_download_progress(bar, v)
        )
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
            "lemmatize_mode": self.lemmatize_mode,
            "is_multi": self.is_multi,
            "num_threads": self.num_threads,
        }

    corpus_requirements = {"text": "required"}

    def _stop_running_worker(self, update_ui=True):
        self._run_gen = getattr(self, "_run_gen", 0) + 1
        worker = self.worker
        self.worker = None
        if worker:
            for sig in (worker.progress, worker.finished, worker.error):
                try:
                    sig.disconnect()
                except Exception:
                    pass
            if worker.isRunning():
                if update_ui and not getattr(self, "_is_deleted", False):
                    self.log_activity("Aborting previous process...")
                worker.stop()
                if not worker.wait(500):
                    worker.terminate()
                    worker.wait(500)
                if update_ui and not getattr(self, "_is_deleted", False):
                    self.progressBarFinished()

    def onDeleteWidget(self):
        self._is_deleted = True
        self._stop_running_worker(update_ui=False)
        super().onDeleteWidget()

    @Inputs.corpus
    def set_corpus(self, corpus):
        self._stop_running_worker()
        self.corpus = corpus
        self.Warning.no_text.clear()
        self.Error.processing_error.clear()
        if not self.validate_corpus():
            self.apply_btn.setEnabled(False)
            self.apply_btn.setText("START PROCESSING")
            return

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

        self._stop_running_worker()
        gen = self._run_gen

        self._last_applied_settings = self.get_current_settings()
        self.apply_btn.setEnabled(False)
        self.apply_btn.setText("START PROCESSING")
        self.progressBarInit()

        settings = {
            "do_lemma": self.do_lemma,
            "do_pos": self.do_pos,
            "lemmatize_mode": self.lemmatize_mode,
            "is_multi": self.is_multi,
            "num_threads": self.num_threads,
        }
        
        self.worker = LemmatizerWorker(self.logic, self.corpus, settings)
        self.worker.progress.connect(lambda v, g=gen: self.progressBarSet(v) if not getattr(self, "_is_deleted", False) and g == self._run_gen else None)
        self.worker.finished.connect(lambda rc, g=gen: self.on_finished(rc, g))
        self.worker.error.connect(lambda err, g=gen: self.on_error(err, g))
        self.worker.start()

    def on_finished(self, result_corpus, gen=None):
        if getattr(self, "_is_deleted", False) or (gen is not None and gen != self._run_gen):
            return
        self.Error.processing_error.clear()
        self.progressBarFinished()
        self.apply_btn.setEnabled(True)
        if result_corpus:
            self.preview_panel.set_table(
                result_corpus,
                priority_cols=["title", "lemmatized_text", "pos_tags", "full_content"],
            )
            self.Outputs.corpus.send(result_corpus)
        else:
            self.preview_panel.clear("Lemmatization aborted or returned no data.")
            self.log_activity("Lemmatization aborted or returned no data.")
            self.Outputs.corpus.send(None)

    def on_error(self, err_msg, gen=None):
        if getattr(self, "_is_deleted", False) or (gen is not None and gen != self._run_gen):
            return
        self.progressBarFinished()
        self.apply_btn.setEnabled(True)
        self.log_activity(f"ERROR: {err_msg}")
        self.Outputs.corpus.send(None)
        self.update_model_status_ui()
        self.Error.processing_error(f"Lemmatization error: {err_msg}")
