from AnyQt.QtCore import QThread, pyqtSignal
from Addons.Czech_journals.widgets.common.ner_selector.workers import (
    CorpusEntityExtractWorker as NERCleanExtractWorker
)
from .data_processor import apply_cleaning_rules

class NERCleanApplyWorker(QThread):
    progress = pyqtSignal(float)
    finished = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, corpus, mapping_rules, extracted_entities, min_freq=2):
        super().__init__()
        self.corpus = corpus
        self.mapping_rules = mapping_rules
        self.extracted_entities = extracted_entities
        self.min_freq = min_freq
        self.is_stopped = False

    def stop(self):
        self.is_stopped = True

    def run(self):
        try:
            def _progress(val):
                if not self.is_stopped:
                    self.progress.emit(float(val))

            res = apply_cleaning_rules(
                self.corpus,
                self.mapping_rules,
                self.extracted_entities,
                min_freq=self.min_freq,
                progress_cb=_progress,
                is_stopped_cb=lambda: self.is_stopped
            )
            if not self.is_stopped:
                self.finished.emit(res)
        except Exception as e:
            if not self.is_stopped:
                self.error.emit(str(e))


class NERAutoSuggestWorker(QThread):
    finished = pyqtSignal(str, list)
    error = pyqtSignal(str)

    def __init__(self, suggester, main_ent, threshold=0.45, excluded_lookup=None):
        super().__init__()
        self.suggester = suggester
        self.main_ent = main_ent
        self.threshold = threshold
        self.excluded_lookup = excluded_lookup or set()
        self.is_stopped = False

    def stop(self):
        self.is_stopped = True

    def run(self):
        try:
            if " [" in self.main_ent and self.main_ent.endswith("]"):
                main_name, main_type = self.main_ent.rsplit(" [", 1)
                main_type = main_type[:-1]
            else:
                main_name = self.main_ent
                main_type = "MISC"
            res = self.suggester.suggest_variants(
                main_name,
                main_type,
                threshold=self.threshold,
                excluded_lookup=self.excluded_lookup
            )
            if not self.is_stopped:
                self.finished.emit(self.main_ent, res)
        except Exception as e:
            if not self.is_stopped:
                self.error.emit(str(e))


class NERBatchAutoSuggestWorker(QThread):
    progress = pyqtSignal(int, int, str)
    finished = pyqtSignal(dict, int, int)
    error = pyqtSignal(str)

    def __init__(self, suggester, ordered_entity_ids, threshold=0.45, initial_rules=None, existing_mode="merge"):
        super().__init__()
        self.suggester = suggester
        self.ordered_entity_ids = list(ordered_entity_ids or [])
        self.threshold = threshold
        self.initial_rules = initial_rules or {}
        self.existing_mode = existing_mode
        self.is_stopped = False

    def stop(self):
        self.is_stopped = True

    def run(self):
        try:
            rules = {}
            for k, v in self.initial_rules.items():
                if isinstance(v, dict):
                    rules[k] = {
                        "variants": list(v.get("variants", [])),
                        "ignore": bool(v.get("ignore", False)),
                        "override": v.get("override", "Original"),
                        "auto_run": bool(v.get("auto_run", False)),
                    }

            selected_set = set(self.ordered_entity_ids)
            assigned = set()
            for main_ent, data in rules.items():
                if self.existing_mode == "replace" and main_ent in selected_set:
                    continue
                assigned.add(main_ent)
                for var in data.get("variants", []):
                    assigned.add(var)

            def _word_count(uid):
                name = uid.rsplit(" [", 1)[0] if " [" in uid and uid.endswith("]") else uid
                return len(name.strip().split())

            def _sort_key(item):
                orig_idx, uid = item
                is_existing = 0 if (self.existing_mode == "merge" and uid in rules) else 1
                is_single = 1 if _word_count(uid) < 2 else 0
                return (is_existing, is_single, orig_idx)

            run_order = [uid for _, uid in sorted(enumerate(self.ordered_entity_ids), key=_sort_key)]

            effective_total = len(run_order)
            seen = set()
            discounted = set()
            done_count = 0
            processed = 0
            skipped = 0

            for uid in run_order:
                if self.is_stopped:
                    break
                seen.add(uid)
                is_existing_main = uid in rules
                if uid in assigned:
                    if not (self.existing_mode == "merge" and is_existing_main):
                        skipped += 1
                        if uid not in discounted:
                            done_count += 1
                            self.progress.emit(done_count, max(done_count, effective_total), uid)
                        continue

                if " [" in uid and uid.endswith("]"):
                    main_name, main_type = uid.rsplit(" [", 1)
                    main_type = main_type[:-1]
                else:
                    main_name = uid
                    main_type = "MISC"

                suggestions = self.suggester.suggest_variants(
                    main_name,
                    main_type,
                    threshold=self.threshold,
                    excluded_lookup=assigned,
                )
                unique_suggestions = list(dict.fromkeys(v for v in suggestions if v != uid and v not in assigned))

                if is_existing_main and self.existing_mode == "merge":
                    merged = list(dict.fromkeys(rules[uid]["variants"] + unique_suggestions))
                    rules[uid]["variants"] = merged
                    rules[uid]["auto_run"] = True
                elif is_existing_main and self.existing_mode == "replace":
                    rules[uid]["variants"] = unique_suggestions
                    rules[uid]["auto_run"] = True
                else:
                    rules[uid] = {
                        "variants": unique_suggestions,
                        "ignore": False,
                        "override": "Original",
                        "auto_run": True,
                    }

                assigned.add(uid)
                for var in unique_suggestions:
                    assigned.add(var)
                    if var in selected_set and var not in seen and var not in discounted:
                        discounted.add(var)
                        effective_total -= 1

                processed += 1
                done_count += 1
                self.progress.emit(done_count, max(done_count, effective_total), main_name)

            self.finished.emit(rules, processed, skipped)
        except Exception as e:
            self.error.emit(str(e))
