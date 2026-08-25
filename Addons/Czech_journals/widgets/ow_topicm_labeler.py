import os
import sys
import json
import ast
import traceback
import numpy as np

from AnyQt.QtCore import pyqtSignal, QThread, Qt
from AnyQt.QtWidgets import QMessageBox

from Orange.widgets import gui
from Orange.widgets.widget import OWWidget, Input, Output
from Orange.widgets.settings import Setting
from Orange.data import StringVariable, DiscreteVariable, Domain, Table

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

    def __init__(self, corpus, model_name, threshold, include_sidetopics, filter_noise, use_topic_map):
        super().__init__()
        self.corpus = corpus
        self.model_name = model_name
        self.threshold = threshold / 100.0
        self.include_sidetopics = include_sidetopics
        self.filter_noise = filter_noise
        self.use_topic_map = use_topic_map

    def load_topic_map(self):
        # Find the matching JSON map in topicmaps folder
        if not os.path.exists(DATA_MAPS_DIR):
            return {}
        
        prefix = self.model_name + "_"
        for fname in os.listdir(DATA_MAPS_DIR):
            if fname.startswith(prefix) and fname.endswith(".json"):
                path = os.path.join(DATA_MAPS_DIR, fname)
                with open(path, 'r', encoding='utf-8') as f:
                    return json.load(f)
        
        # fallback to exact name or PAM special
        if self.model_name == "PAM_MODEL":
            path = os.path.join(DATA_MAPS_DIR, "PAM_K25_100_Merged.json")
            if os.path.exists(path):
                with open(path, 'r', encoding='utf-8') as f:
                    return json.load(f)
        return {}

    def get_model_file(self):
        mdir = os.path.join(DATA_MODELS_DIR, self.model_name)
        if not os.path.exists(mdir): return None
        for fname in os.listdir(mdir):
            if fname.endswith(".model") or fname.endswith(".bin"):
                return os.path.join(mdir, fname)
        return None

    def run(self):
        try:
            if not self.corpus:
                self.finished.emit(None)
                return

            self.progress.emit(10)
            
            # 1. Load Topic Map
            if self.use_topic_map:
                topic_map = self.load_topic_map()
            else:
                topic_map = {}
            
            model_file = self.get_model_file()
            if not model_file:
                raise ValueError(f"No .model or .bin file found for {self.model_name}")

            # Prepare new variables
            maintopic_var = StringVariable("maintopic")
            topics_json_var = StringVariable("topics_json")
            
            new_domain = Domain(
                self.corpus.domain.attributes,
                self.corpus.domain.class_vars,
                self.corpus.domain.metas + (maintopic_var, topics_json_var)
            )
            
            new_metas = np.zeros((len(self.corpus), len(new_domain.metas)), dtype=object)
            for i, meta in enumerate(self.corpus.domain.metas):
                idx = new_domain.metas.index(meta)
                new_metas[:, idx] = self.corpus.metas[:, i]

            maintopic_idx = new_domain.metas.index(maintopic_var)
            topics_json_idx = new_domain.metas.index(topics_json_var)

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
                    new_metas[i, maintopic_idx] = ""
                    new_metas[i, topics_json_idx] = "[]"
                else:
                    # Calculate aggregated weights
                    aggregated = {}
                    primary_label_name = f"Topic {filtered[0][0]}" # default
                    
                    for t_id, prob in filtered:
                        t_id_str = str(t_id)
                        t_spread = {}
                        
                        # PAM_MODEL has Super_Topics
                        if "Super_Topics" in topic_map and t_id_str in topic_map["Super_Topics"]:
                            spread_raw = topic_map["Super_Topics"][t_id_str]
                            if isinstance(spread_raw, str):
                                try:
                                    t_spread = ast.literal_eval(spread_raw)
                                except: pass
                            else:
                                t_spread = spread_raw
                        elif t_id_str in topic_map:
                            t_spread = topic_map[t_id_str]
                        
                        if not t_spread:
                            aggregated[f"Topic {t_id}"] = aggregated.get(f"Topic {t_id}", 0) + prob
                        else:
                            # t_spread is dict like {"Sport": 1.0}
                            for label, weight in t_spread.items():
                                aggregated[label] = aggregated.get(label, 0) + (prob * float(weight))
                    
                    # Apply noise filtering if requested
                    if self.filter_noise:
                        keys_to_delete = [k for k in aggregated.keys() if k.lower() == "datový šum"]
                        for k in keys_to_delete:
                            del aggregated[k]

                    # Convert to JSON format, normalize to 1.0, and round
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
                    
                    new_metas[i, maintopic_idx] = primary_label_name
                    
                    if self.include_sidetopics:
                        new_metas[i, topics_json_idx] = json.dumps(final_labels, ensure_ascii=False)
                    else:
                        # Even if they only want the main topic, we still create a valid JSON array for it
                        single_label = [{"name": primary_label_name, "value": 1.0}] if final_labels else []
                        new_metas[i, topics_json_idx] = json.dumps(single_label, ensure_ascii=False)

                if i % max(1, total // 10) == 0:
                    self.progress.emit(30 + (i / total) * 60)
            
            # --- DEBUG DUMP ---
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
                            "maintopic": str(new_metas[i, maintopic_idx]),
                            "topics_json": new_metas[i, topics_json_idx]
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
            self.finished.emit(new_corpus)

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
    filter_noise = Setting(True)
    use_topic_map = Setting(True)

    class Inputs:
        data = Input("Corpus", Corpus) if Corpus else None

    class Outputs:
        corpus = Output("Corpus", Corpus) if Corpus else None
        data = Output("Data", Table)
        model_config = Output("Model Config", dict, auto_summary=False)

    def __init__(self):
        super().__init__()
        self.corpus = None
        self.worker = None
        
        self.available_models = []
        if os.path.exists(DATA_MODELS_DIR):
            self.available_models = [d for d in os.listdir(DATA_MODELS_DIR) if os.path.isdir(os.path.join(DATA_MODELS_DIR, d))]
            self.available_models.sort()
            
            if not (0 <= self.model_idx < len(self.available_models)):
                if "LDA_NARROW" in self.available_models:
                    self.model_idx = self.available_models.index("LDA_NARROW")
                else:
                    self.model_idx = 0

        # UI Setup using left panel
        box = gui.widgetBox(self.controls_panel, "Model Settings")
        
        self.model_combo = gui.comboBox(
            box, self, "model_idx", items=self.available_models,
            label="Topic Model:", sendSelectedValue=False, callback=self.on_setting_changed
        )
        
        gui.spin(
            box, self, "threshold", 0, 100, step=1,
            label="Probability Threshold (%):", callback=self.on_setting_changed
        )
        
        gui.checkBox(
            box, self, "use_topic_map", "Use Topic Map (rename IDs)",
            callback=self.on_setting_changed
        )
        
        gui.checkBox(
            box, self, "include_sidetopics", "Include secondary topics",
            callback=self.on_setting_changed
        )
        
        gui.checkBox(
            box, self, "filter_noise", "Filter out noise (Datový šum)",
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

    @Inputs.data
    def set_data(self, data):
        self.corpus = data
        if self.corpus:
            self.log_activity(f"Received {len(self.corpus)} articles.")
            self.commit()
        else:
            self.log_activity("Data disconnected.")
            self.Outputs.corpus.send(None)
            self.Outputs.data.send(None)

    def on_setting_changed(self):
        self.commit()

    def commit(self):
        selected_model = self.available_models[self.model_idx] if self.available_models else None
        if selected_model:
            # We determine the files like the worker does, so Insights doesn't have to duplicate
            mdir = os.path.join(DATA_MODELS_DIR, selected_model)
            model_file = None
            if os.path.exists(mdir):
                ext = ".model" if "LDA" in selected_model else ".bin"
                for fname in os.listdir(mdir):
                    if fname.endswith(ext):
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
                "map_file": map_file
            })
        else:
            self.Outputs.model_config.send(None)

        if self.corpus is None:
            self.log_activity("No data to process.")
            self.Outputs.corpus.send(None)
            self.Outputs.data.send(None)
            return

        if self.worker and self.worker.isRunning():
            self.log_activity("Stopping previous process...")
            self.worker.terminate()
            self.worker.wait()
            
        selected_model = self.available_models[self.model_idx] if self.available_models else None
        if not selected_model:
            self.log_activity("ERROR: No model selected.")
            return

        self.log_activity(f"Starting inference using {selected_model}...")
        self.apply_btn.setEnabled(False)
        self.progressBarInit()
        
        self.worker = LabelerWorker(self.corpus, selected_model, self.threshold, self.include_sidetopics, self.filter_noise, self.use_topic_map)
        self.worker.progress.connect(self.progressBarSet)
        self.worker.finished.connect(self.on_worker_finished)
        self.worker.error.connect(self.on_worker_error)
        self.worker.start()

    def on_worker_finished(self, new_corpus):
        self.progressBarFinished()
        self.apply_btn.setEnabled(True)
        if new_corpus:
            self.log_activity("Inference complete! Outputting mapped data.")
            self.Outputs.corpus.send(new_corpus)
            self.Outputs.data.send(new_corpus)
        else:
            self.log_activity("Inference finished but no data returned.")

    def on_worker_error(self, message):
        self.progressBarFinished()
        self.apply_btn.setEnabled(True)
        self.log_activity(f"ERROR: {message}")
        print(f"Topic Labeler Error: {message}")
        QMessageBox.critical(self, "Labeler Error", f"An error occurred during topic inference:\n\n{message}")
