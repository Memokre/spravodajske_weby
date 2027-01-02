import os
import sys
import json
import hashlib
import traceback
import subprocess
import numpy as np

from AnyQt.QtCore import pyqtSignal, QThread
from Orange.data import StringVariable, ContinuousVariable, Domain, Table
from .topic_mapper import map_topics_to_labels

try:
    from orangecontrib.text.corpus import Corpus
except ImportError:
    Corpus = None

from Addons.Czech_journals.widgets.common.download_worker import terminate_process


class LabelerWorker(QThread):
    progress = pyqtSignal(float)
    log_msg = pyqtSignal(str)
    finished = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, corpus, model_name, threshold, include_sidetopics, topic_map_mode, raw_cache=None, clear_cache=False, addon_root=None, widgets_dir=None, num_threads=4, ignore_noise=True, use_topic_map=True):
        super().__init__()
        self.corpus = corpus
        self.model_name = model_name
        self.threshold = threshold / 100.0
        self.include_sidetopics = include_sidetopics
        self.topic_map_mode = topic_map_mode
        self.raw_cache = raw_cache
        self.clear_cache = clear_cache
        self.num_threads = num_threads
        self.ignore_noise = ignore_noise
        self.use_topic_map = use_topic_map
        self.widgets_dir = widgets_dir or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.addon_root = addon_root or os.path.abspath(os.path.join(self.widgets_dir, '..'))
        self.data_models_dir = os.path.join(self.addon_root, "DATA", "models")
        self.data_maps_dir = os.path.join(self.addon_root, "DATA", "topicmaps")
        self.process = None
        self.is_stopped = False

    def stop(self):
        self.is_stopped = True
        terminate_process(self.process)

    def load_topic_map(self):
        if not self.use_topic_map:
            return {}
        if not os.path.exists(self.data_maps_dir):
            return {}
        if self.model_name == "PAM" and self.topic_map_mode == 1:
            super_path = os.path.join(self.data_maps_dir, "pam_super_topics_mapped.json")
            if os.path.exists(super_path):
                with open(super_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
        path = os.path.join(self.data_maps_dir, f"{self.model_name}.json")
        if os.path.exists(path):
            with open(path, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {}


    def get_model_file(self):
        from Addons.Czech_journals.utils.models import find_topic_model_file
        return find_topic_model_file(self.model_name)


    def run(self):
        try:
            if not self.corpus:
                self.finished.emit(None)
                return

            self.progress.emit(10)
            
            if self.topic_map_mode in [0, 1]:
                topic_map = self.load_topic_map()
            else:
                topic_map = {}
            
            model_file = self.get_model_file()
            if not model_file:
                raise ValueError(f"No .model, .kv, or .bin file found for {self.model_name}")

            topics_var = StringVariable("TOPICS")
            primary_topic_var = StringVariable("Primary_Topic")
            primary_score_var = ContinuousVariable("Primary_Topic_Score")

            drop_names = ("TOPICS", "maintopic", "topics_json", "Primary_Topic", "Primary_Topic_Score")
            keep_attr_idx = [i for i, a in enumerate(self.corpus.domain.attributes) if a.name not in drop_names]
            new_attrs = tuple(self.corpus.domain.attributes[i] for i in keep_attr_idx)
            new_X = self.corpus.X[:, keep_attr_idx] if len(keep_attr_idx) < len(self.corpus.domain.attributes) else self.corpus.X

            existing_metas = [m for m in self.corpus.domain.metas if m.name not in drop_names]

            for v in [topics_var, primary_topic_var, primary_score_var]:
                if v not in existing_metas:
                    existing_metas.append(v)

            new_domain = Domain(
                new_attrs,
                self.corpus.domain.class_vars,
                tuple(existing_metas)
            )

            new_metas = np.zeros((len(self.corpus), len(new_domain.metas)), dtype=object)
            for i, meta in enumerate(self.corpus.domain.metas):
                if meta in new_domain.metas:
                    idx = new_domain.metas.index(meta)
                    new_metas[:, idx] = self.corpus.metas[:, i]

            topics_idx = new_domain.metas.index(topics_var)
            primary_topic_idx = new_domain.metas.index(primary_topic_var)
            primary_score_idx = new_domain.metas.index(primary_score_var)

            tokens_list = getattr(self.corpus, 'tokens', None)
            total = len(self.corpus)

            meta_names = [m.name for m in self.corpus.domain.metas]
            url_idx = meta_names.index("url") if "url" in meta_names else -1
            from Addons.Czech_journals.utils.corpus import extract_row_text, resolve_text_variable
            text_var = resolve_text_variable(
                self.corpus,
                candidates=[
                    "filtered_content",
                    "cleaned_text",
                    "cleaned_content",
                    "full_content",
                    "body",
                    "text",
                    "content",
                    "obsah",
                    "clanek",
                    "perex",
                    "title",
                ],
            )
            fallback_raw_var = resolve_text_variable(self.corpus, prefer_raw=True)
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
                
            urls = [get_text_from_idx(i, url_idx) if url_idx >= 0 else "" for i in range(total)]
            
            level_arg = "super" if (self.model_name == "PAM" and self.topic_map_mode == 1) else "sub"
            mtime = os.path.getmtime(model_file)
            hash_str = f"{os.path.basename(model_file)}_{mtime}_{level_arg}_{self.threshold}"
            model_hash = hashlib.md5(hash_str.encode('utf-8')).hexdigest()

            
            from Addons.Czech_journals.utils import database
            if self.clear_cache:
                database.clear_model_cache('TOPIC')
                self.log_msg.emit("Topic model database cache wiped.")

            self.log_msg.emit(f"Checking Topic model cache for {total} articles...")
            cache_hits = database.get_model_cache(urls, 'TOPIC', model_hash) if not self.clear_cache else {}

            from Addons.Czech_journals.utils.models import is_bert_topic_model
            is_bert = is_bert_topic_model(self.model_name, model_file)

            import subprocess
            all_data = []

            for i in range(total):
                url = urls[i]
                if url and url in cache_hits:
                    continue

                if is_bert:
                    doc_text = ""
                    if fallback_raw_var is not None:
                        doc_text = extract_row_text(self.corpus, i, text_var=fallback_raw_var)
                    if not doc_text and text_var is not None and text_var != fallback_raw_var:
                        doc_text = extract_row_text(self.corpus, i, text_var=text_var)
                    if not doc_text:
                        if tokens_list is not None and len(tokens_list) > i and tokens_list[i]:
                            doc_text = " ".join(str(t) for t in tokens_list[i])
                    all_data.append({"id": i, "text": doc_text})
                else:
                    tokens = []
                    row_txt = extract_row_text(self.corpus, i, text_var=text_var)
                    if row_txt:
                        tokens = extract_tokens(row_txt)

                    if not tokens and fallback_raw_var is not None and fallback_raw_var != text_var:
                        raw_txt = extract_row_text(self.corpus, i, text_var=fallback_raw_var)
                        if raw_txt:
                            tokens = extract_tokens(raw_txt)

                    if not tokens:
                        if tokens_list is not None and len(tokens_list) > i and tokens_list[i]:
                            tokens = tokens_list[i]

                    all_data.append({"id": i, "tokens": tokens})
            self.progress.emit(40)
            
            self.log_msg.emit(f"Matched {len(cache_hits)} articles in cache. {len(all_data)} uncached remaining.")
            results = []
            if all_data:
                self.log_msg.emit(f"Loading {self.model_name} model into memory and inferring {len(all_data)} articles...")
                worker_script = os.path.join(self.widgets_dir, "topic_map_labeler", "topic_inference_worker.py")
                level_arg = "super" if (self.model_name == "PAM" and self.topic_map_mode == 1) else "sub"
                cmd = [sys.executable, worker_script, model_file, self.model_name, str(self.threshold), level_arg, str(self.num_threads)]

                
                self.process = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8')
                process = self.process

                import threading
                current_progress = 40.0

                class CommThread(threading.Thread):
                    def __init__(self):
                        super().__init__(daemon=True)
                        self.stdout = ""
                        self.stderr = ""
                    def run(self):
                        try:
                            self.stdout, self.stderr = process.communicate(input=json.dumps(all_data))
                        except Exception:
                            pass

                t = CommThread()
                t.start()

                try:
                    while t.is_alive():
                        if self.is_stopped:
                            terminate_process(process)
                            break
                        t.join(0.5)
                        if current_progress < 69.0:
                            current_progress += 0.1
                            self.progress.emit(current_progress)
                    t.join(timeout=2.0)
                finally:
                    if self.is_stopped:
                        terminate_process(process)
                    for pipe in (process.stdout, process.stderr):
                        if pipe is not None:
                            try:
                                pipe.close()
                            except Exception:
                                pass
                    try:
                        process.wait(timeout=2.0)
                    except Exception:
                        terminate_process(process)
                    self.process = None

                if self.is_stopped:
                    return

                stdout = t.stdout
                stderr = t.stderr

                if process.returncode != 0:
                    raise RuntimeError(f"Inference process failed:\n{stderr}")
                    
                self.progress.emit(70)
                
                try:
                    results = json.loads(stdout)
                except Exception as e:
                    raise RuntimeError(f"Failed to parse worker output: {e}\nStdout snippet: {stdout[:200]}")
                
                to_cache = {}
                for r in results:
                    url = urls[r["id"]]
                    if url:
                        to_cache[url] = json.dumps(r["topics"])
                
                if to_cache:
                    database.save_model_cache('TOPIC', model_hash, to_cache)
            else:
                self.log_msg.emit("All articles found in Topic model cache. Skipping model inference.")
                    
            combined_results = {}
            for r in results:
                combined_results[r["id"]] = r["topics"]
            
            for i in range(total):
                url = urls[i]
                if url and url in cache_hits:
                    raw_topics = json.loads(cache_hits[url])
                elif i in combined_results:
                    raw_topics = combined_results[i]
                else:
                    raw_topics = []
                
                filtered = [(t, p) for t, p in raw_topics if p >= self.threshold]
                p_name, p_score, t_json = map_topics_to_labels(
                    filtered, topic_map, self.topic_map_mode, self.model_name,
                    self.ignore_noise, self.include_sidetopics
                )
                new_metas[i, primary_topic_idx] = p_name
                new_metas[i, primary_score_idx] = p_score
                new_metas[i, topics_idx] = t_json

                if i % max(1, total // 10) == 0:
                    self.progress.emit(30 + (i / total) * 60)
            
            new_corpus = Table.from_numpy(
                new_domain,
                new_X,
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
            self.finished.emit((new_corpus, results))
        except Exception as e:
            traceback.print_exc()
            self.error.emit(str(e))

class TopicModelDownloadWorker(QThread):
    progress = pyqtSignal(int)
    log_msg = pyqtSignal(str)
    finished = pyqtSignal(str, bool)

    def __init__(self, model_name, hf_repo, hf_folder):
        super().__init__()
        self.model_name = model_name
        self.hf_repo = hf_repo
        self.hf_folder = hf_folder
        self.process = None
        self.is_stopped = False

    def stop(self):
        self.is_stopped = True
        terminate_process(self.process)

    def run(self):
        downloader_script = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "..", "utils", "models", "downloader.py")
        )
        cmd = [sys.executable, downloader_script, self.hf_repo, self.hf_folder]
        result = False
        try:
            self.log_msg.emit(f"Starting download for {self.model_name} ({self.hf_folder})...")
            self.progress.emit(-1)
            self.process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            for line in iter(self.process.stdout.readline, ''):
                if self.is_stopped:
                    terminate_process(self.process)
                    return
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
                    self.progress.emit(100)
                    self.log_msg.emit(f"{self.model_name} downloaded successfully.")
                    result = True
                    return
                elif line.startswith("ERROR:"):
                    self.log_msg.emit(f"Download error: {line}")
                    result = False
                    return
                else:
                    self.log_msg.emit(line)
            self.process.wait()
            if self.process.returncode == 0:
                self.progress.emit(100)
                result = True
            else:
                result = False
        except Exception as e:
            if not self.is_stopped:
                self.log_msg.emit(f"Failed to start downloader: {e}")
            result = False
        finally:
            if self.process is not None:
                try:
                    if self.process.stdout is not None:
                        self.process.stdout.close()
                except Exception:
                    pass
                try:
                    if self.process.poll() is None:
                        if self.is_stopped:
                            terminate_process(self.process)
                        else:
                            self.process.wait(timeout=2.0)
                except Exception:
                    pass
                self.process = None
            if not self.is_stopped:
                self.finished.emit(self.model_name, result)
