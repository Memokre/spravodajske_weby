import os
import json
import numpy as np
from AnyQt.QtCore import pyqtSignal, QThread
from Addons.Czech_journals.utils import funcs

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

    def run(self):
        try:
            self.logger_callback("Starting corpus cleaning...")

            allowed_pos = []
            if self.settings.get("keep_nouns"):
                allowed_pos.append("NOUN")
            if self.settings.get("keep_verbs"):
                allowed_pos.append("VERB")
            if self.settings.get("keep_adj"):
                allowed_pos.append("ADJ")
            if self.settings.get("keep_adv"):
                allowed_pos.append("ADV")
            if self.settings.get("keep_propn"):
                allowed_pos.append("PROPN")

            min_len = self.settings.get("min_len", 0) if self.settings.get("use_min_len") else 0
            max_len = self.settings.get("max_len", 999) if self.settings.get("use_max_len") else 999
            has_pos_filter = any(self.settings.get(k, False) for k in ["keep_nouns", "keep_verbs", "keep_adj", "keep_propn", "keep_adv"])

            new_data_list = []
            total = len(self.corpus)

            for i, example in enumerate(self.corpus):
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
                                pos = tok.get("p", "")

                                if has_pos_filter and pos not in allowed_pos:
                                    continue

                                if min_len > 0 and len(target) < min_len:
                                    continue
                                if max_len < 999 and len(target) > max_len:
                                    continue

                                final_words.append(target)
                    except Exception:
                        final_words = original_text.split()
                else:
                    final_words = original_text.split()

                if self.settings.get("apply_bigrams"):
                    bigrams_path = os.path.join(os.path.dirname(__file__), "..", "..", "DATA", "known_bigrams.json")
                    if self.known_bigrams is None:
                        self.known_bigrams = set()
                        if os.path.exists(bigrams_path):
                            with open(bigrams_path, "r", encoding="utf-8") as f:
                                self.known_bigrams = set(json.load(f))

                    if self.known_bigrams:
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

                for k, v in row_dict.items():
                    if isinstance(v, np.float64):
                        row_dict[k] = float(v)

                new_data_list.append(row_dict)
                self.progress.emit((i + 1) / total * 100)

            self.logger_callback(f"Cleaning complete. Outputting {len(new_data_list)} cleaned articles.")
            result = funcs.transform_to_corpus(new_data_list)
            self.finished.emit(result)
        except Exception as e:
            self.error.emit(str(e))
