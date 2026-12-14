import os
import re
import json
import numpy as np
from AnyQt.QtCore import pyqtSignal, QThread
from Addons.Czech_journals.utils import funcs
from Addons.Czech_journals.utils.corpus import (
    parse_tagged_content,
    resolve_text_variable,
    extract_row_text,
    rebuild_corpus_preserving_schema,
    find_corpus_variable,
    merge_configdata,
    CONFIGDATA_META,
)

def extract_pos_tags_from_corpus(corpus, is_stopped_cb=None):
    if corpus is None or len(corpus) == 0:
        return []
    tags = set()
    if hasattr(corpus, "domain") and hasattr(corpus.domain, "metas"):
        meta_names = [m.name for m in corpus.domain.metas]
        if "tagged_content" in meta_names:
            col_idx = meta_names.index("tagged_content")
            if hasattr(corpus, "metas") and corpus.metas is not None and len(corpus.metas) > 0:
                for val in corpus.metas[:, col_idx]:
                    if is_stopped_cb and is_stopped_cb():
                        return []
                    is_valid_schema, parsed_tokens = parse_tagged_content(val)
                    if is_valid_schema:
                        for tok in parsed_tokens:
                            raw_tag = tok.get("p", "")
                            for part in str(raw_tag).split():
                                cleaned = part.strip()
                                if cleaned.isalpha() and cleaned.isupper():
                                    tags.add(cleaned)
            else:
                for example in corpus:
                    if is_stopped_cb and is_stopped_cb():
                        return []
                    val = example[corpus.domain.metas[col_idx]]
                    is_valid_schema, parsed_tokens = parse_tagged_content(val)
                    if is_valid_schema:
                        for tok in parsed_tokens:
                            raw_tag = tok.get("p", "")
                            for part in str(raw_tag).split():
                                cleaned = part.strip()
                                if cleaned.isalpha() and cleaned.isupper():
                                    tags.add(cleaned)
    if not tags and hasattr(corpus, "pos_tags") and corpus.pos_tags:
        for doc_tags in corpus.pos_tags:
            if is_stopped_cb and is_stopped_cb():
                return []
            if doc_tags:
                for t in doc_tags:
                    for part in str(t).split():
                        cleaned = part.strip()
                        if cleaned.isalpha() and cleaned.isupper():
                            tags.add(cleaned)
    clean_tags = {t for t in tags if " " not in t and t.isalpha() and t.isupper()}
    return sorted(list(clean_tags))

def _effective_word_len(word):
    return sum(1 for ch in word if ch.isalnum())


class PosTagDiscoveryWorker(QThread):
    finished = pyqtSignal(list)
    error = pyqtSignal(str)

    def __init__(self, corpus):
        super().__init__()
        self.corpus = corpus
        self.is_stopped = False

    def stop(self):
        self.is_stopped = True

    def run(self):
        try:
            tags = extract_pos_tags_from_corpus(self.corpus, lambda: self.is_stopped)
            if not self.is_stopped:
                self.finished.emit(tags)
        except Exception as e:
            if not self.is_stopped:
                self.error.emit(str(e))

class CleanerWorker(QThread):
    progress = pyqtSignal(float)
    finished = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, corpus, settings, logger_callback):
        super().__init__()
        self.corpus = corpus
        self.settings = settings
        self.logger_callback = logger_callback
        self.known_bigrams = None
        self.is_stopped = False

    def stop(self):
        self.is_stopped = True

    def run(self):
        try:
            self.logger_callback("Starting corpus cleaning...")

            if "selected_pos" in self.settings:
                allowed_pos = set(self.settings.get("selected_pos", []))
                has_pos_filter = True
            else:
                allowed_pos = set()
                if self.settings.get("keep_nouns"):
                    allowed_pos.add("NOUN")
                if self.settings.get("keep_verbs"):
                    allowed_pos.add("VERB")
                if self.settings.get("keep_adj"):
                    allowed_pos.add("ADJ")
                if self.settings.get("keep_adv"):
                    allowed_pos.add("ADV")
                if self.settings.get("keep_propn"):
                    allowed_pos.add("PROPN")
                has_pos_filter = any(self.settings.get(k, False) for k in ["keep_nouns", "keep_verbs", "keep_adj", "keep_propn", "keep_adv"])

            min_len = self.settings.get("min_len", 0) if self.settings.get("use_min_len") else 0
            max_len = self.settings.get("max_len", 999) if self.settings.get("use_max_len") else 999

            text_var = resolve_text_variable(self.corpus)
            cd_var = find_corpus_variable(list(self.corpus.domain.metas), [CONFIGDATA_META])
            cleaned_state = {
                "text_role": "filtered",
                "processing_state": "cleaned",
                "producer": "corpus_cleaner",
            }

            updated_rows = []
            total = len(self.corpus)

            for i, example in enumerate(self.corpus):
                if self.is_stopped:
                    return

                row_dict = {m.name: example[m] for m in self.corpus.domain.metas}
                tagged_val = row_dict.get("tagged_content", "")
                original_text = extract_row_text(self.corpus, i, text_var=text_var)

                final_words = []
                is_valid_schema, parsed_tokens = parse_tagged_content(tagged_val)
                if is_valid_schema:
                    for tok in parsed_tokens:
                        target = tok.get("t", "")
                        if not target:
                            continue
                        pos = tok.get("p", "")

                        if has_pos_filter and pos not in allowed_pos:
                            continue

                        if pos not in ("PUNCT", "SYM") and (min_len > 0 or max_len < 999):
                            w_len = _effective_word_len(target)
                            if w_len == 0:
                                continue
                            if min_len > 0 and w_len < min_len:
                                continue
                            if max_len < 999 and w_len > max_len:
                                continue

                        final_words.append(target)

                if not is_valid_schema and not has_pos_filter:
                    for w in original_text.split():
                        clean_w = w.strip()
                        if not clean_w:
                            continue
                        if min_len > 0 or max_len < 999:
                            w_len = _effective_word_len(clean_w)
                            if w_len == 0:
                                continue
                            if min_len > 0 and w_len < min_len:
                                continue
                            if max_len < 999 and w_len > max_len:
                                continue
                        final_words.append(clean_w)

                if self.settings.get("apply_bigrams", False):
                    if self.known_bigrams is None:
                        try:
                            from Addons.Czech_journals.utils.database import get_all_known_bigrams
                            self.known_bigrams = get_all_known_bigrams()
                        except Exception as e:
                            self.known_bigrams = set()
                            self.logger_callback(f"Warning: Failed to load known bigrams: {e}")

                    if self.known_bigrams and final_words:
                        res = []
                        idx = 0
                        n = len(final_words)
                        while idx < n:
                            if idx < n - 1:
                                bg = final_words[idx] + "_" + final_words[idx + 1]
                                if bg in self.known_bigrams:
                                    res.append(bg)
                                    idx += 2
                                    continue
                            res.append(final_words[idx])
                            idx += 1
                        final_words = res

                filtered_text = " ".join(final_words)
                cd_json = merge_configdata(example, var=cd_var, step="corpus_cleaner", state=cleaned_state)
                upd = {
                    "filtered_content": filtered_text,
                    CONFIGDATA_META: cd_json,
                }
                updated_rows.append(upd)
                if not self.is_stopped:
                    self.progress.emit((i + 1) / total * 100)

            if self.is_stopped:
                return

            drop_metas = []
            if not self.settings.get("keep_original_text", True):
                drop_metas.extend(["full_content", "body"])
            if not self.settings.get("keep_tagged_content", False):
                drop_metas.append("tagged_content")

            self.logger_callback(f"Cleaning complete. Outputting {len(updated_rows)} cleaned articles.")
            result = rebuild_corpus_preserving_schema(
                self.corpus,
                updated_rows,
                drop_metas=drop_metas,
                text_features_names=["filtered_content"],
            )
            if not self.is_stopped:
                self.finished.emit(result)
        except Exception as e:
            if not self.is_stopped:
                self.error.emit(str(e))
