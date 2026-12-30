import os

from AnyQt.QtCore import Qt
from AnyQt.QtWidgets import QHBoxLayout, QPushButton, QProgressBar, QLabel

from Orange.widgets import gui
from Orange.widgets.widget import Input, Output, Msg
from Orange.widgets.settings import Setting
from Orange.data import Table, Domain, StringVariable
import numpy as np

from Addons.Czech_journals.widgets.core_ui import CzechJournalsTwoColumnWidget
from Addons.Czech_journals.utils.signals import Corpus
from Addons.Czech_journals.utils.corpus import detect_corpus_attributes
from Addons.Czech_journals.widgets.ner.workers import ModelDownloadWorker, NERInferenceWorker

from Addons.Czech_journals.utils.models import get_ner_model_path
from Addons.Czech_journals.widgets.common.download_worker import update_download_progress
from Addons.Czech_journals.widgets.common.style import P, style_combo, style_button_info, make_dot_icon

WIDGETS_DIR = os.path.dirname(os.path.abspath(__file__))
NAMETAG_PATH = get_ner_model_path("nametag")
ROBECZECH_PATH = get_ner_model_path("robeczech")



class OWCzechNER(CzechJournalsTwoColumnWidget):
    name = "NER Labeler"
    help = "widgets/ner_labeler"
    description = "Extracts named entities (Persons, Organizations, Locations, Miscellaneous) using NameTag 2 or Transformer NER."
    icon = "icons/ner_labeler.svg"
    priority = 32
    category = "Czech Journals"

    resizing_enabled = True
    width = 960
    height = 580

    model_idx = Setting(0, schema_only=True)
    model_key = Setting("", schema_only=True)
    extract_person = Setting(True, schema_only=True)
    extract_org = Setting(True, schema_only=True)
    extract_loc = Setting(True, schema_only=True)
    extract_misc = Setting(False, schema_only=True)
    lemmatize_entities = Setting(True, schema_only=True)
    is_multi = Setting(False, schema_only=True)
    num_threads = Setting(2, schema_only=True)

    class Warning(CzechJournalsTwoColumnWidget.Warning):
        no_text = Msg("Input lacks a recognized text column (e.g. 'full_content', 'filtered_content', 'body').")

    corpus_requirements = {"text": "required", "text_state": "raw"}

    class Inputs:
        data = Input("Corpus", Corpus) if Corpus else None

    class Outputs:
        corpus = Output("Corpus", Corpus, default=True) if Corpus else None
        named_entities_data = Output("Named Entities (Table)", Table)

    def __init__(self):
        super().__init__()
        self.resize(self.width, self.height)
        self.corpus = None
        self.worker = None
        self.downloader = None
        self._run_gen = 0

        self.engine_options = ["NameTag 2", "RobeCzech NER"]
        self.engine_keys = ["nametag", "robeczech"]
        if self.model_key in self.engine_keys:
            self.model_idx = self.engine_keys.index(self.model_key)
        else:
            if not (0 <= self.model_idx < len(self.engine_keys)):
                self.Warning.no_text("Saved NER model index was out of range; reset to default.")
                self.model_idx = 0
            self.model_key = self.engine_keys[self.model_idx]

        _, model_layout = self.add_sidebar_card("NER Model Selection")
        self.combo_engine = gui.comboBox(
            None, self, "model_idx", items=self.engine_options,
            sendSelectedValue=False, callback=self.on_engine_changed
        )
        style_combo(self.combo_engine)
        model_layout.addWidget(self.combo_engine)

        self.download_btn = QPushButton("Download Model")
        self.download_btn.setFixedHeight(32)
        style_button_info(self.download_btn, font_size=12)
        self.download_btn.clicked.connect(self.start_manual_download)
        self.download_btn.setVisible(False)
        model_layout.addWidget(self.download_btn)

        self.download_progress = QProgressBar()
        self.download_progress.setRange(0, 100)
        self.download_progress.setValue(0)
        self.download_progress.setVisible(False)
        model_layout.addWidget(self.download_progress)

        _, cats_layout = self.add_sidebar_card("Entity Types to Extract")
        for attr, lbl in (
            ("extract_person", "PERSON (Person)"),
            ("extract_org", "ORGANIZATION (Organization)"),
            ("extract_loc", "LOCATION (Location)"),
            ("extract_misc", "MISCELLANEOUS (Misc)"),
        ):
            cats_layout.addWidget(gui.checkBox(None, self, attr, lbl, callback=self.on_settings_changed))

        _, opts_layout = self.add_sidebar_card("Options & Performance")
        opts_layout.addWidget(gui.checkBox(None, self, "lemmatize_entities", "Normalise entities", callback=self.on_settings_changed))
        opts_layout.addWidget(gui.checkBox(None, self, "is_multi", "MULTITHREAD", callback=self.toggle_multithread))
        self.spin_threads = gui.spin(None, self, "num_threads", 1, 16, step=1, label="THREADS:")
        opts_layout.addWidget(self.spin_threads)
        self.toggle_multithread()

        self.controls_layout.addStretch(1)

        self.apply_btn = self.build_action_button("EXTRACT ENTITIES")
        self.apply_btn.clicked.connect(self.commit)
        self.set_sidebar_action_button(self.apply_btn)

        self.preview_panel = self.add_preview_tab("Outputs Preview")
        self.ensure_log_tab()

        self.check_initial_models()

    def _check_ner_status_inprocess(self, engine):
        import importlib.util
        from Addons.Czech_journals.utils.models import is_ner_model_available
        if engine == "nametag":
            if importlib.util.find_spec("ufal.nametag") is None:
                return "ERROR_IMPORT:ufal.nametag is not installed. Please run pip install ufal.nametag"
        else:
            if importlib.util.find_spec("torch") is None or importlib.util.find_spec("transformers") is None:
                return "ERROR_IMPORT:Missing dependencies: torch or transformers"
        return "EXISTS" if is_ner_model_available(engine) else "NOT_FOUND"

    def check_initial_models(self):
        try:
            out = self._check_ner_status_inprocess("nametag")
            if "NOT_FOUND" in out:
                self.log_activity("NameTag model missing. Click Download to install.")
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
        if 0 <= self.model_idx < len(self.engine_keys):
            self.model_key = self.engine_keys[self.model_idx]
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
            "lemmatize_entities": self.lemmatize_entities,
            "is_multi": self.is_multi,
            "num_threads": self.num_threads,
        }

    def update_model_status_ui(self):
        for idx, eng_key in enumerate(self.engine_keys):
            st = self._check_ner_status_inprocess(eng_key)
            self.combo_engine.setItemIcon(idx, make_dot_icon(P.EMERALD_500 if st == "EXISTS" else P.ACCENT))

        engine = self.engine_keys[self.model_idx]
        try:
            out = self._check_ner_status_inprocess(engine)
            if "EXISTS" in out:
                self.combo_engine.setToolTip(f"{engine} model ready locally")
                self.download_btn.setVisible(False)
            elif "NOT_FOUND" in out:
                self.combo_engine.setToolTip(f"{engine} model not downloaded")
                if engine == "robeczech":
                    self.download_btn.setText("Download RobeCzech NER")
                    self.download_btn.setVisible(True)
                else:
                    self.download_btn.setText("Download NameTag 2")
                    self.download_btn.setVisible(True)
            elif "ERROR_IMPORT" in out:
                msg = out.replace("ERROR_IMPORT:", "")
                self.combo_engine.setToolTip(f"Dependencies missing: {msg}")
                self.download_btn.setVisible(False)
        except Exception as e:
            self.combo_engine.setToolTip(f"Check error: {e}")
            self.log_activity(f"NER model check error: {e}")

    def start_manual_download(self):
        if self.downloader is not None and self.downloader.isRunning():
            self.log_activity("A model download is already in progress.")
            return
        engine = self.engine_keys[self.model_idx]
        self.download_btn.setEnabled(False)
        self.download_progress.setVisible(True)
        self.download_progress.setValue(0)
        self.log_activity(f"Downloading {engine} model in background...")

        self.downloader = ModelDownloadWorker(engine)
        self.downloader.progress.connect(
            lambda v, bar=self.download_progress: update_download_progress(bar, v)
        )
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

    def _stop_running_worker(self):
        self._run_gen += 1
        worker = self.worker
        self.worker = None
        if worker:
            for sig in (worker.progress, worker.finished, worker.error):
                try:
                    sig.disconnect()
                except Exception:
                    pass
            if worker.isRunning():
                self.log_activity("Stopping previous extraction process...")
                worker.stop()
                if not worker.wait(500):
                    worker.terminate()
                    worker.wait(500)
            if not getattr(self, "_is_deleted", False):
                self.progressBarFinished()

    @Inputs.data
    def set_data(self, data):
        self._stop_running_worker()
        self.corpus = data
        self.Warning.no_text.clear()
        self.Error.processing_error.clear()
        self.Error.worker_failed.clear()
        if not self.validate_corpus():
            self.apply_btn.setEnabled(False)
            self.apply_btn.setText("EXTRACT ENTITIES")
            return
        self.log_activity(f"Received {len(self.corpus)} articles for NER. Starting...")
        self.commit()

    def commit(self):
        if not self.validate_corpus():
            return

        engine = self.engine_keys[self.model_idx]

        if "EXISTS" not in self._check_ner_status_inprocess(engine):
            self.Error.missing_upstream(f"Selected NER model '{engine}' is not downloaded. Click Download Model first.")
            self.log_activity(f"[C-14] Selected model '{engine}' is not ready. Please download first.")
            self._clear_outputs()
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
            self.Warning.missing_upstream("No entity categories selected; select at least one category.")
            self.log_activity("[C-12] No entity categories selected.")
            self._clear_outputs()
            return

        self._last_applied_settings = self.get_current_settings()
        self.apply_btn.setEnabled(False)
        self.apply_btn.setText("EXTRACT ENTITIES")

        self._stop_running_worker()
        gen = self._run_gen
        self.progressBarInit()

        threads = self.num_threads if self.is_multi else 1
        self.worker = NERInferenceWorker(
            self.corpus,
            engine,
            enabled_cats,
            self.lemmatize_entities,
            threads
        )
        self.worker.progress.connect(lambda v, g=gen: self.progressBarSet(v) if not getattr(self, "_is_deleted", False) and g == self._run_gen else None)
        self.worker.log_msg.connect(self.log_activity)
        self.worker.finished.connect(lambda nc, g=gen: self.on_worker_finished(nc, g))
        self.worker.error.connect(lambda msg, g=gen: self.on_worker_error(msg, g))
        self.worker.start()

    def on_worker_finished(self, new_corpus, gen=None):
        if getattr(self, "_is_deleted", False) or (gen is not None and gen != self._run_gen):
            return
        self.progressBarFinished()
        self.apply_btn.setEnabled(True)
        self.apply_btn.setText("EXTRACT ENTITIES")
        if new_corpus:
            self.log_activity(f"NER extraction complete! Enriched {len(new_corpus)} documents.")
            self.preview_panel.set_table(
                new_corpus,
                priority_cols=["title", "NER_PER", "NER_ORG", "NER_LOC", "NER_MISC"],
            )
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
        else:
            self.preview_panel.clear("NER finished with no output.")
            self.log_activity("NER finished with no output.")
            self.Outputs.corpus.send(None)
            self.Outputs.named_entities_data.send(None)

    def on_worker_error(self, message, gen=None):
        if getattr(self, "_is_deleted", False) or (gen is not None and gen != self._run_gen):
            return
        self.progressBarFinished()
        self.apply_btn.setEnabled(True)
        self.log_activity(f"ERROR: {message}")
        self.Outputs.corpus.send(None)
        self.Outputs.named_entities_data.send(None)
        self.Error.processing_error(f"NER extraction error: {message}")
