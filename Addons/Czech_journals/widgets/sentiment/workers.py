import os
import sys
import json
import traceback
import subprocess
import threading

from AnyQt.QtCore import pyqtSignal, QThread

from Addons.Czech_journals.utils.models import get_sentiment_model_path
from Addons.Czech_journals.widgets.sentiment.data_processor import (
    compute_task_hashes,
    clear_sentiment_cache,
    extract_texts_to_infer,
    save_stage_records,
    build_output_tables
)


class SentimentDownloadWorker(QThread):
    progress = pyqtSignal(int)
    log_msg = pyqtSignal(str)
    finished = pyqtSignal(str, bool)

    def __init__(self, model_key, widgets_dir=None):
        super().__init__()
        self.model_key = model_key
        self.widgets_dir = widgets_dir or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def run(self):
        checker_script = os.path.join(self.widgets_dir, "sentiment", "sentiment_model_checker.py")
        cmd = [sys.executable, checker_script, "download", self.model_key]
        try:
            self.log_msg.emit(f"Starting download for {self.model_key} model...")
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
                    self.log_msg.emit(f"{self.model_key} model downloaded successfully.")
                    self.finished.emit(self.model_key, True)
                    return
                elif line.startswith("ERROR_"):
                    self.log_msg.emit(f"Download error: {line}")
                    self.finished.emit(self.model_key, False)
                    return
                else:
                    self.log_msg.emit(line)
            process.wait()
            if process.returncode == 0:
                self.finished.emit(self.model_key, True)
            else:
                self.finished.emit(self.model_key, False)
        except Exception as e:
            self.log_msg.emit(f"Subprocess download exception: {e}")
            self.finished.emit(self.model_key, False)


class SentimentInferenceWorker(QThread):
    progress = pyqtSignal(int)
    log_msg = pyqtSignal(str)
    finished = pyqtSignal(object, object)
    error = pyqtSignal(str)

    def __init__(self, corpus, analyze_polarity=True, polarity_model_key="robeczech",
                 analyze_emotion=True, emotion_model_key="emotion_roberta",
                 is_multi=False, num_threads=2, clear_article_cache=False, widgets_dir=None):
        super().__init__()
        self.corpus = corpus
        self.analyze_polarity = analyze_polarity
        self.polarity_model_key = polarity_model_key
        self.analyze_emotion = analyze_emotion
        self.emotion_model_key = emotion_model_key
        self.is_multi = is_multi
        self.num_threads = num_threads if is_multi else 1
        self.clear_article_cache = clear_article_cache
        self.widgets_dir = widgets_dir or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.is_stopped = False

    def stop(self):
        self.is_stopped = True

    def run(self):
        try:
            if not self.corpus:
                self.finished.emit(None, None)
                return

            self.progress.emit(5)

            if self.clear_article_cache:
                try:
                    clear_sentiment_cache()
                    self.log_msg.emit("Sentiment article cache cleared.")
                except Exception as e:
                    self.log_msg.emit(f"Failed to clear cache: {e}")

            pol_hash, emo_hash = compute_task_hashes(self.polarity_model_key, self.emotion_model_key)

            extracted = extract_texts_to_infer(
                self.corpus,
                self.analyze_polarity,
                pol_hash,
                self.analyze_emotion,
                emo_hash,
                clear_cache=self.clear_article_cache
            )

            total = extracted["total"]
            urls = extracted["urls"]
            title_idx = extracted["title_idx"]
            cached_results = extracted["cached_results"]
            to_infer = extracted["to_infer"]

            results_map = {}

            if to_infer:
                self.log_msg.emit(
                    f"Found {len(cached_results)} cached articles. Running sentiment inference for {len(to_infer)} articles..."
                )

                pol_model_path = get_sentiment_model_path(self.polarity_model_key)
                emo_model_path = get_sentiment_model_path(self.emotion_model_key)

                worker_script = os.path.join(self.widgets_dir, "sentiment", "sentiment_worker.py")
                threads_desc = f"{self.num_threads} CPU threads (Multi-threaded)" if self.is_multi else "1 CPU thread (Single-threaded)"
                self.log_msg.emit(f"Worker configuration: {threads_desc}")

                cmd = [
                    sys.executable,
                    worker_script,
                    str(self.analyze_polarity),
                    pol_model_path,
                    str(self.analyze_emotion),
                    emo_model_path,
                    str(self.num_threads)
                ]

                process = subprocess.Popen(
                    cmd,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    errors="replace"
                )

                def _write_stdin():
                    try:
                        json.dump(to_infer, process.stdin, ensure_ascii=False)
                    except Exception:
                        pass
                    finally:
                        try:
                            process.stdin.close()
                        except Exception:
                            pass

                writer_thread = threading.Thread(target=_write_stdin)
                writer_thread.start()

                def _read_stdout():
                    try:
                        for raw_line in iter(process.stdout.readline, ""):
                            line = raw_line.strip()
                            if not line:
                                continue
                            try:
                                msg = json.loads(line)
                            except Exception:
                                continue
                            if msg.get("type") == "batch":
                                stage = msg.get("stage")
                                records = msg.get("records", [])
                                stage_key = "polarity" if stage == "POL" else "emotion"
                                task_name = "POLARITY" if stage == "POL" else "EMOTION"
                                stage_hash = pol_hash if stage == "POL" else emo_hash
                                db_records = {}
                                for r in records:
                                    i_id = r["id"]
                                    u_val = r.get("url", "")
                                    d_val = r.get("data", {})
                                    if i_id not in results_map:
                                        results_map[i_id] = {}
                                    results_map[i_id][stage_key] = d_val
                                    if u_val:
                                        db_records[u_val] = json.dumps(d_val, ensure_ascii=False)
                                save_stage_records(task_name, stage_hash, db_records)
                    except Exception:
                        pass

                reader_thread = threading.Thread(target=_read_stdout)
                reader_thread.start()

                worker_errors = []
                for line in iter(process.stderr.readline, ""):
                    if self.is_stopped:
                        process.terminate()
                        return
                    line = line.strip()
                    if not line:
                        continue
                    if line.startswith("STATUS:"):
                        self.log_msg.emit(line[7:].strip())
                    elif line.startswith("PROGRESS:"):
                        try:
                            parts = line.split(":")
                            if len(parts) >= 4:
                                stage = parts[1]
                                curr_c, tot_c = parts[2].split("/")
                                curr_a, tot_a = parts[3].split("/")
                                frac = float(curr_c) / float(tot_c) if float(tot_c) > 0 else 1.0
                                stage_title = "Polarity" if stage == "POL" else "Emotion"
                                if stage == "POL":
                                    span_start, span_width = (10, 40) if self.analyze_emotion else (10, 80)
                                else:
                                    span_start, span_width = (50, 40) if self.analyze_polarity else (10, 80)
                                self.progress.emit(int(span_start + frac * span_width))
                                self.log_msg.emit(
                                    f"{stage_title}: {curr_c}/{tot_c} chunks ({int(frac * 100)}%) | Articles: {curr_a}/{tot_a}"
                                )
                            elif len(parts) == 3:
                                stage, prog_str = parts[1], parts[2]
                                curr, tot = prog_str.split("/")
                                frac = float(curr) / float(tot) if float(tot) > 0 else 1.0
                                stage_title = "Polarity" if stage == "POL" else "Emotion"
                                if stage == "POL":
                                    span_start, span_width = (10, 40) if self.analyze_emotion else (10, 80)
                                else:
                                    span_start, span_width = (50, 40) if self.analyze_polarity else (10, 80)
                                self.progress.emit(int(span_start + frac * span_width))
                                self.log_msg.emit(f"{stage_title}: {curr}/{tot} ({int(frac * 100)}%)")
                            else:
                                prog_str = parts[1]
                                curr, tot = prog_str.split("/")
                                frac = float(curr) / float(tot) if float(tot) > 0 else 1.0
                                self.progress.emit(int(10 + frac * 80))
                        except Exception:
                            pass
                    elif line.startswith("LOADING_"):
                        self.log_msg.emit(f"Worker status: {line}")
                    else:
                        worker_errors.append(line)

                writer_thread.join()
                reader_thread.join()
                process.wait()

                if process.returncode != 0:
                    err_txt = "\n".join(worker_errors)
                    raise RuntimeError(f"Sentiment worker failed with code {process.returncode}\n{err_txt}")

                db_records_pol = {}
                db_records_emo = {}

                for item in to_infer:
                    item_id = item["id"]
                    url_val = item["url"]
                    if not url_val:
                        continue
                    res = results_map.get(item_id, results_map.get(str(item_id), {}))
                    if self.analyze_polarity and "polarity" in res:
                        db_records_pol[url_val] = json.dumps(res["polarity"], ensure_ascii=False)
                    if self.analyze_emotion and "emotion" in res:
                        db_records_emo[url_val] = json.dumps(res["emotion"], ensure_ascii=False)

                save_stage_records("POLARITY", pol_hash, db_records_pol)
                save_stage_records("EMOTION", emo_hash, db_records_emo)
            else:
                self.log_msg.emit(f"All {total} articles loaded from cache.")

            self.progress.emit(92)

            result_corpus, details_table = build_output_tables(
                self.corpus,
                urls,
                title_idx,
                cached_results,
                results_map,
                self.analyze_polarity,
                self.analyze_emotion
            )

            self.progress.emit(100)
            self.finished.emit(result_corpus, details_table)

        except Exception as e:
            self.error.emit(f"{e}\n{traceback.format_exc()}")
