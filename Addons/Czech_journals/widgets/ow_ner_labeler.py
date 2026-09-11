import os
import sys
import subprocess

from AnyQt.QtWidgets import QMessageBox, QPushButton, QProgressBar, QLabel

from Orange.widgets import gui
from Orange.widgets.widget import Input, Output
from Orange.widgets.settings import Setting
from Orange.data import Table, Domain, StringVariable
import numpy as np

try:
    from orangecontrib.text.corpus import Corpus
except ImportError:
    Corpus = None

from Addons.Czech_journals.widgets.core_ui import CzechJournalsBaseWidget
from Addons.Czech_journals.widgets.ner.workers import ModelDownloadWorker, NERInferenceWorker

from Addons.Czech_journals.utils.models import get_ner_model_path

WIDGETS_DIR = os.path.dirname(os.path.abspath(__file__))
NAMETAG_PATH = get_ner_model_path("nametag")
ROBECZECH_PATH = get_ner_model_path("robeczech")



class OWCzechNER(CzechJournalsBaseWidget):
    name = "NER Labeler"
    help = "widgets/ner_labeler"
    description = "Extracts named entities (Persons, Organizations, Locations, Miscellaneous) using NameTag 2 or Transformer NER."
    icon = "icons/ner_labeler.svg"
    priority = 32
    category = "Czech Journals"

    want_main_area = False
    resizing_enabled = False
    width = 750
    height = 540

    model_idx = Setting(0)
    extract_person = Setting(True)
    extract_org = Setting(True)
    extract_loc = Setting(True)
    extract_misc = Setting(False)
    lemmatize_entities = Setting(True)
    clear_article_cache = Setting(False)
    clear_word_cache = Setting(False)
    is_multi = Setting(False)
    num_threads = Setting(2)

    class Inputs:
        data = Input("Corpus", Corpus) if Corpus else None

    class Outputs:
        corpus = Output("Corpus", Corpus) if Corpus else None
        named_entities_data = Output("Named Entities Data", Table)

    def __init__(self):
        super().__init__()
        self.corpus = None
        self.worker = None
        self.downloader = None

        self.engine_options = ["NameTag 2", "RobeCzech NER"]
        self.engine_keys = ["nametag", "robeczech"]

        box_model = gui.widgetBox(self.controls_panel, "NER Model Selection")

        self.combo_engine = gui.comboBox(
            box_model, self, "model_idx", items=self.engine_options,
            label="Engine:", sendSelectedValue=False, callback=self.on_engine_changed
        )

        self.status_lbl = QLabel("Checking model status...")
        self.status_lbl.setStyleSheet("color: #777; font-size: 11px; padding: 4px 0;")
        box_model.layout().addWidget(self.status_lbl)

        self.download_btn = QPushButton("Download Model")
        self.download_btn.setStyleSheet("background-color: #2b5797; color: white; padding: 6px; border-radius: 4px; font-weight: bold;")
        self.download_btn.clicked.connect(self.start_manual_download)
        self.download_btn.setVisible(False)
        box_model.layout().addWidget(self.download_btn)

        self.download_progress = QProgressBar()
        self.download_progress.setRange(0, 100)
        self.download_progress.setValue(0)
        self.download_progress.setVisible(False)
        box_model.layout().addWidget(self.download_progress)

        box_cats = gui.widgetBox(self.controls_panel, "Entity Types to Extract")
        gui.checkBox(box_cats, self, "extract_person", "PERSON (Person)", callback=self.on_settings_changed)
        gui.checkBox(box_cats, self, "extract_org", "ORGANIZATION (Organization)", callback=self.on_settings_changed)
        gui.checkBox(box_cats, self, "extract_loc", "LOCATION (Location)", callback=self.on_settings_changed)
        gui.checkBox(box_cats, self, "extract_misc", "MISCELLANEOUS (Misc)", callback=self.on_settings_changed)

        box_opts = gui.widgetBox(self.controls_panel, "Options & Performance")
        gui.checkBox(box_opts, self, "lemmatize_entities", "Normalise entities", callback=self.on_settings_changed)
        gui.checkBox(box_opts, self, "clear_article_cache", "Clear NER article cache", callback=self.on_settings_changed)
        gui.checkBox(box_opts, self, "clear_word_cache", "Wipe word cache", callback=self.on_settings_changed)
        gui.checkBox(box_opts, self, "is_multi", "MULTITHREAD", callback=self.toggle_multithread)
        self.spin_threads = gui.spin(
            box_opts, self, "num_threads", 1, 16, step=1,
            label="THREADS:", callback=self.on_settings_changed
        )
        self.toggle_multithread()

        self.controls_layout.addSpacing(15)

        self.apply_btn = self.build_action_button("EXTRACT ENTITIES")
        self.apply_btn.clicked.connect(self.commit)
        self.controls_layout.addWidget(self.apply_btn)

        self.controls_layout.addStretch()

        self.check_initial_models()

    def check_initial_models(self):
        checker_script = os.path.join(WIDGETS_DIR, "ner", "ner_model_checker.py")
        try:
            res = subprocess.run([sys.executable, checker_script, "check", "nametag"], capture_output=True, text=True)
            out = res.stdout.strip()
            if "NOT_FOUND" in out:
                self.log_activity("NameTag model missing. Downloading automatically on startup...")
                self.downloader = ModelDownloadWorker("nametag")
                self.downloader.log_msg.connect(self.log_activity)
                self.downloader.finished.connect(self.on_startup_download_finished)
                self.downloader.start()
            elif "EXISTS" in out:
                self.log_activity("NameTag 2 model ready locally.")
            elif "ERROR_IMPORT" in out:
                self.log_activity("Warning: ufal.nametag not installed.")
        except Exception as e:
            self.log_activity(f"Initial check exception: {e}")

        self.update_model_status_ui()

    def on_startup_download_finished(self, engine, success):
        if success:
            self.log_activity(f"{engine} auto-download complete.")
        else:
            self.log_activity(f"Failed to auto-download {engine}.")
        self.update_model_status_ui()

    def on_engine_changed(self):
        self.update_model_status_ui()
        self.on_settings_changed()

    def toggle_multithread(self):
        self.spin_threads.setEnabled(self.is_multi)
        self.on_settings_changed()

    def on_settings_changed(self):
        if not self.corpus:
            return
        current_settings = self.get_current_settings()
        if not hasattr(self, '_last_applied_settings') or self._last_applied_settings != current_settings:
            self.apply_btn.setEnabled(True)
            self.apply_btn.setText("EXTRACT ENTITIES")
        else:
            self.apply_btn.setEnabled(False)
            self.apply_btn.setText("EXTRACT ENTITIES")

    def get_current_settings(self):
        return {
            "model_idx": self.model_idx,
            "extract_person": self.extract_person,
            "extract_org": self.extract_org,
            "extract_loc": self.extract_loc,
            "extract_misc": self.extract_misc,
            "lemmatize_entities": self.lemmatize_entities,
            "clear_article_cache": self.clear_article_cache,
            "clear_word_cache": self.clear_word_cache,
            "is_multi": self.is_multi,
            "num_threads": self.num_threads
        }

    def update_model_status_ui(self):
        engine = self.engine_keys[self.model_idx]
        checker_script = os.path.join(WIDGETS_DIR, "ner", "ner_model_checker.py")
        try:
            res = subprocess.run([sys.executable, checker_script, "check", engine], capture_output=True, text=True)
            out = res.stdout.strip()
            if "EXISTS" in out:
                self.status_lbl.setText('<span style="color: #4CAF50; font-size: 13px;">●</span> Model ready locally')
                self.status_lbl.setStyleSheet("font-size: 11px; font-weight: 500; padding: 4px 0;")
                self.download_btn.setVisible(False)
            elif "NOT_FOUND" in out:
                self.status_lbl.setText('<span style="color: #F44336; font-size: 13px;">●</span> Model not downloaded')
                self.status_lbl.setStyleSheet("font-size: 11px; font-weight: 500; padding: 4px 0;")
                if engine == "robeczech":
                    self.download_btn.setText("Download RobeCzech NER")
                    self.download_btn.setVisible(True)
                else:
                    self.download_btn.setText("Download NameTag 2")
                    self.download_btn.setVisible(True)
            elif "ERROR_IMPORT" in out:
                msg = out.replace("ERROR_IMPORT:", "")
                self.status_lbl.setText(f'<span style="color: #F44336; font-size: 13px;">●</span> Dependencies missing: {msg}')
                self.status_lbl.setStyleSheet("font-size: 10px; padding: 4px 0;")
                self.download_btn.setVisible(False)
        except Exception as e:
            self.status_lbl.setText(f'<span style="color: #F44336; font-size: 13px;">●</span> Check error: {e}')
            self.status_lbl.setStyleSheet("font-size: 11px; padding: 4px 0;")

    def start_manual_download(self):
        engine = self.engine_keys[self.model_idx]
        self.download_btn.setEnabled(False)
        self.download_progress.setVisible(True)
        self.download_progress.setValue(0)
        self.status_lbl.setText(f'<span style="color: #2196F3; font-size: 13px;">●</span> Downloading {engine} model in background...')

        self.downloader = ModelDownloadWorker(engine)
        self.downloader.progress.connect(self.download_progress.setValue)
        self.downloader.log_msg.connect(self.log_activity)
        self.downloader.finished.connect(self.on_manual_download_finished)
        self.downloader.start()

    def on_manual_download_finished(self, engine, success):
        self.download_btn.setEnabled(True)
        self.download_progress.setVisible(False)
        if success:
            self.log_activity(f"Download of {engine} finished successfully!")
            if self.corpus:
                self.commit()
        else:
            self.log_activity(f"Download of {engine} failed.")
        self.update_model_status_ui()

    @Inputs.data
    def set_data(self, data):
        self.corpus = data
        if self.corpus is not None:
            self.log_activity(f"Received {len(self.corpus)} articles for NER. Starting...")
            self.commit()
        else:
            self.log_activity("Data disconnected.")
            self.Outputs.corpus.send(None)
            self.Outputs.named_entities_data.send(None)
            self.apply_btn.setEnabled(False)
            self.apply_btn.setText("EXTRACT ENTITIES")

    def commit(self):
        if self.corpus is None:
            self.Outputs.corpus.send(None)
            self.Outputs.named_entities_data.send(None)
            return

        engine = self.engine_keys[self.model_idx]

        checker_script = os.path.join(WIDGETS_DIR, "ner", "ner_model_checker.py")
        res = subprocess.run([sys.executable, checker_script, "check", engine], capture_output=True, text=True)
        if "EXISTS" not in res.stdout:
            self.log_activity(f"Selected model '{engine}' is not ready. Please download first.")
            return

        enabled_cats = []
        if self.extract_person:
            enabled_cats.append("PERSON")
        if self.extract_org:
            enabled_cats.append("ORGANIZATION")
        if self.extract_loc:
            enabled_cats.append("LOCATION")
        if self.extract_misc:
            enabled_cats.append("MISC")

        if not enabled_cats:
            self.log_activity("No entity categories selected.")
            return

        clear_article = self.clear_article_cache
        clear_word = self.clear_word_cache
        self.clear_article_cache = False
        self.clear_word_cache = False

        self._last_applied_settings = self.get_current_settings()
        self.apply_btn.setEnabled(False)
        self.apply_btn.setText("EXTRACT ENTITIES")

        if self.worker and self.worker.isRunning():
            self.log_activity("Stopping previous extraction process...")
            self.worker.stop()
            self.worker.wait()

        self.progressBarInit()

        threads = self.num_threads if self.is_multi else 1
        self.worker = NERInferenceWorker(
            self.corpus,
            engine,
            enabled_cats,
            self.lemmatize_entities,
            threads,
            clear_article,
            clear_word
        )
        self.worker.progress.connect(self.progressBarSet)
        self.worker.log_msg.connect(self.log_activity)
        self.worker.finished.connect(self.on_worker_finished)
        self.worker.error.connect(self.on_worker_error)
        self.worker.start()

    def on_worker_finished(self, new_corpus):
        self.progressBarFinished()
        self.apply_btn.setEnabled(True)
        self.apply_btn.setText("EXTRACT ENTITIES")
        if new_corpus:
            self.log_activity(f"NER extraction complete! Enriched {len(new_corpus)} documents.")
            self.Outputs.corpus.send(new_corpus)

            meta_names = [m.name for m in new_corpus.domain.metas]
            url_idx = meta_names.index("url") if "url" in meta_names else -1
            per_idx = meta_names.index("NER_PER") if "NER_PER" in meta_names else -1
            org_idx = meta_names.index("NER_ORG") if "NER_ORG" in meta_names else -1
            loc_idx = meta_names.index("NER_LOC") if "NER_LOC" in meta_names else -1
            misc_idx = meta_names.index("NER_MISC") if "NER_MISC" in meta_names else -1

            var_url = StringVariable("url")
            var_per = StringVariable("NER_PER")
            var_org = StringVariable("NER_ORG")
            var_loc = StringVariable("NER_LOC")
            var_misc = StringVariable("NER_MISC")

            table_domain = Domain([], metas=[var_url, var_per, var_org, var_loc, var_misc])
            N = len(new_corpus)
            table_metas = np.empty((N, 5), dtype=object)

            for i in range(N):
                table_metas[i, 0] = str(new_corpus.metas[i, url_idx]) if url_idx >= 0 else ""
                table_metas[i, 1] = str(new_corpus.metas[i, per_idx]) if per_idx >= 0 else ""
                table_metas[i, 2] = str(new_corpus.metas[i, org_idx]) if org_idx >= 0 else ""
                table_metas[i, 3] = str(new_corpus.metas[i, loc_idx]) if loc_idx >= 0 else ""
                table_metas[i, 4] = str(new_corpus.metas[i, misc_idx]) if misc_idx >= 0 else ""

            entities_table = Table.from_numpy(table_domain, np.empty((N, 0)), metas=table_metas)
            self.Outputs.named_entities_data.send(entities_table)
        else:
            self.log_activity("NER finished with no output.")
            self.Outputs.named_entities_data.send(None)

    def on_worker_error(self, message):
        self.progressBarFinished()
        self.apply_btn.setEnabled(True)
        self.log_activity(f"ERROR: {message}")
        QMessageBox.critical(self, "NER Extraction Error", f"An error occurred during NER extraction:\n\n{message}")
