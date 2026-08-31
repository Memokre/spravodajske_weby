import os
import sys
import json
import hashlib
import ast
import traceback
import numpy as np

from AnyQt.QtCore import pyqtSignal, QThread, Qt
from AnyQt.QtWidgets import QMessageBox

from Orange.widgets import gui
from Orange.widgets.widget import OWWidget, Input, Output
from Orange.widgets.settings import Setting
from Orange.data import StringVariable, ContinuousVariable, DiscreteVariable, Domain, Table

try:
    from orangecontrib.text.corpus import Corpus
except ImportError:
    Corpus = None

WIDGETS_DIR = os.path.dirname(__file__)
ADDON_ROOT = os.path.abspath(os.path.join(WIDGETS_DIR, '..'))
DATA_MODELS_DIR = os.path.join(ADDON_ROOT, "DATA", "models")
DATA_MAPS_DIR = os.path.join(ADDON_ROOT, "DATA", "topicmaps")


class LabelerWorker(QThread):
    progress = pyqtSignal(float)
    finished = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, corpus, model_name, threshold, include_sidetopics, topic_map_mode, raw_cache=None):
        super().__init__()
        self.corpus = corpus
        self.model_name = model_name
        self.threshold = threshold / 100.0
        self.include_sidetopics = include_sidetopics
        self.topic_map_mode = topic_map_mode
        self.raw_cache = raw_cache

    def load_topic_map(self):
        # Find the matching JSON map in topicmaps folder
        if not os.path.exists(DATA_MAPS_DIR):
            return {}
        
        path = os.path.join(DATA_MAPS_DIR, "LDA.json")
        if os.path.exists(path):
            with open(path, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {}

    def get_model_file(self):
        mdir = os.path.join(DATA_MODELS_DIR, "TOPIC_MODELING", self.model_name)
        if not os.path.exists(mdir): return None
        for fname in os.listdir(mdir):
            if fname.endswith(".bin"):
                return os.path.join(mdir, fname)
        return None

    def run(self):
        try:
            if not self.corpus:
                self.finished.emit(None)
                return

            self.progress.emit(10)
            
            # 1. Load Topic Map
            if self.topic_map_mode in [0, 1]:
                topic_map = self.load_topic_map()
            else:
                topic_map = {}
            
            model_file = self.get_model_file()
            if not model_file:
                raise ValueError(f"No .model or .bin file found for {self.model_name}")

            topics_var = StringVariable("TOPICS")

            existing_metas = list(self.corpus.domain.metas)
            existing_metas = [m for m in existing_metas if m.name not in ("maintopic", "topics_json")]

            if topics_var not in existing_metas:
                existing_metas.append(topics_var)

            new_domain = Domain(
                self.corpus.domain.attributes,
                self.corpus.domain.class_vars,
                tuple(existing_metas)
            )

            new_metas = np.zeros((len(self.corpus), len(new_domain.metas)), dtype=object)
            for i, meta in enumerate(self.corpus.domain.metas):
                if meta in new_domain.metas:
                    idx = new_domain.metas.index(meta)
                    new_metas[:, idx] = self.corpus.metas[:, i]

            topics_idx = new_domain.metas.index(topics_var)

            tokens_list = getattr(self.corpus, 'tokens', None)
            total = len(self.corpus)

            meta_names = [m.name for m in self.corpus.domain.metas]
            filtered_idx = meta_names.index("filtered_content") if "filtered_content" in meta_names else -1
            full_idx = meta_names.index("full_content") if "full_content" in meta_names else -1
            string_vars = [var for var in self.corpus.domain.variables + self.corpus.domain.metas if var.is_string]
            
            import re
            def get_text_from_idx(row_idx, col_idx):
                if col_idx >= 0:
                    val = self.corpus.metas[row_idx, col_idx]
                    if val and not (isinstance(val, float) and np.isnan(val)):
                        return str(val)
                return ""

            def extract_tokens(txt):
                return re.findall(r'\w+', txt.lower()) if txt else []

            # Prepare inputs for subprocess
            import subprocess
            temp_in = os.path.join(WIDGETS_DIR, "temp_topic_in.json")
            temp_out = os.path.join(WIDGETS_DIR, "temp_topic_out.json")
            
            all_data = []
            
            for i in range(total):
                tokens = []
                # 1. Primary Pass
                if filtered_idx >= 0:
                    text = get_text_from_idx(i, filtered_idx)
                    tokens = extract_tokens(text)
                
                # 2. Fallback Pass
                if not tokens and full_idx >= 0:
                    text = get_text_from_idx(i, full_idx)
                    tokens = extract_tokens(text)
                
                # 3. Last Resort
                if not tokens:
                    if tokens_list is not None and len(tokens_list) > i and tokens_list[i]:
                        tokens = tokens_list[i]
                    else:
                        documents = getattr(self.corpus, 'documents', None)
                        if documents is not None and len(documents) > i:
                            tokens = extract_tokens(documents[i])
                        else:
                            text_parts = []
                            for var in string_vars:
                                val = self.corpus[i][var]
                                if val and not (isinstance(val, float) and np.isnan(val)):
                                    text_parts.append(str(val))
                            tokens = extract_tokens(" ".join(text_parts))
                
                all_data.append({"id": i, "tokens": tokens})
            
            with open(temp_in, 'w', encoding='utf-8') as f:
                json.dump(all_data, f)
                
            self.progress.emit(40)
            
            # Run Subprocess
            worker_script = os.path.join(WIDGETS_DIR, "topicm_labeler", "topic_inference_worker.py")
            cmd = [sys.executable, worker_script, model_file, self.model_name, temp_in, temp_out, str(self.threshold)]
            
            # This completely avoids GIL locks and OpenMP thread clashes!
            process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            import time
            current_progress = 40.0
            while process.poll() is None:
                time.sleep(0.5)
                if current_progress < 69.0:
                    current_progress += 0.1
                    self.progress.emit(current_progress)
            stdout, stderr = process.communicate()
            
            if process.returncode != 0:
                raise RuntimeError(f"Inference process failed:\n{stderr}")
                
            self.progress.emit(70)
            
            with open(temp_out, 'r', encoding='utf-8') as f:
                results = json.load(f)
                
            # Clean up
            try:
                os.remove(temp_in)
                os.remove(temp_out)
            except:
                pass
            
            # Process Results
            for result in results:
                i = result["id"]
                filtered = result["topics"]
                
                if not filtered:
                    new_metas[i, topics_idx] = "[]"
                else:
                    aggregated = {}
                    primary_label_name = f"Topic {filtered[0][0]}"
                    
                    for t_id, prob in filtered:
                        t_id_str = str(t_id)
                        t_spread = {}
                        
                        t_key = f"Topic_{t_id}"
                        if t_key in topic_map:
                            if self.topic_map_mode == 0:
                                t_spread = topic_map[t_key].get("general", {})
                            elif self.topic_map_mode == 1:
                                t_spread = topic_map[t_key].get("narrow", {})
                        elif t_id_str in topic_map:
                            t_spread = topic_map[t_id_str]
                        
                        if not t_spread:
                            aggregated[f"Topic {t_id}"] = aggregated.get(f"Topic {t_id}", 0) + prob
                        else:
                            for label, weight in t_spread.items():
                                aggregated[label] = aggregated.get(label, 0) + (prob * float(weight))
                    

                    raw_labels = [{"name": k, "value": float(v)} for k, v in aggregated.items() if v > 0]
                    total_weight = sum(item["value"] for item in raw_labels)
                    
                    final_labels = []
                    if total_weight > 0:
                        for item in raw_labels:
                            norm_val = round(item["value"] / total_weight, 4)
                            if norm_val > 0:
                                final_labels.append({"name": item["name"], "value": norm_val})
                                
                    final_labels.sort(key=lambda x: x["value"], reverse=True)
                    
                    if final_labels:
                        primary_label_name = final_labels[0]["name"]
                    
                    if self.include_sidetopics:
                        new_metas[i, topics_idx] = json.dumps(final_labels, ensure_ascii=False)
                    else:
                        single_label = [{"name": primary_label_name, "value": 1.0}] if final_labels else []
                        new_metas[i, topics_idx] = json.dumps(single_label, ensure_ascii=False)

                if i % max(1, total // 10) == 0:
                    self.progress.emit(30 + (i / total) * 60)
            
            try:
                from datetime import datetime
                project_root = os.path.abspath(os.path.join(ADDON_ROOT, '..', '..'))
                playground_dir = os.path.join(project_root, 'PLAYGROUND')
                
                if os.path.exists(playground_dir):
                    dump_dir = os.path.join(playground_dir, 'datadump', datetime.now().strftime("%Y-%m-%d"), 'topicm_labeler')
                    os.makedirs(dump_dir, exist_ok=True)
                    
                    dump_file = os.path.join(dump_dir, f"dump_{datetime.now().strftime('%H-%M-%S')}.json")
                    
                    url_idx = -1
                    meta_names = [m.name for m in new_domain.metas]
                    if "url" in meta_names:
                        url_idx = meta_names.index("url")
                        
                    dump_data = []
                    for i in range(total):
                        url = str(new_metas[i, url_idx]) if url_idx >= 0 else "unknown"
                        dump_data.append({
                            "id": i,
                            "url": url, 
                            "TOPICS": new_metas[i, topics_idx]
                        })
                    
                    with open(dump_file, 'w', encoding='utf-8') as f:
                        json.dump(dump_data, f, ensure_ascii=False, indent=2)
            except Exception as e:
                print(f"Debug dump failed: {e}")
            # ------------------

            # Reconstruct Corpus
            from Orange.data import Table
            new_corpus = Table.from_numpy(
                new_domain,
                self.corpus.X,
                self.corpus.Y,
                new_metas,
                self.corpus.W
            )
            
            # If it was originally a Corpus, try to keep it as Corpus
            if Corpus:
                try:
                    new_corpus = Corpus.from_table(new_domain, new_corpus)
                    if hasattr(self.corpus, 'tokens'):
                        new_corpus.tokens = self.corpus.tokens
                except:
                    pass

            self.progress.emit(100)
            self.finished.emit((new_corpus, results))

        except Exception as e:
            traceback.print_exc()
            self.error.emit(str(e))


from Addons.Czech_journals.widgets.core_ui import CzechJournalsBaseWidget

class OWTopicmLabeler(CzechJournalsBaseWidget):
    name = "Topic Map Labeler"
    help = "widgets/topicm_labeler"
    description = "Assigns topic labels and exact probability distributions to articles using trained topic models."
    icon = "icons/topicm_labeler.svg"
    priority = 40
    category = "Czech Journals"
    
    want_main_area = False
    resizing_enabled = False
    width = 750
    height = 400

    model_idx = Setting(0)
    threshold = Setting(15)
    include_sidetopics = Setting(True)

    topic_map_mode = Setting(0)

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
        self.cached_corpus_id = None
        self.cached_model_name = None
        self.cached_raw_results = None
        
        self.available_models = ["LDA"]
        self.model_idx = 0

        # UI Setup using left panel
        box = gui.widgetBox(self.controls_panel, "Model Settings")
        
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
        

        # Add spacing
        self.controls_layout.addSpacing(20)

        # Build Standardized Action Button
        self.apply_btn = self.build_action_button("APPLY MODEL")
        self.apply_btn.clicked.connect(self.commit)
        self.controls_layout.addWidget(self.apply_btn)
        
        self.controls_layout.addStretch()

        self.log_activity("Component initialized. Ready for data.")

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
        selected_model = self.available_models[self.model_idx] if self.available_models else None
        if selected_model:
            mdir = os.path.join(DATA_MODELS_DIR, "TOPIC_MODELING", selected_model)
            model_file = None
            if os.path.exists(mdir):
                for fname in os.listdir(mdir):
                    if fname.endswith(".bin"):
                        model_file = os.path.join(mdir, fname)
                        break
            
            map_file = ""
            prefix = selected_model + "_"
            for fname in os.listdir(DATA_MAPS_DIR):
                if fname.startswith(prefix) and fname.endswith(".json"):
                    map_file = os.path.join(DATA_MAPS_DIR, fname)
                    break
            if not map_file and selected_model == "PAM_MODEL":
                map_file = os.path.join(DATA_MAPS_DIR, "PAM_K25_100_Merged.json")
                
            self.Outputs.model_config.send({
                "model_name": selected_model,
                "model_file": model_file,
                "map_file": map_file,
                "map_mode": self.topic_map_mode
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
            
        selected_model = self.available_models[self.model_idx] if self.available_models else None
        if not selected_model:
            self.log_activity("ERROR: No model selected.")
            return

        self.log_activity(f"Loading {selected_model} model into memory (can take 1-3 mins)...")
        self.apply_btn.setEnabled(False)
        self.progressBarInit()
        
        
        if getattr(self, "cached_model_name", None) != selected_model:
            self.cached_raw_results = None
            self.cached_model_name = selected_model
        
        self.worker = LabelerWorker(self.corpus, selected_model, self.threshold, self.include_sidetopics, self.topic_map_mode, getattr(self, "cached_raw_results", None))
        self.worker.progress.connect(self.progressBarSet)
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
