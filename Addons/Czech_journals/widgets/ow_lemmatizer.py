from AnyQt.QtCore import pyqtSignal, QThread
from Orange.widgets import widget, gui
from Orange.widgets.utils.signals import Input, Output
from orangecontrib.text.corpus import Corpus
from PyQt5.QtWidgets import QVBoxLayout

from Addons.Czech_journals.widgets.lemmatizer.main_tab import MainTab

class LemmatizerWorker(QThread):
    finished = pyqtSignal(object)
    error = pyqtSignal(str)
    progress = pyqtSignal(float)

    def __init__(self, tab_instance, corpus):
        super().__init__()
        self.tab_instance = tab_instance
        self.corpus = corpus
        self.is_stopped = False

    def stop(self):
        self.is_stopped = True
        self.tab_instance.should_stop = True
        if hasattr(self.tab_instance, 'current_pool') and self.tab_instance.current_pool:
            try:
                self.tab_instance.current_pool.terminate()
            except Exception:
                pass

    def run(self):
        try:
            self.tab_instance.should_stop = False
            result_corpus = self.tab_instance.perform_lemmatization(self.corpus, self.progress.emit)
            if not self.is_stopped:
                self.finished.emit(result_corpus)
        except Exception as e:
            self.error.emit(str(e))


class OWCzechLemmatizer(widget.OWWidget):
    name = "Czech Lemmatizer"
    description = "Runs Stanza NLP pipeline to extract lemmas and POS tags and caches them."
    icon = "corpus_cleaner/icons/corpus_cleaner.svg"  # Reusing the broom icon
    priority = 110
    category = "Czech Journals"
    help = "widgets/corpus_cleaner"

    class Inputs:
        corpus = Input("Corpus", Corpus)

    class Outputs:
        corpus = Output("Corpus", Corpus)

    want_main_area = False
    resizing_enabled = False

    def __init__(self):
        super().__init__()
        self.corpus = None
        self.worker = None
        
        self.setMinimumSize(400, 200)

        layout = QVBoxLayout()
        self.controlArea.layout().addLayout(layout)
        
        self.main_tab = MainTab(self)
        layout.addWidget(self.main_tab)
        
        self._pending_restart = False
        
        self.start_btn = gui.button(self.controlArea, self, "Start Lemmatization", callback=self.on_start_click)
        self.start_btn.setDisabled(True)
        
    def on_settings_changed(self):
        if self.worker and self.worker.isRunning():
            self.start_btn.setText("APPLY SETTINGS")
            self.start_btn.setStyleSheet("background-color: #f39c12; color: white; font-weight: bold; padding: 5px;")
            self.start_btn.setDisabled(False)

    def on_start_click(self):
        if self.worker and self.worker.isRunning():
            self.start_btn.setText("Aborting...")
            self.start_btn.setDisabled(True)
            self._pending_restart = True
            self.worker.stop()
            self.worker.terminate()
            self.worker.wait(1000)
            self.on_finished(None)
        else:
            self.start_btn.setText("Start Lemmatization")
            self.start_btn.setStyleSheet("")
            self.start_lemmatization()

    @Inputs.corpus
    def set_corpus(self, corpus):
        self.corpus = corpus
        if self.corpus is not None:
            self.start_btn.setDisabled(False)
            if self.main_tab.chk_autorun.isChecked():
                self.start_lemmatization()
        else:
            self.start_btn.setDisabled(True)
            self.Outputs.corpus.send(None)

    def start_lemmatization(self):
        if not self.corpus:
            return

        self.start_btn.setDisabled(True)
        self.progressBarInit()
        
        self.worker = LemmatizerWorker(self.main_tab, self.corpus)
        self.worker.progress.connect(self.update_progress)
        self.worker.finished.connect(self.on_finished)
        self.worker.error.connect(self.on_error)
        self.worker.start()

    def update_progress(self, value):
        self.progressBarSet(value)
        self.setStatusMessage(f"Processing... {int(value)}%")

    def on_finished(self, result_corpus):
        self.progressBarFinished()
        
        if self._pending_restart:
            self._pending_restart = False
            self.start_btn.setText("Start Lemmatization")
            self.start_btn.setStyleSheet("")
            self.start_lemmatization()
            return
            
        self.setStatusMessage("Lemmatization complete.")
        self.start_btn.setText("Start Lemmatization")
        self.start_btn.setStyleSheet("")
        self.start_btn.setDisabled(False)
        self.Outputs.corpus.send(result_corpus)

    def on_error(self, err_msg):
        self.progressBarFinished()
        self.setStatusMessage("Error occurred.")
        self.start_btn.setDisabled(False)
        from PyQt5.QtWidgets import QMessageBox
        QMessageBox.critical(self, "Error", err_msg)
