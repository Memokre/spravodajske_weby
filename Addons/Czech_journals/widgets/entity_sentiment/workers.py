import os
import sys
import json
import subprocess
import threading
import numpy as np
from AnyQt.QtCore import QThread, pyqtSignal

from Addons.Czech_journals.utils.models import get_sentiment_model_path, is_sentiment_model_available
from .data_processor import (
    extract_entity_list,
    aggregate_entity_sentiment,
    build_output_tables
)

class EntitySentimentWorker(QThread):
    progress = pyqtSignal(int)
    log_msg = pyqtSignal(str)
    finished = pyqtSignal(object, object, object)
    error = pyqtSignal(str)

    def __init__(self, corpus, entities_table=None, selected_entity_names=None,
                 min_freq=1, use_syntax=True, window_size=0, macro_average=True,
                 num_threads=2, target_col=None, mentions_format="per_sentence"):
        super().__init__()
        self.corpus = corpus
        self.entities_table = entities_table
        self.selected_entity_names = selected_entity_names
        self.min_freq = min_freq
        self.use_syntax = use_syntax
        self.window_size = window_size
        self.macro_average = macro_average
        self.num_threads = num_threads
        self.target_col = target_col
        self.mentions_format = mentions_format
        self.is_stopped = False
        self.process = None

    def stop(self):
        self.is_stopped = True
        if self.process and self.process.poll() is None:
            try:
                self.process.terminate()
            except Exception:
                pass

    def run(self):
        try:
            if self.corpus is None or len(self.corpus) == 0:
                self.finished.emit(None, None, None)
                return

            self.progress.emit(5)
            self.log_msg.emit("Extracting target entities list...")

            entity_dict = extract_entity_list(
                self.corpus,
                entities_table=self.entities_table,
                selected_names=self.selected_entity_names,
                min_freq=self.min_freq,
                target_col=self.target_col
            )

            if not entity_dict:
                self.error.emit("No entities found to analyze. Connect an Entities Table or ensure Corpus contains NER metadata.")
                return

            self.log_msg.emit(f"Tracking {len(entity_dict)} unique target entities.")

            model_dir = get_sentiment_model_path("robeczech")
            if not is_sentiment_model_available("robeczech"):
                self.error.emit("RobeCzech sentiment model is missing. Please download it via Sentiment Labeler widget.")
                return

            dom = self.corpus.domain
            meta_dict = {m.name: m for m in dom.metas}

            url_var = None
            for uname in ("url", "URL", "link", "id"):
                if uname in meta_dict:
                    url_var = meta_dict[uname]
                    break

            title_var = None
            for tname in ("title", "TITLE", "headline"):
                if tname in meta_dict:
                    title_var = meta_dict[tname]
                    break

            articles = []
            for doc_id, row in enumerate(self.corpus):
                text = ""
                if hasattr(row, "get_text"):
                    text = row.get_text()
                elif self.corpus.text_features:
                    text = " ".join(str(row[t]) for t in self.corpus.text_features if str(row[t]).strip())
                else:
                    text = str(row)

                if not text:
                    continue

                url = str(row[url_var]) if url_var is not None else f"doc_{doc_id}"
                title = str(row[title_var]) if title_var is not None else ""
                articles.append({"id": doc_id, "url": url, "title": title, "text": text})

            worker_script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "entity_sentiment_worker.py")
            cmd = [
                sys.executable,
                worker_script,
                model_dir,
                str(self.num_threads)
            ]

            self.log_msg.emit(f"Launching isolated inference worker (threads: {self.num_threads})...")
            self.process = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace"
            )

            payload = {
                "entity_names": list(entity_dict.keys()),
                "articles": articles
            }

            def _write_stdin():
                try:
                    json.dump(payload, self.process.stdin, ensure_ascii=False)
                except Exception:
                    pass
                finally:
                    try:
                        self.process.stdin.close()
                    except Exception:
                        pass

            writer = threading.Thread(target=_write_stdin)
            writer.start()

            mentions_result = []
            for raw_line in iter(self.process.stdout.readline, ""):
                if self.is_stopped:
                    break
                line = raw_line.strip()
                if not line:
                    continue
                try:
                    msg = json.loads(line)
                except Exception:
                    continue

                m_type = msg.get("type")
                if m_type == "progress":
                    val = msg.get("value", 0)
                    t_msg = msg.get("msg", "")
                    self.progress.emit(val)
                    if t_msg:
                        self.log_msg.emit(t_msg)
                elif m_type == "done":
                    mentions_result = msg.get("mentions", [])
                    break

            writer.join(timeout=1.0)
            self.process.wait()

            if self.is_stopped:
                self.log_msg.emit("Inference stopped by user.")
                return

            if not mentions_result:
                self.log_msg.emit("No mentions found for the selected entities in this corpus.")
                ent_tbl, ment_tbl, enr_corp = build_output_tables([], [], self.corpus, mentions_format=self.mentions_format)
                self.finished.emit(ent_tbl, ment_tbl, enr_corp)
                return

            for m in mentions_result:
                m["type"] = entity_dict.get(m["entity"], "")

            self.progress.emit(92)
            self.log_msg.emit(f"Aggregating metrics for {len(mentions_result)} classified mentions...")
            aggregated = aggregate_entity_sentiment(mentions_result, macro=self.macro_average)

            self.progress.emit(97)
            self.log_msg.emit("Assembling output tables...")
            ent_table, ment_table, enriched_corpus = build_output_tables(aggregated, mentions_result, self.corpus, mentions_format=self.mentions_format)

            self.progress.emit(100)
            self.log_msg.emit(f"Entity sentiment analysis completed successfully: {len(aggregated)} unique entities.")
            self.finished.emit(ent_table, ment_table, enriched_corpus)

        except Exception as e:
            import traceback
            err = f"Worker Exception: {e}\n{traceback.format_exc()}"
            self.error.emit(err)
