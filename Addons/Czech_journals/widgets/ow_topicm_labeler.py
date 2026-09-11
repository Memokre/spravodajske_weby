import os
import sys
import json
import ast
import hashlib
import numpy as np

from AnyQt.QtCore import Qt
from AnyQt.QtWidgets import QMessageBox, QLabel, QPushButton, QProgressBar

from Orange.widgets import gui
from Orange.widgets.widget import OWWidget, Input, Output
from Orange.widgets.settings import Setting
from Orange.data import StringVariable, ContinuousVariable, DiscreteVariable, Domain, Table

try:
    from orangecontrib.text.corpus import Corpus
except ImportError:
    Corpus = None

from Addons.Czech_journals.widgets.core_ui import CzechJournalsBaseWidget
from Addons.Czech_journals.widgets.topicm_labeler.worker import LabelerWorker, TopicModelDownloadWorker
from Addons.Czech_journals.utils.models import (
    find_topic_model_file,
    get_topic_maps_dir,
    discover_topic_models,
    is_model_downloaded
)

WIDGETS_DIR = os.path.dirname(__file__)
ADDON_ROOT = os.path.abspath(os.path.join(WIDGETS_DIR, '..'))
DATA_MAPS_DIR = get_topic_maps_dir()



class OWTopicmLabeler(CzechJournalsBaseWidget):
    name = "Topic Map Labeler"
    help = "widgets/topicm_labeler"
    description = "Assigns topic labels and exact probability distributions to articles using trained topic models."
    icon = "icons/topicm_labeler.svg"
    priority = 30
    category = "Czech Journals"
    
    want_main_area = False
    resizing_enabled = False
    width = 750
    height = 500

    model_idx = Setting(0)
    threshold = Setting(15)
    include_sidetopics = Setting(True)
    clear_model_cache = Setting(False)
    is_multi = Setting(True)
    num_threads = Setting(4)

    topic_map_mode = Setting(0)
    ignore_noise = Setting(True)

    class Inputs:
        data = Input("Corpus", Corpus) if Corpus else None

    class Outputs:
        corpus = Output("Corpus", Corpus) if Corpus else None
        topic_labels_data = Output("Topic Labels Data", Table)
        model_config = Output("Model Config", dict, auto_summary=False)

    def __init__(self):
        super().__init__()
        self.corpus = None
        self.worker = None
        self.downloader = None
        self.cached_corpus_id = None
        self.cached_model_name = None
        self.cached_raw_results = None

        self.discovered_models = discover_topic_models()
        self.available_models = [m["model_name"] for m in self.discovered_models] if self.discovered_models else ["LDA", "CTM", "PAM", "Word2Vec", "GloVe"]
        self.model_display_names = [m["orange_name"] for m in self.discovered_models] if self.discovered_models else self.available_models

        if self.available_models and (self.model_idx < 0 or self.model_idx >= len(self.available_models)):
            self.model_idx = 0

        box = gui.widgetBox(self.controls_panel, "Model Settings")

        self.combo_model = gui.comboBox(
            box, self, "model_idx", items=self.model_display_names,
            label="Select Model:", callback=self.on_model_changed
        )

        self.status_lbl = QLabel("Checking model status...")
        self.status_lbl.setStyleSheet("color: #777; font-size: 11px; padding: 4px 0;")
        box.layout().addWidget(self.status_lbl)

        self.download_btn = QPushButton("Download Model")
        self.download_btn.setStyleSheet("background-color: #2b5797; color: white; padding: 6px; border-radius: 4px; font-weight: bold;")
        self.download_btn.clicked.connect(self.start_model_download)
        self.download_btn.setVisible(False)
        box.layout().addWidget(self.download_btn)

        self.download_progress = QProgressBar()
        self.download_progress.setRange(0, 100)
        self.download_progress.setValue(0)
        self.download_progress.setVisible(False)
        box.layout().addWidget(self.download_progress)

        gui.spin(
            box, self, "threshold", 0, 100, step=1,
            label="Probability Threshold (%):", callback=self.on_setting_changed
        )

        gui.radioButtonsInBox(
            box, self, "topic_map_mode", btnLabels=["General", "Narrow", "None"],
            label="TOPIC MAP", callback=self.on_setting_changed
        )

        gui.checkBox(
            box, self, "include_sidetopics", "Include secondary topics",
            callback=self.on_setting_changed
        )

        gui.checkBox(
            box, self, "ignore_noise", "Ignore 'Datový šum' mapping",
            callback=self.on_setting_changed
        )

        gui.checkBox(
            box, self, "clear_model_cache", "Clear topic model cache",
            callback=self.on_setting_changed
        )

        gui.checkBox(
            box, self, "is_multi", "MULTITHREAD",
            callback=self.toggle_multithread
        )

        self.spin_threads = gui.spin(
            box, self, "num_threads", 1, 16, step=1,
            label="THREADS:", callback=self.on_setting_changed
        )
        self.spin_threads.setEnabled(self.is_multi)

        self.controls_layout.addSpacing(20)

        self.apply_btn = self.build_action_button("APPLY MODEL")
        self.apply_btn.clicked.connect(self.commit)
        self.controls_layout.addWidget(self.apply_btn)

        self.controls_layout.addStretch()

        self.update_model_status_ui()
        self.log_activity("Component initialized. Ready for data.")

    def toggle_multithread(self):
        if hasattr(self, "spin_threads"):
            self.spin_threads.setEnabled(self.is_multi)
        self.on_setting_changed()

    def get_selected_model_name(self):
        if self.available_models and 0 <= self.model_idx < len(self.available_models):
            return self.available_models[self.model_idx]
        if self.available_models:
            self.model_idx = 0
            return self.available_models[0]
        return None

    def get_selected_model_meta(self):
        if self.discovered_models and 0 <= self.model_idx < len(self.discovered_models):
            return self.discovered_models[self.model_idx]
        if self.discovered_models:
            self.model_idx = 0
            return self.discovered_models[0]
        return None

    def update_model_status_ui(self):
        meta = self.get_selected_model_meta()
        selected_name = self.get_selected_model_name()
        if not selected_name:
            self.status_lbl.setText("No models available.")
            self.download_btn.setVisible(False)
            return

        downloaded = is_model_downloaded(selected_name)
        if downloaded:
            self.status_lbl.setText('<span style="color: #4CAF50; font-size: 13px;">●</span> Model ready locally')
            self.status_lbl.setStyleSheet("font-size: 11px; font-weight: 500; padding: 4px 0;")
            self.download_btn.setVisible(False)
            self.apply_btn.setEnabled(True)
        else:
            self.status_lbl.setText('<span style="color: #F44336; font-size: 13px;">●</span> Model not downloaded')
            self.status_lbl.setStyleSheet("font-size: 11px; font-weight: 500; padding: 4px 0;")
            self.download_btn.setText(f"Download {selected_name}")
            self.download_btn.setVisible(True)
            self.apply_btn.setEnabled(False)

    def on_model_changed(self):
        self.update_model_status_ui()
        self.on_setting_changed()

    def start_model_download(self):
        meta = self.get_selected_model_meta()
        if not meta:
            return
        model_name = meta["model_name"]
        hf_repo = meta["hf_repo"]
        hf_folder = meta["hf_folder"]

        self.download_btn.setEnabled(False)
        self.download_progress.setVisible(True)
        self.download_progress.setValue(0)
        self.status_lbl.setText(f'<span style="color: #2196F3; font-size: 13px;">●</span> Downloading {model_name} from Hugging Face...')

        self.downloader = TopicModelDownloadWorker(model_name, hf_repo, hf_folder)
        self.downloader.progress.connect(self.download_progress.setValue)
        self.downloader.log_msg.connect(self.log_activity)
        self.downloader.finished.connect(self.on_download_finished)
        self.downloader.start()

    def on_download_finished(self, model_name, success):
        self.download_btn.setEnabled(True)
        self.download_progress.setVisible(False)
        if success:
            self.log_activity(f"Download of {model_name} finished successfully!")
            self.discovered_models = discover_topic_models()
            self.update_model_status_ui()
            if self.corpus:
                self.commit()
        else:
            self.log_activity(f"Download of {model_name} failed.")
            self.update_model_status_ui()

    def _compute_corpus_hash(self, data):
        if not data: return None
        meta_names = [m.name for m in data.domain.metas]
        if "url" in meta_names:
            idx = meta_names.index("url")
            try:
                urls = "".join(str(data.metas[i, idx]) for i in range(len(data)))
                return hashlib.md5(urls.encode('utf-8')).hexdigest() + "_" + str(len(data))
            except:
                pass
        return id(data)

    @Inputs.data
    def set_data(self, data):
        new_hash = self._compute_corpus_hash(data)
        if getattr(self, "cached_corpus_id", None) != new_hash:
            self.cached_corpus_id = new_hash
            self.cached_raw_results = None

        self.corpus = data
        if self.corpus:
            self.log_activity(f"Received {len(self.corpus)} articles.")
            self.commit()
        else:
            self.log_activity("Data disconnected.")
            self.Outputs.corpus.send(None)
            self.Outputs.topic_labels_data.send(None)

    def on_setting_changed(self):
        self.commit()

    def commit(self):
        selected_model = self.get_selected_model_name()
        if selected_model:
            model_file = find_topic_model_file(selected_model)
            
            map_file = ""
            if selected_model == "PAM" and self.topic_map_mode == 0:
                super_map = os.path.join(DATA_MAPS_DIR, "pam_super_topics_mapped.json")
                if os.path.exists(super_map):
                    map_file = super_map
            if not map_file:
                combined_map = os.path.join(DATA_MAPS_DIR, f"{selected_model}.json")
                if os.path.exists(combined_map):
                    map_file = combined_map
                else:
                    prefix = selected_model + "_"
                    for fname in os.listdir(DATA_MAPS_DIR):
                        if fname.startswith(prefix) and fname.endswith(".json"):
                            map_file = os.path.join(DATA_MAPS_DIR, fname)
                            break
            if not map_file and selected_model == "PAM_MODEL":
                map_file = os.path.join(DATA_MAPS_DIR, "PAM_K25_100_Merged.json")

            level_str = "super" if (selected_model == "PAM" and self.topic_map_mode == 0) else "sub"

            self.Outputs.model_config.send({
                "model_name": selected_model,
                "model_file": model_file,
                "map_file": map_file,
                "map_mode": self.topic_map_mode,
                "level": level_str
            })

        else:
            self.Outputs.model_config.send(None)

        if self.corpus is None:
            self.log_activity("No data to process.")
            self.Outputs.corpus.send(None)
            self.Outputs.topic_labels_data.send(None)
            return

        if self.worker and self.worker.isRunning():
            self.log_activity("Stopping previous process...")
            self.worker.terminate()
            self.worker.wait()
            
        selected_model = self.get_selected_model_name()
        if not selected_model:
            self.log_activity("ERROR: No model selected.")
            return

        if not is_model_downloaded(selected_model):
            self.log_activity(f"Cannot run inference: {selected_model} is not downloaded locally.")
            return

        self.apply_btn.setEnabled(False)
        self.progressBarInit()
        
        cache_key = f"{selected_model}_{self.topic_map_mode}_{self.threshold}" if selected_model == "PAM" else f"{selected_model}_{self.threshold}"
        if getattr(self, "cached_model_key", None) != cache_key:
            self.cached_raw_results = None
            self.cached_model_key = cache_key

        clear_cache_flag = self.clear_model_cache
        self.clear_model_cache = False
        if clear_cache_flag:
            self.cached_raw_results = None

        threads_count = self.num_threads if self.is_multi else 1
        self.worker = LabelerWorker(
            self.corpus, selected_model, self.threshold, self.include_sidetopics,
            self.topic_map_mode, getattr(self, "cached_raw_results", None),
            clear_cache=clear_cache_flag,
            num_threads=threads_count,
            ignore_noise=self.ignore_noise
        )
        self.worker.progress.connect(self.progressBarSet)
        self.worker.log_msg.connect(self.log_activity)
        self.worker.finished.connect(self.on_worker_finished)
        self.worker.error.connect(self.on_worker_error)
        self.worker.start()

    def on_worker_finished(self, result_tuple):
        if result_tuple and isinstance(result_tuple, tuple):
            new_corpus, raw_results = result_tuple
            self.cached_raw_results = raw_results
        else:
            new_corpus = result_tuple
        self.progressBarFinished()
        self.apply_btn.setEnabled(True)
        if new_corpus:
            self.log_activity("Inference complete! Outputting mapped data.")
            self.Outputs.corpus.send(new_corpus)

            meta_names = [m.name for m in new_corpus.domain.metas]
            url_idx = meta_names.index("url") if "url" in meta_names else -1
            topics_idx = meta_names.index("TOPICS") if "TOPICS" in meta_names else -1

            all_parsed = []
            topic_names = []
            N = len(new_corpus)

            for i in range(N):
                raw_json = str(new_corpus.metas[i, topics_idx]) if topics_idx >= 0 else "[]"
                try:
                    parsed = json.loads(raw_json)
                except Exception:
                    parsed = []
                if not isinstance(parsed, list):
                    parsed = []
                all_parsed.append(parsed)
                for item in parsed:
                    if isinstance(item, dict):
                        t_name = item.get("name")
                        if t_name and t_name not in topic_names:
                            topic_names.append(t_name)

            topic_names.sort()
            topic_vars = [ContinuousVariable(t) for t in topic_names]
            var_url = StringVariable("url")
            table_domain = Domain(attributes=topic_vars, metas=[var_url])

            X = np.zeros((N, len(topic_vars)), dtype=float)
            M = np.empty((N, 1), dtype=object)

            topic_idx_map = {name: idx for idx, name in enumerate(topic_names)}

            for i in range(N):
                M[i, 0] = str(new_corpus.metas[i, url_idx]) if url_idx >= 0 else ""
                for item in all_parsed[i]:
                    if isinstance(item, dict):
                        t_name = item.get("name")
                        t_val = item.get("value", 0.0)
                        if t_name in topic_idx_map:
                            X[i, topic_idx_map[t_name]] = float(t_val)

            topics_table = Table.from_numpy(table_domain, X=X, metas=M)
            self.Outputs.topic_labels_data.send(topics_table)
        else:
            self.log_activity("Inference finished but no data returned.")
            self.Outputs.topic_labels_data.send(None)

    def on_worker_error(self, message):
        self.progressBarFinished()
        self.apply_btn.setEnabled(True)
        self.log_activity(f"ERROR: {message}")
        print(f"Topic Labeler Error: {message}")
        QMessageBox.critical(self, "Labeler Error", f"An error occurred during topic inference:\n\n{message}")
