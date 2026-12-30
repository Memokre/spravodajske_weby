from AnyQt.QtWidgets import QMessageBox
from Addons.Czech_journals.widgets.ner_cleaner.mapping_ui import (
    MANUAL_ON_QSS,
    MANUAL_OFF_QSS,
)


class BatchAutoRulesMixin:
    def _on_auto_rules_toggled(self, checked):
        self.auto_rules_panel.setVisible(checked)
        self.btn_auto_rules.setStyleSheet(MANUAL_ON_QSS if checked else MANUAL_OFF_QSS)

    def _set_batch_running_ui(self, running):
        self.combo_auto_scope.setEnabled(not running)
        self.combo_auto_existing.setEnabled(not running)
        for chk in self.auto_cat_checks.values():
            chk.setEnabled(not running)
        self.btn_auto_run.setEnabled(not running)
        self.btn_auto_stop.setVisible(running)
        self.btn_auto_stop.setEnabled(running)
        self.bar_auto_progress.setVisible(running)
        self.lbl_auto_status.setVisible(True)

    def run_batch_auto_rules(self):
        if not self.suggester or not getattr(self.suggester, "entities_data", None):
            QMessageBox.information(self, "Auto Rules", "Corpus entities are not loaded yet.")
            return
        if self._batch_worker and self._batch_worker.isRunning():
            return

        enabled_cats = {cat for cat, chk in self.auto_cat_checks.items() if chk.isChecked()}
        if not enabled_cats:
            self.lbl_auto_status.setVisible(True)
            self.lbl_auto_status.setText("Select at least one category.")
            return

        limit_per_cat = int(self.combo_auto_scope.currentData() or 0)
        by_cat = {}
        for ent in self.suggester.entities_data:
            etype = ent.get("type", "MISC")
            if etype not in enabled_cats:
                continue
            uid = ent.get("unique_id", f"{ent['name']} [{etype}]")
            freq = int(ent.get("freq", 0))
            by_cat.setdefault(etype, []).append((freq, ent["name"], uid))

        selected = []
        for etype, items in by_cat.items():
            items.sort(key=lambda x: (-x[0], x[1].lower()))
            chosen = items[:limit_per_cat] if limit_per_cat > 0 else items
            selected.extend(chosen)
        selected.sort(key=lambda x: (-x[0], x[1].lower()))
        ordered_ids = [uid for _, _, uid in selected]

        if not ordered_ids:
            self.lbl_auto_status.setVisible(True)
            self.lbl_auto_status.setText("No matching entities found.")
            return

        if not self.chk_auto_on_input.isChecked():
            self.chk_auto_on_input.setChecked(True)
        self.bar_auto_progress.setRange(0, len(ordered_ids))
        self.bar_auto_progress.setValue(0)
        self.lbl_auto_status.setText(f"Running on {len(ordered_ids)} entities...")
        self._set_batch_running_ui(True)

        from Addons.Czech_journals.widgets.ner_cleaner.workers import NERBatchAutoSuggestWorker
        self._batch_worker = NERBatchAutoSuggestWorker(
            self.suggester,
            ordered_ids,
            threshold=self.spin_thresh.value(),
            initial_rules=self.mapping_rules,
            existing_mode=self.combo_auto_existing.currentData() or "merge",
        )
        self._batch_worker.progress.connect(self._on_batch_auto_progress)
        self._batch_worker.finished.connect(self._on_batch_auto_finished)
        self._batch_worker.error.connect(self._on_batch_auto_error)
        self._batch_worker.start()

    def _stop_batch_auto_rules(self):
        if self._batch_worker and self._batch_worker.isRunning():
            self.btn_auto_stop.setEnabled(False)
            self.lbl_auto_status.setText("Stopping after current entity...")
            self._batch_worker.stop()

    def _on_batch_auto_progress(self, done, total, label):
        self.bar_auto_progress.setMaximum(max(1, total))
        self.bar_auto_progress.setValue(done)
        self.lbl_auto_status.setText(f"{done}/{total}: {label}")
        parent = getattr(self, "parent_widget", None)
        if parent is not None and getattr(parent, "processingState", 0) == 1:
            pct = 15.0 + (float(done) / max(1, total)) * 60.0
            parent.progressBarSet(pct)

    def _on_batch_auto_finished(self, rules, processed, skipped):
        self._batch_worker = None
        self._set_batch_running_ui(False)
        self.mapping_rules = rules
        self.refresh_main_list()
        self.refresh_variant_list()
        self.rules_changed.emit()
        self.lbl_auto_status.setText(f"Done: {processed} processed, {skipped} skipped.")
        self.batch_auto_finished.emit()

    def _on_batch_auto_error(self, err_msg):
        self._batch_worker = None
        self._set_batch_running_ui(False)
        self.lbl_auto_status.setText(f"Error: {err_msg}")
        parent = getattr(self, "parent_widget", None)
        if parent is not None and getattr(parent, "processingState", 0) == 1:
            parent.progressBarFinished()

    def open_batch_auto_rules(self):
        self.btn_auto_rules.setChecked(True)
        self.run_batch_auto_rules()
