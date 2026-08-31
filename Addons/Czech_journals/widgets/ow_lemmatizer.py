import sys
from AnyQt.QtCore import pyqtSignal, QThread
from AnyQt.QtWidgets import QMessageBox

from Orange.widgets import gui
from Orange.widgets.widget import Input, Output
from Orange.widgets.settings import Setting
from orangecontrib.text.corpus import Corpus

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
    priority = 30
    category = "Czech Journals"
    
    want_main_area = False
    width = 750
    height = 400

    do_lemma = Setting(True)
    is_multi = Setting(False)
    clear_cache_on_start = Setting(False)
    num_threads = Setting(2)

    class Inputs:
        corpus = Input("Corpus", Corpus)

    class Outputs:
        corpus = Output("Corpus", Corpus)

    def __init__(self):
        super().__init__()
        self.corpus = None
        self.worker = None
        self.logic = LemmatizerLogic(self.log_activity, lambda: False)
        
        box = gui.widgetBox(self.controls_panel, "Lemmatization Settings")
        
        gui.checkBox(box, self, "do_lemma", "LEMMATIZATION", callback=self.on_settings_changed)
        gui.checkBox(box, self, "clear_cache_on_start", "Clear cache on start", callback=self.on_settings_changed)
        gui.checkBox(box, self, "is_multi", "MULTITHREAD", callback=self.toggle_multithread)
        
        self.spin_threads = gui.spin(
            box, self, "num_threads", 1, 16, step=1,
            label="THREADS:", callback=self.on_settings_changed
        )
        self.toggle_multithread()

        self.controls_layout.addSpacing(20)
        self.apply_btn = self.build_action_button("START LEMMATIZATION")
        self.apply_btn.setEnabled(False)
        self.apply_btn.clicked.connect(self.commit)
        self.controls_layout.addWidget(self.apply_btn)
        
        self.controls_layout.addStretch()

        self.logic.check_internet_and_models()

    def toggle_multithread(self):
        self.spin_threads.setEnabled(self.is_multi)
        self.on_settings_changed()

    def on_settings_changed(self):
        if not self.corpus:
            return
            
        current_settings = self.get_current_settings()
        if not hasattr(self, '_last_applied_settings') or self._last_applied_settings != current_settings:
            self.apply_btn.setEnabled(True)
            self.apply_btn.setText("START LEMMATIZATION (Unsaved Changes)")
        else:
            self.apply_btn.setEnabled(False)
            self.apply_btn.setText("START LEMMATIZATION (Applied)")

    def get_current_settings(self):
        return {
            "do_lemma": self.do_lemma,
            "is_multi": self.is_multi,
            "clear_cache_on_start": self.clear_cache_on_start,
            "num_threads": self.num_threads
        }

    @Inputs.corpus
    def set_corpus(self, corpus):
        self.corpus = corpus
        if self.corpus is not None:
            self.log_activity(f"Received {len(self.corpus)} articles. Starting...")
            self.commit()
        else:
            self.log_activity("Data disconnected.")
            self.Outputs.corpus.send(None)
            self.apply_btn.setEnabled(False)
            self.apply_btn.setText("START LEMMATIZATION")

    def commit(self):
        if not self.corpus:
            return

        if self.worker and self.worker.isRunning():
            self.log_activity("Aborting previous process...")
            self.worker.stop()
            self.worker.terminate()
            self.worker.wait(1000)

        # Clear Cache if checked
        if self.clear_cache_on_start:
            from Addons.Czech_journals.utils import database
            try:
                database.init_db()
                conn = database.get_connection()
                c = conn.cursor()
                c.execute('UPDATE articles SET tagged_content = NULL')
                conn.commit()
                conn.close()
                self.log_activity("Cache successfully wiped before starting.")
            except Exception as e:
                self.log_activity(f"Failed to clear cache: {e}")
            
            # Uncheck it so it doesn't wipe again on next auto-run
            self.clear_cache_on_start = False

        self._last_applied_settings = self.get_current_settings()
        self.apply_btn.setEnabled(False)
        self.apply_btn.setText("START LEMMATIZATION (Applied)")
        self.progressBarInit()
        
        settings = {
            "do_lemma": self.do_lemma,
            "is_multi": self.is_multi,
            "num_threads": self.num_threads
        }
        
        self.worker = LemmatizerWorker(self.logic, self.corpus, settings)
        self.worker.progress.connect(self.progressBarSet)
        self.worker.finished.connect(self.on_finished)
        self.worker.error.connect(self.on_error)
        self.worker.start()

    def on_finished(self, result_corpus):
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
        QMessageBox.critical(self, "Error", err_msg)
