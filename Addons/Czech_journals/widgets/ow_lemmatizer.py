import sys
from AnyQt.QtCore import pyqtSignal, QThread
from AnyQt.QtWidgets import QMessageBox

from Orange.widgets import gui
from Orange.widgets.widget import Input, Output, Msg
from Orange.widgets.settings import Setting
from Addons.Czech_journals.utils.signals import Corpus
from Addons.Czech_journals.utils.corpus import detect_corpus_attributes

from Addons.Czech_journals.widgets.core_ui import CzechJournalsBaseWidget
from Addons.Czech_journals.widgets.lemmatizer.main_tab import LemmatizerLogic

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

        self.controls_layout.addSpacing(20)
        self.apply_btn = self.build_action_button("START PROCESSING")
        self.apply_btn.setEnabled(False)
        self.apply_btn.clicked.connect(self.commit)
        self.controls_layout.addWidget(self.apply_btn)
        
        self.controls_layout.addStretch()

        self.logic.check_internet_and_models()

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

    @Inputs.corpus
    def set_corpus(self, corpus):
        self.corpus = corpus
        self.Warning.no_text.clear()
        if self.corpus is not None:
            if detect_corpus_attributes(self.corpus).get("body") is None:
                self.Warning.no_text()
                self.log_activity("Input lacks a recognized text column.")
                self.Outputs.corpus.send(None)
                self.apply_btn.setEnabled(False)
                return
            self.log_activity(f"Received {len(self.corpus)} articles. Starting...")
            self.commit()
        else:
            self.log_activity("Data disconnected.")
            self.Outputs.corpus.send(None)
            self.apply_btn.setEnabled(False)
            self.apply_btn.setText("START PROCESSING")

    def commit(self):
        if not self.corpus:
            return
        if detect_corpus_attributes(self.corpus).get("body") is None:
            self.Warning.no_text()
            self.Outputs.corpus.send(None)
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

    def on_error(self, err_msg):
        self.progressBarFinished()
        self.apply_btn.setEnabled(True)
        self.log_activity(f"ERROR: {err_msg}")
        self.Error.processing_error(f"Lemmatization error: {err_msg}")

    def onDeleteWidget(self):
        self.stop_worker("worker")
        super().onDeleteWidget()
