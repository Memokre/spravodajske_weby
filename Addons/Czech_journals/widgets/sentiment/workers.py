import os
import sys
import json
import traceback
import subprocess
import threading

from AnyQt.QtCore import pyqtSignal, QThread

from Addons.Czech_journals.utils.models import get_sentiment_model_path
from Addons.Czech_journals.widgets.common.download_worker import SubprocessDownloadWorker, terminate_process
from Addons.Czech_journals.widgets.sentiment.data_processor import (
    compute_task_hashes,
    clear_sentiment_cache,
    extract_texts_to_infer,
    save_stage_records,
    build_output_tables
)


class SentimentDownloadWorker(SubprocessDownloadWorker):
    def __init__(self, model_key, widgets_dir=None):
        base_dir = widgets_dir or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        checker_script = os.path.join(base_dir, "sentiment", "sentiment_model_checker.py")
        super().__init__(model_key, checker_script)
        self.widgets_dir = base_dir


class SentimentInferenceWorker(QThread):
    progress = pyqtSignal(int)
    log_msg = pyqtSignal(str)
    finished = pyqtSignal(object, object)
    error = pyqtSignal(str)

    def __init__(self, corpus, analyze_polarity=True, polarity_model_key="robeczech",
                 analyze_emotion=True, emotion_model_key="emotion_roberta",
                 is_multi=False, num_threads=2, clear_article_cache=False, widgets_dir=None,
                 sentiment_method="transformer", ml_classifier="logreg",
                 temperature=1.0, neutral_prior_boost=1.0, uncertain_threshold=0.0,
                 use_subjectivity_filter=False, subjectivity_threshold=0.15,
                 include_sentence_evidence=False):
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
        self.sentiment_method = sentiment_method
        self.ml_classifier = ml_classifier
        self.temperature = temperature
        self.neutral_prior_boost = neutral_prior_boost
        self.uncertain_threshold = uncertain_threshold
        self.use_subjectivity_filter = use_subjectivity_filter
        self.subjectivity_threshold = subjectivity_threshold
        self.include_sentence_evidence = include_sentence_evidence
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

            run_transformer_pol = self.analyze_polarity and self.sentiment_method == "transformer"
            pol_hash, emo_hash = compute_task_hashes(self.polarity_model_key, self.emotion_model_key)

            extracted = extract_texts_to_infer(
                self.corpus,
                run_transformer_pol,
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

            if to_infer and (run_transformer_pol or self.analyze_emotion):
                non_empty_ids = {item["id"] for item in to_infer if item.get("text", "").strip()}
                self.log_msg.emit(
                    f"Found {len(cached_results)} cached articles. Running transformer inference for {len(to_infer)} articles..."
                )

                pol_model_path = get_sentiment_model_path(self.polarity_model_key) if run_transformer_pol else ""
                emo_model_path = get_sentiment_model_path(self.emotion_model_key) if self.analyze_emotion else ""

                worker_script = os.path.join(self.widgets_dir, "sentiment", "sentiment_worker.py")
                threads_desc = f"{self.num_threads} CPU threads (Multi-threaded)" if self.is_multi else "1 CPU thread (Single-threaded)"
                self.log_msg.emit(f"Worker configuration: {threads_desc}")

                cmd = [
                    sys.executable,
                    worker_script,
                    str(run_transformer_pol),
                    pol_model_path,
                    str(self.analyze_emotion),
                    emo_model_path,
                    str(self.num_threads)
                ]

                self.process = subprocess.Popen(
                    cmd,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    errors="replace"
                )
                process = self.process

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

                writer_thread = threading.Thread(target=_write_stdin, daemon=True)
                writer_thread.start()

                def _read_stdout():
                    try:
                        for raw_line in iter(process.stdout.readline, ""):
                            if self.is_stopped:
                                break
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
                                    if u_val and d_val and i_id in non_empty_ids:
                                        db_records[u_val] = json.dumps(d_val, ensure_ascii=False)
                                if not self.is_stopped:
                                    save_stage_records(task_name, stage_hash, db_records)
                    except Exception:
                        pass

                reader_thread = threading.Thread(target=_read_stdout, daemon=True)
                reader_thread.start()

                worker_errors = []
                try:
                    for line in iter(process.stderr.readline, ""):
                        if self.is_stopped:
                            terminate_process(process)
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
            elif run_transformer_pol or self.analyze_emotion:
                self.log_msg.emit(f"All {total} transformer articles loaded from cache.")

            from Addons.Czech_journals.utils.corpus import extract_row_text, find_corpus_variable, resolve_text_variable
            from Addons.Czech_journals.widgets.sentiment.methods import (
                score_lexicon_text,
                lexicon_score_to_record,
                compute_sentence_evidence,
                run_classical_ml_polarity,
            )
            from Addons.Czech_journals.widgets.sentiment.calibration import compute_subjectivity_score

            needs_texts = (
                (self.analyze_polarity and self.sentiment_method in ("lexicon", "classical_ml"))
                or self.include_sentence_evidence
                or self.use_subjectivity_filter
            )
            all_texts = []
            if needs_texts:
                text_var = resolve_text_variable(self.corpus, prefer_raw=True)
                for i in range(total):
                    if self.is_stopped:
                        return
                    t_val = extract_row_text(self.corpus, i, text_var=text_var) or ""
                    if title_idx >= 0:
                        t_title = str(self.corpus.metas[i, title_idx] or "").strip()
                        if t_title and t_title not in t_val:
                            t_val = f"{t_title}. {t_val}".strip()
                    all_texts.append(t_val)

            if self.analyze_polarity and self.sentiment_method == "lexicon":
                self.log_msg.emit(f"Running Czech Lexicon (SubLex-style) polarity scoring on {total} articles...")
                for i in range(total):
                    if self.is_stopped:
                        return
                    sc, cov, hits = score_lexicon_text(all_texts[i])
                    if i not in results_map:
                        results_map[i] = {}
                    results_map[i]["polarity"] = lexicon_score_to_record(sc, cov, hits)
            elif self.analyze_polarity and self.sentiment_method == "classical_ml":
                self.log_msg.emit(f"Running Classical ML (TF-IDF + {self.ml_classifier.upper()}) on {total} articles...")
                gold_var = find_corpus_variable(
                    list(self.corpus.domain.variables) + list(self.corpus.domain.metas),
                    ["gold_polarity", "true_polarity", "Polarity", "sentiment", "label"],
                )
                gold_vals = None
                if gold_var is not None:
                    gold_vals = [self.corpus[i, gold_var].value if hasattr(self.corpus[i, gold_var], "value") else self.corpus[i, gold_var] for i in range(total)]
                ml_records, ml_info = run_classical_ml_polarity(all_texts, classifier_type=self.ml_classifier, gold_labels=gold_vals)
                if ml_info.get("used_silver"):
                    self.log_msg.emit("Classical ML fitted with lexicon silver labels (no gold polarity column detected).")
                else:
                    self.log_msg.emit("Classical ML fitted on corpus polarity labels.")
                for i, rec in enumerate(ml_records):
                    if i not in results_map:
                        results_map[i] = {}
                    results_map[i]["polarity"] = rec

            evidence_map = {}
            subjectivity_map = {}
            if self.include_sentence_evidence or self.use_subjectivity_filter:
                for i in range(total):
                    if self.is_stopped:
                        return
                    ev = compute_sentence_evidence(all_texts[i])
                    if self.include_sentence_evidence:
                        evidence_map[i] = ev
                    if self.use_subjectivity_filter:
                        subjectivity_map[i] = compute_subjectivity_score(all_texts[i], ev)

            self.progress.emit(92)

            result_corpus, details_table = build_output_tables(
                self.corpus,
                urls,
                title_idx,
                cached_results,
                results_map,
                self.analyze_polarity,
                self.analyze_emotion,
                temperature=self.temperature,
                neutral_prior_boost=self.neutral_prior_boost,
                uncertain_threshold=self.uncertain_threshold,
                use_subjectivity_filter=self.use_subjectivity_filter,
                subjectivity_threshold=self.subjectivity_threshold,
                include_sentence_evidence=self.include_sentence_evidence,
                include_coverage=(self.sentiment_method == "lexicon"),
                evidence_map=evidence_map,
                subjectivity_map=subjectivity_map,
            )

            self.progress.emit(100)
            self.finished.emit(result_corpus, details_table)

        except Exception as e:
            self.error.emit(f"{e}\n{traceback.format_exc()}")
