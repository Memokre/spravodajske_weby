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

from Addons.Czech_journals.utils.models import get_ner_model_path


class ModelDownloadWorker(QThread):
    progress = pyqtSignal(int)
    log_msg = pyqtSignal(str)
    finished = pyqtSignal(str, bool)

    def __init__(self, engine, widgets_dir=None):
        super().__init__()
        self.engine = engine
        self.widgets_dir = widgets_dir or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def run(self):
        checker_script = os.path.join(self.widgets_dir, "ner", "ner_model_checker.py")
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

    def __init__(self, corpus, engine, enabled_cats, lemmatize_entities=True, num_threads=1, clear_article_cache=False, clear_word_cache=False, widgets_dir=None, addon_root=None):
        super().__init__()
        self.corpus = corpus
        self.engine = engine
        self.enabled_cats = enabled_cats
        self.lemmatize_entities = lemmatize_entities
        self.num_threads = num_threads
        self.clear_article_cache = clear_article_cache
        self.clear_word_cache = clear_word_cache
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

            if self.clear_article_cache or self.clear_word_cache:
                try:
                    database.init_db()
                    conn = database.get_connection()
                    c = conn.cursor()
                    if self.clear_article_cache:
                        c.execute("DELETE FROM model_cache WHERE task_type = 'NER'")
                        self.log_msg.emit("NER article cache wiped.")
                    if self.clear_word_cache:
                        c.execute("DELETE FROM stanza_cache")
                        self.log_msg.emit("Shared word cache wiped.")
                    conn.commit()
                    conn.close()
                except Exception as e:
                    self.log_msg.emit(f"Failed to clear cache: {e}")

            model_config = json.dumps({"engine": self.engine, "normalized": self.lemmatize_entities, "v": 2}, ensure_ascii=False, sort_keys=True)
            model_hash = hashlib.md5(model_config.encode('utf-8')).hexdigest()
            in_row_target_config = json.dumps({"active": sorted(self.enabled_cats), "engine": self.engine, "normalized": self.lemmatize_entities, "v": 2}, ensure_ascii=False, sort_keys=True)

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
            if not self.clear_article_cache:
                try:
                    valid_urls = [u for u in urls if u]
                    db_cache = database.get_model_cache(valid_urls, "NER", model_hash)
                except Exception:
                    pass

            cached_results = {}
            to_infer = []
            requested_cats = set(self.enabled_cats)

            for i in range(total):
                if self.is_stopped:
                    return

                url = urls[i]
                db_row = db_cache.get(url)
                in_row_config = str(self.corpus.metas[i, cfg_idx]) if cfg_idx >= 0 else ""

                if not self.clear_article_cache and in_row_config == in_row_target_config and per_idx >= 0:
                    cached_results[i] = {
                        "NER_PER": str(self.corpus.metas[i, per_idx]) if per_idx >= 0 else "",
                        "NER_ORG": str(self.corpus.metas[i, org_idx]) if org_idx >= 0 else "",
                        "NER_LOC": str(self.corpus.metas[i, loc_idx]) if loc_idx >= 0 else "",
                        "NER_MISC": str(self.corpus.metas[i, misc_idx]) if misc_idx >= 0 else ""
                    }
                elif not self.clear_article_cache and db_row:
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
                model_path = self.nametag_path if self.engine == "nametag" else self.robeczech_path

                worker_script = os.path.join(self.widgets_dir, "ner", "ner_worker.py")
                cats_arg = "PERSON,ORGANIZATION,LOCATION,MISC"
                cmd = [sys.executable, worker_script, self.engine, model_path, cats_arg, str(self.lemmatize_entities), str(self.num_threads)]

                process = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8')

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
                writer_thread = threading.Thread(target=_write_stdin)
                writer_thread.start()

                stdout_data_container = []
                def _read_stdout():
                    try:
                        stdout_data_container.append(process.stdout.read())
                    except:
                        pass
                reader_thread = threading.Thread(target=_read_stdout)
                reader_thread.start()

                worker_errors = []
                for line in iter(process.stderr.readline, ''):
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
                    else:
                        worker_errors.append(line)

                writer_thread.join()
                reader_thread.join()
                process.wait()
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
                    if url_val:
                        res = results_map.get(item_id, {})
                        db_records[url_val] = json.dumps({
                            "NER_PER": res.get("NER_PER", ""),
                            "NER_ORG": res.get("NER_ORG", ""),
                            "NER_LOC": res.get("NER_LOC", ""),
                            "NER_MISC": res.get("NER_MISC", ""),
                            "_cats": ["LOCATION", "MISC", "ORGANIZATION", "PERSON"]
                        }, ensure_ascii=False)
                database.save_model_cache("NER", model_hash, db_records)
            else:
                self.log_msg.emit(f"All {total} articles loaded from cache with matching config.")

            self.progress.emit(95)

            var_person = StringVariable("NER_PER")
            var_org = StringVariable("NER_ORG")
            var_loc = StringVariable("NER_LOC")
            var_misc = StringVariable("NER_MISC")
            var_config = StringVariable("NER_CONFIG")
            var_json = StringVariable("NER_JSON")

            existing_metas = list(self.corpus.domain.metas)
            existing_metas = [m for m in existing_metas if m.name not in ("entities_person", "entities_org", "entities_loc", "entities_misc", "entities_json", "ner_per", "ner_org", "ner_loc", "ner_misc", "ner_config", "ner_json", "NER_JSON")]

            for v in [var_person, var_org, var_loc, var_misc, var_config, var_json]:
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
            idx_json = new_domain.metas.index(var_json)

            for i in range(total):
                if i in cached_results:
                    res = cached_results[i]
                else:
                    res = results_map.get(i, {})

                p_list = [x.strip() for x in res.get("NER_PER", "").split(",") if x.strip()] if "PERSON" in self.enabled_cats else []
                o_list = [x.strip() for x in res.get("NER_ORG", "").split(",") if x.strip()] if "ORGANIZATION" in self.enabled_cats else []
                l_list = [x.strip() for x in res.get("NER_LOC", "").split(",") if x.strip()] if "LOCATION" in self.enabled_cats else []
                m_list = [x.strip() for x in res.get("NER_MISC", "").split(",") if x.strip()] if "MISC" in self.enabled_cats else []

                ner_dict = {
                    "PERSON": p_list,
                    "ORGANIZATION": o_list,
                    "LOCATION": l_list,
                    "MISC": m_list
                }

                new_metas[i, idx_person] = ", ".join(p_list)
                new_metas[i, idx_org] = ", ".join(o_list)
                new_metas[i, idx_loc] = ", ".join(l_list)
                new_metas[i, idx_misc] = ", ".join(m_list)
                new_metas[i, idx_json] = json.dumps(ner_dict, ensure_ascii=False)
                new_metas[i, idx_config] = in_row_target_config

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
