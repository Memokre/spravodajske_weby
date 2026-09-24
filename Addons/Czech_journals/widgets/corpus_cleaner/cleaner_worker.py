import os
import re
import json
import numpy as np
from AnyQt.QtCore import pyqtSignal, QThread
from Addons.Czech_journals.utils import funcs

def extract_pos_tags_from_corpus(corpus, is_stopped_cb=None):
    if corpus is None or len(corpus) == 0:
        return []
    tags = set()
    pos_pattern = re.compile(r'"(?:p|pos)":\s*"([^"]+)"')
    if hasattr(corpus, "domain") and hasattr(corpus.domain, "metas"):
        meta_names = [m.name for m in corpus.domain.metas]
        if "tagged_content" in meta_names:
            col_idx = meta_names.index("tagged_content")
            if hasattr(corpus, "metas") and corpus.metas is not None and len(corpus.metas) > 0:
                for val in corpus.metas[:, col_idx]:
                    if is_stopped_cb and is_stopped_cb():
                        return []
                    if val and val != "None":
                        s = str(val).strip()
                        if s:
                            for raw_tag in pos_pattern.findall(s):
                                for part in raw_tag.split():
                                    cleaned = part.strip()
                                    if cleaned.isalpha() and cleaned.isupper():
                                        tags.add(cleaned)
            else:
                for example in corpus:
                    if is_stopped_cb and is_stopped_cb():
                        return []
                    row_dict = {m.name: example[m] for m in corpus.domain.metas}
                    val = row_dict.get("tagged_content")
                    if val and val != "None":
                        s = str(val).strip()
                        if s:
                            for raw_tag in pos_pattern.findall(s):
                                for part in raw_tag.split():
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

            new_data_list = []
            total = len(self.corpus)

            for i, example in enumerate(self.corpus):
                if self.is_stopped:
                    return

                row_dict = {m.name: example[m] for m in self.corpus.domain.metas}

                tagged_json_str = str(row_dict.get("tagged_content", ""))
                original_text = str(row_dict.get("full_content", ""))

                final_words = []
                if tagged_json_str and tagged_json_str != "None" and tagged_json_str.strip():
                    try:
                        parsed = json.loads(tagged_json_str)
                        if isinstance(parsed, list):
                            for tok in parsed:
                                if not isinstance(tok, dict):
                                    continue
                                target = tok.get("t", "")
                                if not target or not isinstance(target, str):
                                    continue
                                pos = tok.get("p", "")

                                if has_pos_filter and pos not in allowed_pos:
                                    continue

                                if min_len > 0 and len(target) < min_len:
                                    continue
                                if max_len < 999 and len(target) > max_len:
                                    continue

                                final_words.append(target)
                    except Exception:
                        pass

                if not final_words and not has_pos_filter:
                    for w in original_text.split():
                        clean_w = w.strip()
                        if min_len > 0 and len(clean_w) < min_len:
                            continue
                        if max_len < 999 and len(clean_w) > max_len:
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
                row_dict["filtered_content"] = filtered_text

                if not self.settings.get("keep_original_text", True):
                    row_dict.pop("full_content", None)
                    row_dict.pop("body", None)

                if not self.settings.get("keep_tagged_content", False):
                    row_dict.pop("tagged_content", None)

                for k, v in row_dict.items():
                    if isinstance(v, np.float64):
                        row_dict[k] = float(v)

                new_data_list.append(row_dict)
                if not self.is_stopped:
                    self.progress.emit((i + 1) / total * 100)

            if self.is_stopped:
                return

            self.logger_callback(f"Cleaning complete. Outputting {len(new_data_list)} cleaned articles.")
            result = funcs.transform_to_corpus(new_data_list)
            if not self.is_stopped:
                self.finished.emit(result)
        except Exception as e:
            if not self.is_stopped:
                self.error.emit(str(e))
