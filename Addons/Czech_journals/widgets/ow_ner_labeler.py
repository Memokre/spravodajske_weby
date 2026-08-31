import os
import sys
import json
import traceback
import subprocess
import numpy as np

from AnyQt.QtCore import pyqtSignal, QThread, Qt
from AnyQt.QtWidgets import QMessageBox, QPushButton, QProgressBar, QLabel

from Orange.widgets import gui
from Orange.widgets.widget import Input, Output
from Orange.widgets.settings import Setting
from Orange.data import StringVariable, Domain, Table

try:
    from orangecontrib.text.corpus import Corpus
except ImportError:
    Corpus = None

from Addons.Czech_journals.widgets.core_ui import CzechJournalsBaseWidget

WIDGETS_DIR = os.path.dirname(os.path.abspath(__file__))
ADDON_ROOT = os.path.abspath(os.path.join(WIDGETS_DIR, '..'))
NER_MODELS_DIR = os.path.join(ADDON_ROOT, "DATA", "models", "NER")

NAMETAG_PATH = os.path.join(NER_MODELS_DIR, "nametag", "czech-cnec2.0-140304.ner")
ROBECZECH_PATH = os.path.join(NER_MODELS_DIR, "robeczech_ner")


class ModelDownloadWorker(QThread):
    progress = pyqtSignal(int)
    log_msg = pyqtSignal(str)
    finished = pyqtSignal(str, bool)

    def __init__(self, engine):
        super().__init__()
        self.engine = engine

    def run(self):
        checker_script = os.path.join(WIDGETS_DIR, "ner", "ner_model_checker.py")
        cmd = [sys.executable, checker_script, "download", self.engine]
        try:
            self.log_msg.emit(f"Starting download for {self.engine} model...")
            process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            for line in iter(process.stdout.readline, ''):
                line = line.strip()
                if not line:
                    continue
                if line.startswith("PROGRESS:"):
                    try:
                        p_val = int(line.split(":", 1)[1])
                        self.progress.emit(p_val)
                    except ValueError:
                        pass
                elif line == "SUCCESS":
                    self.log_msg.emit(f"{self.engine} model downloaded successfully.")
                    self.finished.emit(self.engine, True)
                    return
                elif line.startswith("ERROR_"):
                    self.log_msg.emit(f"Download error: {line}")
                    self.finished.emit(self.engine, False)
                    return
                else:
                    self.log_msg.emit(line)
            process.wait()
            if process.returncode == 0:
                self.finished.emit(self.engine, True)
            else:
                self.finished.emit(self.engine, False)
        except Exception as e:
            self.log_msg.emit(f"Subprocess download exception: {e}")
            self.finished.emit(self.engine, False)


class NERInferenceWorker(QThread):
    progress = pyqtSignal(float)
    log_msg = pyqtSignal(str)
    finished = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, corpus, engine, enabled_cats, lemmatize_entities=True, num_threads=1, clear_cache_on_start=False):
        super().__init__()
        self.corpus = corpus
        self.engine = engine
        self.enabled_cats = enabled_cats
        self.lemmatize_entities = lemmatize_entities
        self.num_threads = num_threads
        self.clear_cache_on_start = clear_cache_on_start
        self.is_stopped = False

    def stop(self):
        self.is_stopped = True

    def run(self):
        try:
            if not self.corpus:
                self.finished.emit(None)
                return

            self.progress.emit(5)
            total = len(self.corpus)

            from Addons.Czech_journals.utils import database

            if self.clear_cache_on_start:
                try:
                    database.init_db()
                    conn = database.get_connection()
                    c = conn.cursor()
                    c.execute("UPDATE articles SET ner_per = NULL, ner_org = NULL, ner_loc = NULL, ner_misc = NULL, ner_config = NULL")
                    conn.commit()
                    conn.close()
                    self.log_msg.emit("NER cache wiped.")
                except Exception as e:
                    self.log_msg.emit(f"Failed to clear cache: {e}")

            target_config = json.dumps({"engine": self.engine, "normalized": self.lemmatize_entities}, ensure_ascii=False, sort_keys=True)

            meta_names = [m.name for m in self.corpus.domain.metas]
            full_idx = meta_names.index("full_content") if "full_content" in meta_names else -1
            title_idx = meta_names.index("title") if "title" in meta_names else -1
            url_idx = meta_names.index("url") if "url" in meta_names else -1
            cfg_idx = meta_names.index("NER_CONFIG") if "NER_CONFIG" in meta_names else (meta_names.index("ner_config") if "ner_config" in meta_names else -1)
            per_idx = meta_names.index("NER_PER") if "NER_PER" in meta_names else -1
            org_idx = meta_names.index("NER_ORG") if "NER_ORG" in meta_names else -1
            loc_idx = meta_names.index("NER_LOC") if "NER_LOC" in meta_names else -1
            misc_idx = meta_names.index("NER_MISC") if "NER_MISC" in meta_names else -1

            urls = [str(self.corpus.metas[i, url_idx]) if url_idx >= 0 else "" for i in range(total)]
            db_cache = {}
            if not self.clear_cache_on_start:
                try:
                    database.init_db()
                    conn = database.get_connection()
                    c = conn.cursor()
                    valid_urls = [u for u in urls if u]
                    for chunk_start in range(0, len(valid_urls), 500):
                        chunk = valid_urls[chunk_start:chunk_start + 500]
                        placeholders = ','.join(['?'] * len(chunk))
                        c.execute(f"SELECT url, ner_per, ner_org, ner_loc, ner_misc, ner_config FROM articles WHERE url IN ({placeholders})", chunk)
                        for row in c.fetchall():
                            db_cache[row['url']] = dict(row)
                    conn.close()
                except Exception:
                    pass

            cached_results = {}
            to_infer = []
            for i in range(total):
                if self.is_stopped:
                    return

                url = urls[i]
                db_row = db_cache.get(url)
                in_row_config = str(self.corpus.metas[i, cfg_idx]) if cfg_idx >= 0 else ""

                if not self.clear_cache_on_start and in_row_config == target_config and per_idx >= 0:
                    cached_results[i] = {
                        "NER_PER": str(self.corpus.metas[i, per_idx]) if per_idx >= 0 else "",
                        "NER_ORG": str(self.corpus.metas[i, org_idx]) if org_idx >= 0 else "",
                        "NER_LOC": str(self.corpus.metas[i, loc_idx]) if loc_idx >= 0 else "",
                        "NER_MISC": str(self.corpus.metas[i, misc_idx]) if misc_idx >= 0 else ""
                    }
                elif not self.clear_cache_on_start and db_row and db_row.get("ner_config") == target_config:
                    cached_results[i] = {
                        "NER_PER": db_row.get("ner_per") or "",
                        "NER_ORG": db_row.get("ner_org") or "",
                        "NER_LOC": db_row.get("ner_loc") or "",
                        "NER_MISC": db_row.get("ner_misc") or ""
                    }
                else:
                    text_parts = []
                    if title_idx >= 0:
                        t_val = self.corpus.metas[i, title_idx]
                        if t_val and not (isinstance(t_val, float) and np.isnan(t_val)):
                            text_parts.append(str(t_val))
                    if full_idx >= 0:
                        f_val = self.corpus.metas[i, full_idx]
                        if f_val and not (isinstance(f_val, float) and np.isnan(f_val)):
                            text_parts.append(str(f_val))

                    doc_text = " ".join(text_parts)
                    to_infer.append({"id": i, "text": doc_text, "url": url})

            results_map = {}
            if to_infer:
                self.log_msg.emit(f"Found {len(cached_results)} cached articles. Extracting entities for {len(to_infer)} articles...")
                model_path = NAMETAG_PATH if self.engine == "nametag" else ROBECZECH_PATH

                temp_in = os.path.join(WIDGETS_DIR, "temp_ner_in.json")
                temp_out = os.path.join(WIDGETS_DIR, "temp_ner_out.json")

                with open(temp_in, 'w', encoding='utf-8') as f:
                    json.dump(to_infer, f, ensure_ascii=False)

                worker_script = os.path.join(WIDGETS_DIR, "ner", "ner_worker.py")
                cats_arg = ",".join(self.enabled_cats)
                cmd = [sys.executable, worker_script, self.engine, model_path, temp_in, temp_out, cats_arg, str(self.lemmatize_entities), str(self.num_threads)]

                process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

                for line in iter(process.stdout.readline, ''):
                    if self.is_stopped:
                        process.terminate()
                        return
                    line = line.strip()
                    if not line:
                        continue
                    if line.startswith("PROGRESS_NER:") or line.startswith("PROGRESS:"):
                        try:
                            prog_str = line.split(":", 1)[1]
                            curr, tot = prog_str.split("/")
                            fraction = float(curr) / float(tot)
                            if self.lemmatize_entities:
                                self.progress.emit(5 + fraction * 45)
                            else:
                                self.progress.emit(5 + fraction * 90)
                        except Exception:
                            pass
                    elif line.startswith("PROGRESS_NORM:"):
                        try:
                            prog_str = line.split(":", 1)[1]
                            curr, tot = prog_str.split("/")
                            fraction = float(curr) / float(tot)
                            self.progress.emit(50 + fraction * 45)
                        except Exception:
                            pass
                    elif line.startswith("LOG:"):
                        self.log_msg.emit(line[4:])

                process.wait()
                if process.returncode != 0:
                    stderr_out = process.stderr.read()
                    raise RuntimeError(f"NER inference worker failed:\n{stderr_out}")

                with open(temp_out, 'r', encoding='utf-8') as f:
                    inferred_results = json.load(f)

                try:
                    os.remove(temp_in)
                    os.remove(temp_out)
                except Exception:
                    pass

                for res in inferred_results:
                    results_map[res["id"]] = res

                db_records = []
                for item in to_infer:
                    item_id = item["id"]
                    url_val = item["url"]
                    res = results_map.get(item_id, {})
                    db_records.append({
                        "url": url_val,
                        "ner_per": res.get("NER_PER", ""),
                        "ner_org": res.get("NER_ORG", ""),
                        "ner_loc": res.get("NER_LOC", ""),
                        "ner_misc": res.get("NER_MISC", ""),
                        "ner_config": target_config
                    })
                database.update_articles_ner_batch(db_records)
            else:
                self.log_msg.emit(f"All {total} articles loaded from cache with matching config.")

            self.progress.emit(95)

            var_person = StringVariable("NER_PER")
            var_org = StringVariable("NER_ORG")
            var_loc = StringVariable("NER_LOC")
            var_misc = StringVariable("NER_MISC")
            var_config = StringVariable("NER_CONFIG")

            existing_metas = list(self.corpus.domain.metas)
            existing_metas = [m for m in existing_metas if m.name not in ("entities_person", "entities_org", "entities_loc", "entities_misc", "entities_json", "ner_per", "ner_org", "ner_loc", "ner_misc", "ner_config")]

            for v in [var_person, var_org, var_loc, var_misc, var_config]:
                if v not in existing_metas:
                    existing_metas.append(v)

            new_domain = Domain(
                self.corpus.domain.attributes,
                self.corpus.domain.class_vars,
                tuple(existing_metas)
            )

            new_metas = np.zeros((total, len(new_domain.metas)), dtype=object)
            for old_idx, meta in enumerate(self.corpus.domain.metas):
                if meta in new_domain.metas:
                    target_idx = new_domain.metas.index(meta)
                    new_metas[:, target_idx] = self.corpus.metas[:, old_idx]

            idx_person = new_domain.metas.index(var_person)
            idx_org = new_domain.metas.index(var_org)
            idx_loc = new_domain.metas.index(var_loc)
            idx_misc = new_domain.metas.index(var_misc)
            idx_config = new_domain.metas.index(var_config)

            for i in range(total):
                if i in cached_results:
                    res = cached_results[i]
                else:
                    res = results_map.get(i, {})
                new_metas[i, idx_person] = res.get("NER_PER", "")
                new_metas[i, idx_org] = res.get("NER_ORG", "")
                new_metas[i, idx_loc] = res.get("NER_LOC", "")
                new_metas[i, idx_misc] = res.get("NER_MISC", "")
                new_metas[i, idx_config] = target_config

            new_corpus = Table.from_numpy(
                new_domain,
                self.corpus.X,
                self.corpus.Y,
                new_metas,
                self.corpus.W
            )

            if Corpus:
                try:
                    new_corpus = Corpus.from_table(new_domain, new_corpus)
                    if hasattr(self.corpus, 'tokens'):
                        new_corpus.tokens = self.corpus.tokens
                except Exception:
                    pass

            self.progress.emit(100)
            self.finished.emit(new_corpus)

        except Exception as e:
            traceback.print_exc()
            self.error.emit(str(e))


class OWCzechNER(CzechJournalsBaseWidget):
    name = "NER Labeler"
    help = "widgets/ner_labeler"
    description = "Extracts named entities (Persons, Organizations, Locations, Miscellaneous) using NameTag 2 or Transformer NER."
    icon = "icons/ner_labeler.svg"
    priority = 35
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
    clear_cache_on_start = Setting(False)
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
        gui.checkBox(box_opts, self, "clear_cache_on_start", "Clear cache on start", callback=self.on_settings_changed)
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
            self.apply_btn.setText("EXTRACT ENTITIES (Unsaved Changes)")
        else:
            self.apply_btn.setEnabled(False)
            self.apply_btn.setText("EXTRACT ENTITIES (Applied)")

    def get_current_settings(self):
        return {
            "model_idx": self.model_idx,
            "extract_person": self.extract_person,
            "extract_org": self.extract_org,
            "extract_loc": self.extract_loc,
            "extract_misc": self.extract_misc,
            "lemmatize_entities": self.lemmatize_entities,
            "clear_cache_on_start": self.clear_cache_on_start,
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
                self.status_lbl.setText("Status: [Ready] Model files available locally.")
                self.status_lbl.setStyleSheet("color: #2e7d32; font-weight: bold; font-size: 11px;")
                self.download_btn.setVisible(False)
            elif "NOT_FOUND" in out:
                self.status_lbl.setText("Status: [Not Downloaded] Model files missing.")
                self.status_lbl.setStyleSheet("color: #d32f2f; font-weight: bold; font-size: 11px;")
                if engine == "robeczech":
                    self.download_btn.setText("Download RobeCzech NER")
                    self.download_btn.setVisible(True)
                else:
                    self.download_btn.setText("Download NameTag 2")
                    self.download_btn.setVisible(True)
            elif "ERROR_IMPORT" in out:
                msg = out.replace("ERROR_IMPORT:", "")
                self.status_lbl.setText(f"Status: [Missing Dependencies] {msg}")
                self.status_lbl.setStyleSheet("color: #d32f2f; font-size: 10px;")
                self.download_btn.setVisible(False)
        except Exception as e:
            self.status_lbl.setText(f"Status: Error checking ({e})")
            self.status_lbl.setStyleSheet("color: #d32f2f; font-size: 11px;")

    def start_manual_download(self):
        engine = self.engine_keys[self.model_idx]
        self.download_btn.setEnabled(False)
        self.download_progress.setVisible(True)
        self.download_progress.setValue(0)
        self.status_lbl.setText(f"Downloading {engine} model in background...")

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

        clear_cache = self.clear_cache_on_start
        self.clear_cache_on_start = False

        self._last_applied_settings = self.get_current_settings()
        self.apply_btn.setEnabled(False)
        self.apply_btn.setText("EXTRACT ENTITIES (Applied)")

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
            clear_cache
        )
        self.worker.progress.connect(self.progressBarSet)
        self.worker.log_msg.connect(self.log_activity)
        self.worker.finished.connect(self.on_worker_finished)
        self.worker.error.connect(self.on_worker_error)
        self.worker.start()

    def on_worker_finished(self, new_corpus):
        self.progressBarFinished()
        self.apply_btn.setEnabled(True)
        self.apply_btn.setText("EXTRACT ENTITIES (Applied)")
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
