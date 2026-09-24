import os
import sys
import subprocess
import traceback
import numpy as np
from AnyQt.QtCore import pyqtSignal, QThread

from .models import load_similarity_engine, compute_embeddings
from .clustering import compute_similarity_matrix, cluster_articles, compute_group_statistics
from .debug_logger import init_crash_handlers, log_trace, log_error

import pickle
import uuid

from Addons.Czech_journals.utils.corpus import split_ner_tokens

class SimilarityWorker(QThread):
    progress = pyqtSignal(float)
    log_msg = pyqtSignal(str)
    finished = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(
        self,
        corpus,
        basis="content",
        model_meta=None,
        text_attr="",
        topic_attr="",
        topic_metric="cosine",
        ner_attrs=None,
        ner_metric="jaccard",
        min_shared=1,
        threshold=0.92,
        num_threads=4
    ):
        super().__init__()
        self.corpus = corpus
        self.basis = basis
        self.model_meta = model_meta
        self.text_attr = text_attr
        self.topic_attr = topic_attr
        self.topic_metric = topic_metric
        self.ner_attrs = ner_attrs or []
        self.ner_metric = ner_metric
        self.min_shared = min_shared
        self.threshold = threshold
        self.num_threads = num_threads
        self.is_stopped = False
        self.process = None

    def stop(self):
        self.is_stopped = True
        if self.process:
            try:
                self.process.terminate()
            except Exception:
                pass

    def run(self):
        tmp_in = ""
        tmp_out = ""
        try:
            init_crash_handlers()
            if not self.corpus or len(self.corpus) == 0:
                self.finished.emit(None)
                return
            log_trace("SimilarityWorker.start", f"articles={len(self.corpus)}, basis={self.basis}")
            self.log_msg.emit(f"Preparing {self.basis.upper()} similarity task for {len(self.corpus)} articles...")
            self.progress.emit(5.0)

            title_col_idx = -1
            title_is_meta = True
            for i, m in enumerate(self.corpus.domain.metas):
                if m.name.lower() in ("title", "nadpis"):
                    title_col_idx = i
                    title_is_meta = True
                    break

            titles = []
            for row_idx in range(len(self.corpus)):
                t_val = ""
                if title_col_idx >= 0:
                    raw_title = self.corpus.metas[row_idx, title_col_idx] if title_is_meta else self.corpus.X[row_idx, title_col_idx]
                    if raw_title is not None and not (isinstance(raw_title, float) and np.isnan(raw_title)):
                        t_val = str(raw_title).strip()
                if not t_val:
                    t_val = f"Article {row_idx + 1}"
                titles.append(t_val)

            payload = {
                "basis": self.basis,
                "titles": titles,
                "threshold": self.threshold
            }

            if self.basis == "content":
                texts = []
                text_col_idx = -1
                text_is_meta = True
                for i, m in enumerate(self.corpus.domain.metas):
                    if m.name == self.text_attr:
                        text_col_idx = i
                        text_is_meta = True
                        break
                if text_col_idx == -1:
                    for i, v in enumerate(self.corpus.domain.attributes):
                        if v.name == self.text_attr:
                            text_col_idx = i
                            text_is_meta = False
                            break
                for row_idx in range(len(self.corpus)):
                    if self.is_stopped:
                        return
                    t_val = ""
                    if text_col_idx >= 0:
                        raw_val = self.corpus.metas[row_idx, text_col_idx] if text_is_meta else self.corpus.X[row_idx, text_col_idx]
                        if raw_val is not None and not (isinstance(raw_val, float) and np.isnan(raw_val)):
                            t_val = str(raw_val).strip()
                    texts.append(t_val)
                payload["texts"] = texts
                payload["model_meta"] = self.model_meta
                payload["num_threads"] = self.num_threads

            elif self.basis == "topics":
                raw_topics = []
                top_col_idx = -1
                top_is_meta = True
                for i, m in enumerate(self.corpus.domain.metas):
                    if m.name == self.topic_attr:
                        top_col_idx = i
                        top_is_meta = True
                        break
                if top_col_idx == -1:
                    for i, v in enumerate(self.corpus.domain.attributes):
                        if v.name == self.topic_attr:
                            top_col_idx = i
                            top_is_meta = False
                            break
                for row_idx in range(len(self.corpus)):
                    if self.is_stopped:
                        return
                    v_str = ""
                    if top_col_idx >= 0:
                        raw_val = self.corpus.metas[row_idx, top_col_idx] if top_is_meta else self.corpus.X[row_idx, top_col_idx]
                        if raw_val is not None and not (isinstance(raw_val, float) and np.isnan(raw_val)):
                            v_str = str(raw_val).strip()
                    raw_topics.append(v_str)
                payload["raw_topics"] = raw_topics
                payload["topic_metric"] = self.topic_metric

            elif self.basis == "ner":
                doc_entity_lists = []
                col_indices = []
                for attr_name in self.ner_attrs:
                    c_idx = -1
                    is_meta = True
                    for i, m in enumerate(self.corpus.domain.metas):
                        if m.name == attr_name:
                            c_idx = i
                            is_meta = True
                            break
                    if c_idx == -1:
                        for i, v in enumerate(self.corpus.domain.attributes):
                            if v.name == attr_name:
                                c_idx = i
                                is_meta = False
                                break
                    if c_idx >= 0:
                        col_indices.append((c_idx, is_meta))
                for row_idx in range(len(self.corpus)):
                    if self.is_stopped:
                        return
                    row_ents = []
                    for c_idx, is_meta in col_indices:
                        raw_val = self.corpus.metas[row_idx, c_idx] if is_meta else self.corpus.X[row_idx, c_idx]
                        if raw_val is not None and not (isinstance(raw_val, float) and np.isnan(raw_val)):
                            toks = split_ner_tokens(str(raw_val))
                            row_ents.extend(toks)
                    doc_entity_lists.append(row_ents)
                payload["doc_entity_lists"] = doc_entity_lists
                payload["ner_metric"] = self.ner_metric
                payload["min_shared"] = self.min_shared

            self.progress.emit(10.0)

            cli_script = os.path.abspath(
                os.path.join(os.path.dirname(__file__), "similarity_worker_cli.py")
            )
            from .debug_logger import get_playground_dir
            p_dir = get_playground_dir()
            run_id = uuid.uuid4().hex[:8]
            tmp_in = os.path.join(p_dir, f"tmp_sim_in_{run_id}.pkl")
            tmp_out = os.path.join(p_dir, f"tmp_sim_out_{run_id}.pkl")

            with open(tmp_in, "wb") as f:
                pickle.dump(payload, f, protocol=pickle.HIGHEST_PROTOCOL)

            cmd = [
                sys.executable,
                cli_script,
                "--input", tmp_in,
                "--output", tmp_out
            ]

            log_trace("Subprocess_launch", f"cmd={cmd}")
            self.process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace"
            )

            error_lines = []
            for line in iter(self.process.stderr.readline, ""):
                if self.is_stopped:
                    try:
                        self.process.terminate()
                    except Exception:
                        pass
                    return
                line = line.strip()
                if not line:
                    continue
                if line.startswith("STATUS:"):
                    self.log_msg.emit(line[7:].strip())
                elif line.startswith("PROGRESS:"):
                    try:
                        p_val = float(line[9:].strip())
                        self.progress.emit(p_val)
                    except ValueError:
                        pass
                elif line.startswith("ERROR:"):
                    error_lines.append(line[6:].strip())
                elif line == "SUCCESS":
                    pass
                else:
                    self.log_msg.emit(line)

            self.process.wait()

            if self.is_stopped:
                return

            if self.process.returncode != 0:
                err_text = " ".join(error_lines) if error_lines else f"Subprocess exited with code {self.process.returncode}"
                log_error("SimilarityWorker.subprocess", ValueError(err_text))
                self.error.emit(err_text)
                return

            if not os.path.isfile(tmp_out):
                err_text = "Subprocess finished without output file."
                log_error("SimilarityWorker.output_missing", FileNotFoundError(err_text))
                self.error.emit(err_text)
                return

            with open(tmp_out, "rb") as f:
                result = pickle.load(f)

            log_trace("SimilarityWorker.done_emitting_result")
            self.progress.emit(100.0)
            self.finished.emit(result)
        except Exception as e:
            log_error("SimilarityWorker.run", e)
            traceback.print_exc()
            self.error.emit(str(e))
        finally:
            if tmp_in and os.path.isfile(tmp_in):
                try:
                    os.remove(tmp_in)
                except Exception:
                    pass
            if tmp_out and os.path.isfile(tmp_out):
                try:
                    os.remove(tmp_out)
                except Exception:
                    pass

class SimilarityDownloadWorker(QThread):
    progress = pyqtSignal(int)
    log_msg = pyqtSignal(str)
    finished = pyqtSignal(str, bool)

    def __init__(self, model_key, hf_repo, hf_folder):
        super().__init__()
        self.model_key = model_key
        self.hf_repo = hf_repo
        self.hf_folder = hf_folder

    def run(self):
        downloader_script = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "..", "utils", "models", "downloader.py")
        )
        cmd = [sys.executable, downloader_script, self.hf_repo, self.hf_folder]
        try:
            self.log_msg.emit(f"Initiating download for {self.model_key} from {self.hf_repo}/{self.hf_folder}...")
            self.progress.emit(10)
            process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            for line in iter(process.stdout.readline, ""):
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
                    self.log_msg.emit(f"{self.model_key} downloaded and verified.")
                    self.finished.emit(self.model_key, True)
                    return
                elif line.startswith("ERROR:"):
                    self.log_msg.emit(f"Download error: {line}")
                    self.finished.emit(self.model_key, False)
                    return
                else:
                    self.log_msg.emit(line)
            process.wait()
            if process.returncode == 0:
                self.progress.emit(100)
                self.finished.emit(self.model_key, True)
            else:
                self.finished.emit(self.model_key, False)
        except Exception as e:
            self.log_msg.emit(f"Downloader failed: {e}")
            self.finished.emit(self.model_key, False)
