import os
import sys
import json
import hashlib
import subprocess
import threading
import numpy as np
from AnyQt.QtCore import QThread, pyqtSignal

from Addons.Czech_journals.utils.models import get_sentiment_model_path, is_sentiment_model_available
from Addons.Czech_journals.utils import database
from .data_processor import (
    extract_entity_list,
    extract_entity_mentions_from_article,
    aggregate_entity_sentiment,
    build_output_tables
)
from .lexicon_scorer import score_mention_lexicon


def _build_model_hash(
    model_dir,
    track_roles=True,
    track_anaphora=True,
    text_col="Auto-detect",
    use_syntax=True,
    window_size=0,
):
    onnx_path = os.path.join(model_dir, "model_quantized.onnx")
    if not os.path.isfile(onnx_path):
        onnx_path = os.path.join(model_dir, "model.onnx")
    base_key = model_dir
    if os.path.isfile(onnx_path):
        mtime = os.path.getmtime(onnx_path)
        base_key = f"{onnx_path}_{mtime}"
    config_suffix = f"_r_{track_roles}_a_{track_anaphora}_t_{text_col}_s_{use_syntax}_w_{window_size}_v2_gate3"
    return hashlib.md5(f"{base_key}{config_suffix}".encode("utf-8")).hexdigest()


class EntitySentimentWorker(QThread):
    progress = pyqtSignal(int)
    log_msg = pyqtSignal(str)
    finished = pyqtSignal(object, object, object, object, object)
    error = pyqtSignal(str)

    def __init__(self, corpus, entities_table=None, selected_entity_names=None,
                 min_freq=1, use_syntax=True, window_size=0, macro_average=True,
                 num_threads=2, target_col=None, text_col="Auto-detect",
                 mentions_format="per_sentence",
                 track_roles=True, track_anaphora=True,
                 method="robeczech", prior_m=5.0):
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
        self.text_col = text_col
        self.mentions_format = mentions_format
        self.track_roles = track_roles
        self.track_anaphora = track_anaphora
        self.method = method
        self.prior_m = prior_m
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
                self.finished.emit(None, None, None, [], [])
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

            entity_names = list(entity_dict.keys())
            self.log_msg.emit(f"Tracking {len(entity_names)} unique target entities.")

            model_dir = get_sentiment_model_path("robeczech")
            if self.method in ("robeczech", "hybrid"):
                if not is_sentiment_model_available("robeczech"):
                    self.error.emit("RobeCzech sentiment model is missing. Please download it via Sentiment Labeler widget.")
                    return

            model_hash = _build_model_hash(
                model_dir,
                self.track_roles,
                self.track_anaphora,
                self.text_col,
                self.use_syntax,
                self.window_size,
            )

            dom = self.corpus.domain
            meta_dict = {m.name: m for m in dom.metas}

            all_vars_dict = {v.name: v for v in list(dom.metas) + list(dom.attributes)}
            if hasattr(self.corpus, "text_features") and self.corpus.text_features:
                for tf in self.corpus.text_features:
                    all_vars_dict[tf.name] = tf

            chosen_text_var = None
            if self.text_col and self.text_col != "Auto-detect":
                chosen_text_var = all_vars_dict.get(self.text_col)

            if chosen_text_var is None and self.text_col == "Auto-detect":
                for bname in ("full_content", "body", "original_text", "content", "clanek", "obsah"):
                    if bname in all_vars_dict:
                        chosen_text_var = all_vars_dict[bname]
                        break

            source_desc = f"column: {chosen_text_var.name}" if chosen_text_var else "default text"
            self.log_msg.emit(f"Using article text source: {source_desc}")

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
                if chosen_text_var is not None:
                    candidate = str(row[chosen_text_var]).strip()
                    if candidate and candidate.lower() not in ("nan", "?", "none"):
                        text = candidate
                if not text:
                    if hasattr(row, "get_text"):
                        text = row.get_text()
                    elif self.corpus.text_features:
                        text = " ".join(str(row[t]) for t in self.corpus.text_features if str(row[t]).strip())
                    else:
                        text = str(row)

                if not text:
                    continue

                raw_url = str(row[url_var]).strip() if url_var is not None else ""
                cache_key = database.make_cache_key(raw_url, text)
                title = str(row[title_var]) if title_var is not None else ""
                articles.append({"id": doc_id, "url": raw_url, "cache_key": cache_key, "title": title, "text": text})

            self.progress.emit(10)

            cached_pairs = {}
            articles_needing_inference = []
            if self.method != "lexicon":
                all_cache_keys = [a["cache_key"] for a in articles if a["cache_key"]]
                self.log_msg.emit(f"Checking entity sentiment cache for {len(articles)} articles × {len(entity_names)} entities...")
                if all_cache_keys:
                    try:
                        cached_pairs = database.get_entity_sentiment_cache(all_cache_keys, entity_names, model_hash)
                    except Exception:
                        pass

                total_pairs = len(articles) * len(entity_names)
                cache_hits = len(cached_pairs)
                self.log_msg.emit(f"Cache: {cache_hits}/{total_pairs} (url × entity) pairs already computed.")

                for art in articles:
                    ck = art["cache_key"]
                    if ck:
                        missing_entities = [e for e in entity_names if (ck, e) not in cached_pairs]
                    else:
                        missing_entities = list(entity_names)
                    if missing_entities:
                        articles_needing_inference.append({
                            "id": art["id"],
                            "url": art["url"],
                            "cache_key": ck,
                            "title": art["title"],
                            "text": art["text"],
                            "_entities": missing_entities
                        })

            self.progress.emit(15)

            new_mentions = []

            if self.method == "lexicon":
                all_mentions = []
                total_arts = len(articles)
                for idx_a, art in enumerate(articles):
                    if self.is_stopped:
                        return
                    recs = extract_entity_mentions_from_article(
                        doc_id=art["id"],
                        url=art["url"],
                        title=art["title"],
                        text=art["text"],
                        entity_dict=entity_dict,
                        nlp=None,
                        use_syntax=False,
                        window_size=self.window_size,
                    )
                    for m in recs:
                        lex_score, lex_label, evidence = score_mention_lexicon(m["clause"], m["entity"])
                        m["polarity_score"] = lex_score
                        m["polarity_label"] = lex_label
                        m["p_pos"] = round(max(0.0, lex_score), 4)
                        m["p_neg"] = round(max(0.0, -lex_score), 4)
                        m["p_neu"] = round(max(0.0, 1.0 - abs(lex_score)), 4)
                        m["lex_score"] = lex_score
                        m["lex_label"] = lex_label
                        m["lex_evidence"] = ", ".join(evidence)
                        m["disagreement"] = False
                        all_mentions.append(m)
                    if idx_a % 25 == 0 or idx_a == total_arts - 1:
                        self.progress.emit(20 + int(70.0 * (idx_a + 1) / max(total_arts, 1)))
            elif articles_needing_inference:
                unique_missing_entities = list({e for a in articles_needing_inference for e in a["_entities"]})
                self.log_msg.emit(
                    f"Running inference on {len(articles_needing_inference)} articles "
                    f"for {len(unique_missing_entities)} entities..."
                )

                payload_articles = [
                    {"id": a["id"], "url": a["url"], "title": a["title"], "text": a["text"]}
                    for a in articles_needing_inference
                ]
                payload = {
                    "entity_names": unique_missing_entities,
                    "articles": payload_articles,
                    "track_roles": self.track_roles,
                    "track_anaphora": self.track_anaphora
                }

                worker_script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "entity_sentiment_worker.py")
                cmd = [
                    sys.executable,
                    worker_script,
                    model_dir,
                    str(self.num_threads)
                ]

                mode_label = "syntactic role & discourse tracking" if self.track_roles else "standard"
                self.log_msg.emit(f"Launching isolated inference worker ({mode_label}, threads: {self.num_threads})...")
                self.process = subprocess.Popen(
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
                        json.dump(payload, self.process.stdin, ensure_ascii=False)
                    except Exception:
                        pass
                    finally:
                        try:
                            self.process.stdin.close()
                        except Exception:
                            pass

                writer = threading.Thread(target=_write_stdin, daemon=True)
                writer.start()

                from collections import deque
                stderr_tail = deque(maxlen=50)

                def _drain_stderr():
                    try:
                        for err_line in iter(self.process.stderr.readline, ""):
                            s = err_line.strip()
                            if s:
                                stderr_tail.append(s)
                    except Exception:
                        pass

                stderr_thread = threading.Thread(target=_drain_stderr, daemon=True)
                stderr_thread.start()

                try:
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
                            raw_val = msg.get("value", 0)
                            scaled = 15 + int(raw_val * 0.75)
                            self.progress.emit(scaled)
                            t_msg = msg.get("msg", "")
                            if t_msg:
                                self.log_msg.emit(t_msg)
                        elif m_type == "done":
                            new_mentions = msg.get("mentions", [])
                            break
                finally:
                    from Addons.Czech_journals.widgets.common.download_worker import terminate_process
                    if self.is_stopped:
                        terminate_process(self.process)
                    writer.join(timeout=2.0)
                    stderr_thread.join(timeout=2.0)
                    for pipe in (self.process.stdout, self.process.stderr):
                        if pipe is not None:
                            try:
                                pipe.close()
                            except Exception:
                                pass
                    try:
                        self.process.wait(timeout=2.0)
                    except Exception:
                        terminate_process(self.process)
                    proc_returncode = self.process.returncode
                    self.process = None

                if self.is_stopped:
                    self.log_msg.emit("Inference stopped by user.")
                    return

                if proc_returncode != 0:
                    err_tail = "\n".join(list(stderr_tail)[-10:])
                    detail = err_tail or f"Subprocess exited with code {proc_returncode}"
                    self.error.emit(f"Entity sentiment worker failed (exit code {proc_returncode}): {detail}")
                    return

                self.progress.emit(92)
                self.log_msg.emit(f"Caching {len(new_mentions)} new mention results...")

                if proc_returncode == 0:
                    to_cache = {}
                    id_to_ck = {}
                    for art in articles_needing_inference:
                        ck = art.get("cache_key")
                        if not ck:
                            continue
                        id_to_ck[art["id"]] = ck
                        for ent in art["_entities"]:
                            to_cache[(ck, ent)] = []

                    for m in new_mentions:
                        ck = id_to_ck.get(m.get("doc_id"))
                        ent = m.get("entity", "")
                        if ck and ent and (ck, ent) in to_cache:
                            to_cache[(ck, ent)].append(m)

                    if to_cache:
                        try:
                            database.save_entity_sentiment_cache(model_hash, to_cache)
                        except Exception:
                            pass

            else:
                self.log_msg.emit("All article × entity pairs served from cache.")
                self.progress.emit(92)

            if self.method != "lexicon":
                all_mentions = list(new_mentions)
                ck_to_art = {a["cache_key"]: a for a in articles if a.get("cache_key")}
                for (ck, entity_name), cached_mention_list in cached_pairs.items():
                    art = ck_to_art.get(ck)
                    for m in cached_mention_list:
                        m_copy = dict(m)
                        if art is not None:
                            m_copy["doc_id"] = art["id"]
                        all_mentions.append(m_copy)

            if not all_mentions:
                self.log_msg.emit("No mentions found for the selected entities in this corpus.")
                ent_tbl, ment_tbl, enr_corp = build_output_tables([], [], self.corpus, mentions_format=self.mentions_format)
                self.finished.emit(ent_tbl, ment_tbl, enr_corp, [], [])
                return

            for m in all_mentions:
                m["type"] = entity_dict.get(m.get("entity", ""), "")
                if "role" not in m:
                    m["role"] = "MENTION"
                if "mention_type" not in m:
                    m["mention_type"] = "NAME"
                if "gov_lemma" not in m:
                    m["gov_lemma"] = ""
                if self.method == "hybrid":
                    lex_score, lex_label, evidence = score_mention_lexicon(m.get("clause", ""), m.get("entity", ""))
                    m["lex_score"] = lex_score
                    m["lex_label"] = lex_label
                    m["lex_evidence"] = ", ".join(evidence)
                    rob_lbl = m.get("polarity_label", "neutral")
                    m["disagreement"] = (rob_lbl != lex_label and (rob_lbl != "neutral" or lex_label != "neutral"))
                elif self.method == "robeczech":
                    m["lex_score"] = 0.0
                    m["lex_label"] = ""
                    m["lex_evidence"] = ""
                    m["disagreement"] = False

            self.progress.emit(95)
            self.log_msg.emit(f"Aggregating metrics for {len(all_mentions)} classified mentions...")
            aggregated = aggregate_entity_sentiment(all_mentions, macro=self.macro_average, prior_m=self.prior_m)

            self.progress.emit(98)
            self.log_msg.emit("Assembling output tables...")
            ent_table, ment_table, enriched_corpus = build_output_tables(
                aggregated, all_mentions, self.corpus, mentions_format=self.mentions_format
            )

            self.progress.emit(100)
            self.log_msg.emit(f"Entity sentiment analysis completed: {len(aggregated)} unique entities.")
            self.finished.emit(ent_table, ment_table, enriched_corpus, aggregated, all_mentions)

        except Exception as e:
            import traceback
            err = f"Worker Exception: {e}\n{traceback.format_exc()}"
            self.error.emit(err)
