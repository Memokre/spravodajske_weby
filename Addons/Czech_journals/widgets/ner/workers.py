import os
import sys
import json
import traceback
import subprocess
import hashlib
import numpy as np

from AnyQt.QtCore import pyqtSignal, QThread
from Orange.data import StringVariable, Domain, Table

try:
    from orangecontrib.text.corpus import Corpus
except ImportError:
    Corpus = None

from Addons.Czech_journals.utils.corpus import (
    CONFIGDATA_META,
    extract_row_text,
    find_corpus_variable,
    read_configdata_section,
    resolve_text_variable,
)
from Addons.Czech_journals.utils.models import get_ner_model_path
from Addons.Czech_journals.widgets.common.download_worker import SubprocessDownloadWorker
from .output_builder import build_ner_output_corpus


class ModelDownloadWorker(SubprocessDownloadWorker):
    def __init__(self, engine, widgets_dir=None):
        base_dir = widgets_dir or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        checker_script = os.path.join(base_dir, "ner", "ner_model_checker.py")
        super().__init__(engine, checker_script)
        self.engine = engine
        self.widgets_dir = base_dir


class NERInferenceWorker(QThread):
    progress = pyqtSignal(float)
    log_msg = pyqtSignal(str)
    finished = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, corpus, engine, enabled_cats, lemmatize_entities=True, num_threads=1, widgets_dir=None, addon_root=None):
        super().__init__()
        self.corpus = corpus
        self.engine = engine
        self.enabled_cats = enabled_cats
        self.lemmatize_entities = lemmatize_entities
        self.num_threads = num_threads
        self.is_stopped = False
        self.widgets_dir = widgets_dir or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.addon_root = addon_root or os.path.abspath(os.path.join(self.widgets_dir, '..'))
        self.nametag_path = get_ner_model_path("nametag")
        self.robeczech_path = get_ner_model_path("robeczech")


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

            model_config = json.dumps({"engine": self.engine, "normalized": self.lemmatize_entities, "v": 2}, ensure_ascii=False, sort_keys=True)
            model_hash = hashlib.md5(model_config.encode('utf-8')).hexdigest()
            in_row_target_config = json.dumps({"active": sorted(self.enabled_cats), "engine": self.engine, "normalized": self.lemmatize_entities, "v": 2}, ensure_ascii=False, sort_keys=True)

            meta_names = [m.name for m in self.corpus.domain.metas]
            text_var = resolve_text_variable(self.corpus, prefer_raw=True)
            title_idx = meta_names.index("title") if "title" in meta_names else -1
            url_idx = meta_names.index("url") if "url" in meta_names else -1
            cd_var = find_corpus_variable(list(self.corpus.domain.metas), [CONFIGDATA_META])
            cfg_idx = meta_names.index("NER_CONFIG") if "NER_CONFIG" in meta_names else -1
            per_idx = meta_names.index("NER_PER") if "NER_PER" in meta_names else -1
            org_idx = meta_names.index("NER_ORG") if "NER_ORG" in meta_names else -1
            loc_idx = meta_names.index("NER_LOC") if "NER_LOC" in meta_names else -1
            misc_idx = meta_names.index("NER_MISC") if "NER_MISC" in meta_names else -1

            urls = [str(self.corpus.metas[i, url_idx]).strip() if url_idx >= 0 else "" for i in range(total)]
            doc_texts = []
            cache_keys = []
            for i in range(total):
                text_parts = []
                if title_idx >= 0 and (text_var is None or text_var.name != "title"):
                    t_val = self.corpus.metas[i, title_idx]
                    if t_val and not (isinstance(t_val, float) and np.isnan(t_val)):
                        text_parts.append(str(t_val))
                body_part = extract_row_text(self.corpus, i, text_var=text_var)
                if body_part:
                    text_parts.append(body_part)
                doc_text = " ".join(text_parts).strip()
                doc_texts.append(doc_text)
                cache_keys.append(database.make_cache_key(urls[i], doc_text))

            db_cache = {}
            try:
                valid_keys = [ck for ck in cache_keys if ck]
                if valid_keys:
                    db_cache = database.get_model_cache(valid_keys, "NER", model_hash)
            except Exception:
                pass

            cached_results = {}
            to_infer = []
            requested_cats = set(self.enabled_cats)

            for i in range(total):
                if self.is_stopped:
                    return

                ck = cache_keys[i]
                db_row = db_cache.get(ck) if ck else None
                in_row_config = ""
                if cd_var is not None:
                    cd_cfg = read_configdata_section(self.corpus[i], "ner_config", var=cd_var)
                    if cd_cfg:
                        in_row_config = str(cd_cfg)
                if not in_row_config and cfg_idx >= 0:
                    in_row_config = str(self.corpus.metas[i, cfg_idx])

                if in_row_config == in_row_target_config and per_idx >= 0:
                    cached_results[i] = {
                        "NER_PER": str(self.corpus.metas[i, per_idx]) if per_idx >= 0 else "",
                        "NER_ORG": str(self.corpus.metas[i, org_idx]) if org_idx >= 0 else "",
                        "NER_LOC": str(self.corpus.metas[i, loc_idx]) if loc_idx >= 0 else "",
                        "NER_MISC": str(self.corpus.metas[i, misc_idx]) if misc_idx >= 0 else ""
                    }
                elif db_row:
                    parsed_res = None
                    try:
                        parsed_res = json.loads(db_row)
                    except Exception:
                        parsed_res = None

                    cached_cats = set(parsed_res.get("_cats", [])) if parsed_res else set()
                    if parsed_res and requested_cats.issubset(cached_cats):
                        cached_results[i] = {
                            "NER_PER": parsed_res.get("NER_PER", ""),
                            "NER_ORG": parsed_res.get("NER_ORG", ""),
                            "NER_LOC": parsed_res.get("NER_LOC", ""),
                            "NER_MISC": parsed_res.get("NER_MISC", "")
                        }
                    else:
                        to_infer.append({"id": i, "text": doc_texts[i], "url": ck or ""})
                else:
                    to_infer.append({"id": i, "text": doc_texts[i], "url": ck or ""})

            results_map = {}
            if to_infer:
                self.log_msg.emit(f"Found {len(cached_results)} cached articles. Extracting entities for {len(to_infer)} articles...")
                model_path = self.nametag_path if self.engine == "nametag" else self.robeczech_path

                worker_script = os.path.join(self.widgets_dir, "ner", "ner_worker.py")
                cats_arg = "PERSON,ORGANIZATION,LOCATION,MISC"
                cmd = [sys.executable, worker_script, self.engine, model_path, cats_arg, str(self.lemmatize_entities), str(self.num_threads)]

                from Addons.Czech_journals.widgets.common.download_worker import terminate_process
                self.process = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8')
                process = self.process

                def _write_stdin():
                    try:
                        json.dump(to_infer, process.stdin, ensure_ascii=False)
                    except:
                        pass
                    finally:
                        try:
                            process.stdin.close()
                        except:
                            pass
                
                import threading
                writer_thread = threading.Thread(target=_write_stdin, daemon=True)
                writer_thread.start()

                stdout_data_container = []
                def _read_stdout():
                    try:
                        stdout_data_container.append(process.stdout.read())
                    except:
                        pass
                reader_thread = threading.Thread(target=_read_stdout, daemon=True)
                reader_thread.start()

                worker_errors = []
                try:
                    for line in iter(process.stderr.readline, ''):
                        if self.is_stopped:
                            terminate_process(process)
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
                        else:
                            worker_errors.append(line)
                finally:
                    if self.is_stopped:
                        terminate_process(process)
                    writer_thread.join(timeout=2.0)
                    reader_thread.join(timeout=2.0)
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
                if process.returncode != 0:
                    err_text = "\n".join(worker_errors)
                    raise RuntimeError(f"NER inference worker failed with code {process.returncode}\nStderr:\n{err_text}")

                stdout_data = stdout_data_container[0] if stdout_data_container else ''
                try:
                    inferred_results = json.loads(stdout_data)
                except Exception as e:
                    raise RuntimeError(f"Failed to parse worker output: {e}\nStdout snippet: {stdout_data[:200]}")

                for res in inferred_results:
                    results_map[res["id"]] = res

                db_records = {}

                for item in to_infer:
                    item_id = item["id"]
                    url_val = item["url"]
                    if url_val and item.get("text", "").strip() and item_id in results_map:
                        res = results_map[item_id]
                        db_records[url_val] = json.dumps({
                            "NER_PER": res.get("NER_PER", ""),
                            "NER_ORG": res.get("NER_ORG", ""),
                            "NER_LOC": res.get("NER_LOC", ""),
                            "NER_MISC": res.get("NER_MISC", ""),
                            "_cats": ["LOCATION", "MISC", "ORGANIZATION", "PERSON"]
                        }, ensure_ascii=False)
                if db_records:
                    database.save_model_cache("NER", model_hash, db_records)
            else:
                self.log_msg.emit(f"All {total} articles loaded from cache with matching config.")

            self.progress.emit(95)
            new_corpus = build_ner_output_corpus(
                self.corpus, cached_results, results_map, self.enabled_cats, in_row_target_config
            )
            self.progress.emit(100)
            self.finished.emit(new_corpus)

        except Exception as e:
            traceback.print_exc()
            self.error.emit(str(e))
