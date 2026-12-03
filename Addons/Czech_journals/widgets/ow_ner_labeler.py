import os
import sys
import json
import hashlib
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
from Addons.Czech_journals.utils.signals import NERConfig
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

    model_idx = Setting(0, schema_only=True)
    extract_person = Setting(True, schema_only=True)
    extract_org = Setting(True, schema_only=True)
    extract_loc = Setting(True, schema_only=True)
    extract_misc = Setting(False, schema_only=True)
    lemmatize_entities = Setting(True, schema_only=True)
    is_multi = Setting(False, schema_only=True)
    num_threads = Setting(2, schema_only=True)

    class Inputs:
        data = Input("Corpus", Corpus) if Corpus else None

    class Outputs:
        corpus = Output("Corpus", Corpus, default=True) if Corpus else None
        named_entities_data = Output("Named Entities Data", Table)
        ner_config = Output("NER Config", NERConfig, auto_summary=False)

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
        gui.checkBox(box_opts, self, "is_multi", "MULTITHREAD", callback=self.toggle_multithread)
        self.spin_threads = gui.spin(
            box_opts, self, "num_threads", 1, 16, step=1,
            label="THREADS:"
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
            "lemmatize_entities": self.lemmatize_entities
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
            self.Outputs.ner_config.send(None)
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
            threads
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

            N = len(new_corpus)
            col_candidates = [
                ("url", url_idx),
                ("NER_PER", per_idx),
                ("NER_ORG", org_idx),
                ("NER_LOC", loc_idx),
                ("NER_MISC", misc_idx)
            ]

            active_cols = []
            for col_name, col_idx in col_candidates:
                if col_name == "url":
                    active_cols.append((col_name, col_idx))
                    continue
                if col_idx >= 0:
                    has_val = False
                    for i in range(N):
                        v = str(new_corpus.metas[i, col_idx]).strip()
                        if v and v not in ("[]", "nan", "None", "?"):
                            has_val = True
                            break
                    if has_val:
                        active_cols.append((col_name, col_idx))

            table_metas_vars = [StringVariable(name) for name, _ in active_cols]
            table_domain = Domain([], metas=table_metas_vars)
            table_metas = np.empty((N, len(active_cols)), dtype=object)

            for col_pos, (_, col_idx) in enumerate(active_cols):
                for i in range(N):
                    table_metas[i, col_pos] = str(new_corpus.metas[i, col_idx]) if col_idx >= 0 else ""

            entities_table = Table.from_numpy(table_domain, np.empty((N, 0)), metas=table_metas)
            self.Outputs.named_entities_data.send(entities_table)

            engine = self.engine_keys[self.model_idx]
            model_cfg_str = json.dumps({"engine": engine, "normalized": self.lemmatize_entities, "v": 2}, ensure_ascii=False, sort_keys=True)
            model_hash = hashlib.md5(model_cfg_str.encode('utf-8')).hexdigest()
            self.Outputs.ner_config.send(NERConfig({
                "engine": engine,
                "engine_name": self.engine_options[self.model_idx],
                "model_hash": model_hash,
                "extract_person": self.extract_person,
                "extract_org": self.extract_org,
                "extract_loc": self.extract_loc,
                "extract_misc": self.extract_misc,
                "lemmatize_entities": self.lemmatize_entities,
                "num_threads": self.num_threads if self.is_multi else 1
            }))
        else:
            self.log_activity("NER finished with no output.")
            self.Outputs.named_entities_data.send(None)
            self.Outputs.ner_config.send(None)

    def on_worker_error(self, message):
        self.progressBarFinished()
        self.apply_btn.setEnabled(True)
        self.log_activity(f"ERROR: {message}")
        self.Error.processing_error(f"NER extraction error: {message}")

    def onDeleteWidget(self):
        self.stop_worker("worker")
        self.stop_worker("downloader")
        super().onDeleteWidget()
