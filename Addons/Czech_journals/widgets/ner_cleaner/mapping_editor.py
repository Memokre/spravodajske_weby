import os
from AnyQt.QtCore import Qt, QSize, pyqtSignal
from AnyQt.QtWidgets import (
    QWidget, QListWidget, QListWidgetItem, QMessageBox, QFileDialog,
    QInputDialog, QDialog, QVBoxLayout, QHBoxLayout, QLineEdit,
    QPushButton, QLabel
)
from Addons.Czech_journals.widgets.common.style import (
    style_button_primary, style_button_disabled, style_button_secondary, P
)
from Addons.Czech_journals.widgets.ner_cleaner.custom_widgets import RemovableItemWidget
from Addons.Czech_journals.widgets.ner_cleaner.workers import NERAutoSuggestWorker
from Addons.Czech_journals.widgets.ner_cleaner.mapping_ui import (
    MANUAL_ON_QSS,
    MANUAL_OFF_QSS,
    build_mapping_editor_ui,
)
from Addons.Czech_journals.widgets.ner_cleaner.mapping_io import (
    save_rules_to_json,
    read_json_rules,
    merge_rules_dict,
)
from Addons.Czech_journals.utils import database


class MappingEditorWidget(QWidget):
    rules_changed = pyqtSignal()
    apply_requested = pyqtSignal()
    batch_auto_finished = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.mapping_rules = {}
        self.suggester = None
        self._active_workers = []
        self._batch_worker = None
        self._apply_state = None

        build_mapping_editor_ui(self)
        self.set_applied()

    def set_suggester(self, suggester):
        self.suggester = suggester

    def set_apply_pending(self):
        if self._apply_state == "pending":
            return
        self._apply_state = "pending"
        self.btn_apply.setEnabled(True)
        self.btn_apply.setText("APPLY")
        style_button_primary(self.btn_apply, font_size=12)

    def set_applied(self):
        if self._apply_state == "applied":
            return
        self._apply_state = "applied"
        self.btn_apply.setEnabled(False)
        self.btn_apply.setText("Applied")
        style_button_disabled(self.btn_apply, font_size=12)

    def set_mapping_rules(self, rules):
        self.mapping_rules = rules or {}
        self.refresh_main_list()
        self.refresh_variant_list()

    def get_mapping_rules(self):
        return self.mapping_rules

    def get_assigned_lookup(self):
        lookup = {}
        for m, data in self.mapping_rules.items():
            if isinstance(data, list):
                continue
            lookup[m] = m
            for v in data.get("variants", []):
                lookup[v] = m
        return lookup

    def _on_manual_toggled(self, checked):
        if checked:
            if not self.main_list.selectedItems():
                if self.main_list.count() > 0:
                    self.main_list.setCurrentRow(0)
                    self._on_main_item_clicked(self.main_list.item(0))
                else:
                    self.btn_manual.setChecked(False)
                    QMessageBox.information(self, "Manual Subentity", "Please add a Main Entity first.")
                    return
            self.btn_manual.setText("Picking...")
            self.btn_manual.setStyleSheet(MANUAL_ON_QSS)
        else:
            self.btn_manual.setText("Pick from list")
            self.btn_manual.setStyleSheet(MANUAL_OFF_QSS)

    def handle_entity_click(self, unique_id):
        if self.btn_manual.isChecked() and self.main_list.selectedItems():
            main_ent = self.main_list.selectedItems()[0].data(Qt.UserRole)
            if unique_id != main_ent and unique_id not in self.mapping_rules[main_ent]["variants"]:
                self.mapping_rules[main_ent]["variants"].append(unique_id)
                self.refresh_main_list()
                self.refresh_variant_list()
                self.rules_changed.emit()
        else:
            self.add_main_entity(unique_id)

    def add_main_entity(self, unique_id):
        lookup = self.get_assigned_lookup()
        if unique_id in lookup:
            parent_main = lookup[unique_id]
            for i in range(self.main_list.count()):
                if self.main_list.item(i).data(Qt.UserRole) == parent_main:
                    self.main_list.setCurrentRow(i)
                    self._on_main_item_clicked(self.main_list.item(i))
                    break
        else:
            self.mapping_rules[unique_id] = {
                "variants": [],
                "ignore": False,
                "override": "Original",
                "auto_run": False,
            }
            self.refresh_main_list()
            self.rules_changed.emit()
            for i in range(self.main_list.count()):
                if self.main_list.item(i).data(Qt.UserRole) == unique_id:
                    self.main_list.setCurrentRow(i)
                    self._on_main_item_clicked(self.main_list.item(i))
                    break

    def delete_main_entity(self, main_ent):
        if main_ent in self.mapping_rules:
            del self.mapping_rules[main_ent]
            if not self.mapping_rules:
                self.btn_manual.setChecked(False)
            self.refresh_main_list()
            self.refresh_variant_list()
            self.rules_changed.emit()

    def delete_variant(self, main_ent, variant_ent):
        if main_ent in self.mapping_rules and variant_ent in self.mapping_rules[main_ent]["variants"]:
            self.mapping_rules[main_ent]["variants"].remove(variant_ent)
            self.refresh_main_list()
            self.refresh_variant_list()
            self.rules_changed.emit()

    def promote_variant(self, main_ent, variant_ent):
        if main_ent not in self.mapping_rules or not isinstance(self.mapping_rules[main_ent], dict):
            return
        data = self.mapping_rules.pop(main_ent)
        variants = [v for v in data.get("variants", []) if v != variant_ent]
        if main_ent != variant_ent and main_ent not in variants:
            variants.append(main_ent)
        if variant_ent in self.mapping_rules and isinstance(self.mapping_rules[variant_ent], dict):
            existing = self.mapping_rules[variant_ent]
            merged = list(dict.fromkeys(existing.get("variants", []) + variants))
            existing["variants"] = [v for v in merged if v != variant_ent]
        else:
            data["variants"] = list(dict.fromkeys(variants))
            self.mapping_rules[variant_ent] = data
        self.refresh_main_list(selected_override=variant_ent)
        self.refresh_variant_list()
        self.rules_changed.emit()

    def toggle_ignore_main_entity(self, main_ent):
        if main_ent not in self.mapping_rules:
            return
        current = self.mapping_rules[main_ent].get("ignore", False)
        self.mapping_rules[main_ent]["ignore"] = not current
        self.refresh_main_list()
        self.rules_changed.emit()

    def run_auto_suggest(self, main_ent):
        if not self.suggester:
            QMessageBox.information(self, "Auto Suggest", "Corpus entities are not loaded yet.")
            return
        worker = NERAutoSuggestWorker(
            self.suggester,
            main_ent,
            threshold=self.spin_thresh.value(),
            excluded_lookup=self.get_assigned_lookup(),
        )
        self._active_workers.append(worker)
        worker.finished.connect(lambda m, res, w=worker: self._on_auto_suggest_finished(m, res, w))
        worker.error.connect(lambda err, w=worker: self._on_auto_suggest_error(err, w))
        worker.start()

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

    def open_batch_auto_rules(self):
        self.btn_auto_rules.setChecked(True)
        self.run_batch_auto_rules()

    def _on_auto_suggest_finished(self, main_ent, suggestions, worker):
        if worker in self._active_workers:
            self._active_workers.remove(worker)
        if main_ent in self.mapping_rules:
            curr = self.mapping_rules[main_ent].get("variants", [])
            merged = list(dict.fromkeys(curr + suggestions))
            self.mapping_rules[main_ent]["variants"] = merged
            self.mapping_rules[main_ent]["auto_run"] = True
            self.refresh_main_list()
            self.refresh_variant_list()
            self.rules_changed.emit()

    def _on_auto_suggest_error(self, err, worker):
        if worker in self._active_workers:
            self._active_workers.remove(worker)
        self.refresh_main_list()

    def add_manual_by_text(self):
        selected = self.main_list.selectedItems()
        if not selected:
            QMessageBox.information(self, "Manual Subentity", "Please select a Main Entity first.")
            return
        main_ent = selected[0].data(Qt.UserRole)
        default_type = "MISC"
        if " [" in main_ent and main_ent.endswith("]"):
            default_type = main_ent.rsplit(" [", 1)[1][:-1]
        text, ok = QInputDialog.getText(
            self,
            "Add Manual Subentity",
            f"Enter subentity name for '{main_ent}':",
        )
        if ok and text and text.strip():
            val = text.strip()
            if " [" not in val or not val.endswith("]"):
                val = f"{val} [{default_type}]"
            if val != main_ent and val not in self.mapping_rules[main_ent]["variants"]:
                self.mapping_rules[main_ent]["variants"].append(val)
                self.refresh_main_list()
                self.refresh_variant_list()
                self.rules_changed.emit()

    def add_manual_variant(self):
        self.add_manual_by_text()

    def _make_main_row_widget(self, main_ent, data):
        variants = data.get("variants", [])
        if main_ent.endswith("]") and " [" in main_ent:
            orig_name, _ = main_ent.rsplit(" [", 1)
            text = f"{orig_name} ({len(variants)})"
        else:
            text = f"{main_ent} ({len(variants)})"
        is_ignored = data.get("ignore", False)
        auto_run = data.get("auto_run", False)
        return text, RemovableItemWidget(
            text,
            lambda checked=False, m=main_ent: self.delete_main_entity(m),
            ignore_cb=lambda m=main_ent: self.toggle_ignore_main_entity(m),
            is_ignored=is_ignored,
            auto_cb=lambda m=main_ent: self.run_auto_suggest(m),
            show_auto=not auto_run,
        )

    def _on_main_item_clicked(self, item):
        self.rules_panel.setVisible(True)
        main_ent = item.data(Qt.UserRole)
        data = self.mapping_rules.get(main_ent, {})

        if getattr(self, "_lazy_main_rows", False):
            prev_item = getattr(self, "_active_lazy_item", None)
            if prev_item is not None and prev_item is not item:
                try:
                    self.main_list.removeItemWidget(prev_item)
                except RuntimeError:
                    pass
                prev_text = prev_item.data(Qt.UserRole + 1)
                if prev_text:
                    prev_item.setText(prev_text)
            if self.main_list.itemWidget(item) is None and isinstance(data, dict):
                _, widget = self._make_main_row_widget(main_ent, data)
                item.setText("")
                self.main_list.setItemWidget(item, widget)
            self._active_lazy_item = item

        self.combo_override.blockSignals(True)
        self.combo_override.setCurrentText(data.get("override", "Original"))
        self.combo_override.blockSignals(False)

        self.refresh_variant_list()

    def _on_override_changed(self, text):
        selected = self.main_list.selectedItems()
        if selected:
            main_ent = selected[0].data(Qt.UserRole)
            self.mapping_rules[main_ent]["override"] = text
            self.rules_changed.emit()

    def refresh_main_list(self, selected_override=None):
        selected_main = selected_override if selected_override is not None else (
            self.main_list.selectedItems()[0].data(Qt.UserRole) if self.main_list.selectedItems() else None
        )
        self._active_lazy_item = None
        self.main_list.setUpdatesEnabled(False)
        self.main_list.blockSignals(True)
        try:
            self.main_list.clear()
            entries = [(m, d) for m, d in self.mapping_rules.items() if not isinstance(d, list)]
            sort_mode = self.combo_main_sort.currentIndex() if hasattr(self, "combo_main_sort") else 0
            if sort_mode == 0:
                entries.sort(key=lambda kv: (-len(kv[1].get("variants", [])), kv[0].lower()))
            elif sort_mode == 1:
                entries.sort(key=lambda kv: kv[0].lower())
            else:
                entries.sort(key=lambda kv: kv[0].lower(), reverse=True)
            self._lazy_main_rows = len(entries) > 250

            for main_ent, data in entries:
                item = QListWidgetItem()
                item.setData(Qt.UserRole, main_ent)
                variants = data.get("variants", [])
                if main_ent.endswith("]") and " [" in main_ent:
                    orig_name, _ = main_ent.rsplit(" [", 1)
                    text = f"{orig_name} ({len(variants)})"
                else:
                    text = f"{main_ent} ({len(variants)})"
                is_ignored = data.get("ignore", False)
                item.setSizeHint(QSize(0, 34))
                self.main_list.addItem(item)

                display_text = f"[Ignored] {text}" if is_ignored else text
                item.setData(Qt.UserRole + 1, display_text)
                if not self._lazy_main_rows or main_ent == selected_main:
                    _, widget = self._make_main_row_widget(main_ent, data)
                    item.setText("")
                    self.main_list.setItemWidget(item, widget)
                    if getattr(self, "_lazy_main_rows", False):
                        self._active_lazy_item = item
                else:
                    item.setText(display_text)

                if main_ent == selected_main:
                    item.setSelected(True)
        finally:
            self.main_list.blockSignals(False)
            self.main_list.setUpdatesEnabled(True)

    def refresh_variant_list(self):
        selected = self.main_list.selectedItems()
        self.variant_list.setUpdatesEnabled(False)
        self.variant_list.blockSignals(True)
        try:
            self.variant_list.clear()
            if not selected:
                return

            main_ent = selected[0].data(Qt.UserRole)
            if main_ent in self.mapping_rules and isinstance(self.mapping_rules[main_ent], dict):
                for v in sorted(self.mapping_rules[main_ent].get("variants", [])):
                    item = QListWidgetItem()
                    item.setData(Qt.UserRole, v)
                    widget = RemovableItemWidget(
                        v,
                        lambda checked=False, var=v, m=main_ent: self.delete_variant(m, var),
                        promote_cb=lambda checked=False, var=v, m=main_ent: self.promote_variant(m, var),
                    )
                    item.setSizeHint(QSize(0, 26))
                    self.variant_list.addItem(item)
                    self.variant_list.setItemWidget(item, widget)
        finally:
            self.variant_list.blockSignals(False)
            self.variant_list.setUpdatesEnabled(True)

    def _select_rules_dialog(self, title, confirm_label, rules_dict):
        if not rules_dict:
            return None
        dlg = QDialog(self)
        dlg.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        dlg.setWindowTitle(title)
        dlg.resize(440, 480)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(6)

        search = QLineEdit()
        search.setPlaceholderText("Filter rules...")
        lay.addWidget(search)

        btn_row = QHBoxLayout()
        btn_all = QPushButton("Select All")
        btn_none = QPushButton("Select None")
        style_button_secondary(btn_all)
        style_button_secondary(btn_none)
        lbl_cnt = QLabel("")
        lbl_cnt.setStyleSheet(f"color: {P.SLATE_500}; font-size: 11px;")
        btn_row.addWidget(btn_all)
        btn_row.addWidget(btn_none)
        btn_row.addStretch()
        btn_row.addWidget(lbl_cnt)
        lay.addLayout(btn_row)

        lst = QListWidget()
        for key in sorted(rules_dict.keys()):
            val = rules_dict[key]
            n_vars = len(val.get("variants", [])) if isinstance(val, dict) else len(val or [])
            item = QListWidgetItem(f"{key}  ({n_vars} variants)")
            item.setData(Qt.UserRole, key)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked)
            lst.addItem(item)
        lay.addWidget(lst, 1)

        def _update_count():
            n_sel = sum(1 for i in range(lst.count()) if lst.item(i).checkState() == Qt.Checked)
            lbl_cnt.setText(f"{n_sel} / {lst.count()} selected")

        def _filter(txt):
            q = txt.strip().lower()
            for i in range(lst.count()):
                it = lst.item(i)
                it.setHidden(bool(q) and q not in it.data(Qt.UserRole).lower())

        def _set_all(state):
            for i in range(lst.count()):
                it = lst.item(i)
                if not it.isHidden():
                    it.setCheckState(state)
            _update_count()

        search.textChanged.connect(_filter)
        btn_all.clicked.connect(lambda: _set_all(Qt.Checked))
        btn_none.clicked.connect(lambda: _set_all(Qt.Unchecked))
        lst.itemChanged.connect(lambda _it: _update_count())
        _update_count()

        btn_ok = QPushButton(confirm_label)
        btn_ok.setFixedHeight(34)
        style_button_primary(btn_ok, font_size=12)
        btn_ok.clicked.connect(dlg.accept)
        lay.addWidget(btn_ok)

        if dlg.exec() != QDialog.Accepted:
            return None
        return [
            lst.item(i).data(Qt.UserRole)
            for i in range(lst.count())
            if lst.item(i).checkState() == Qt.Checked
        ]

    def save_rules(self):
        if not self.mapping_rules:
            QMessageBox.information(self, "Export Rules", "No mapping rules to export.")
            return
        selected = self._select_rules_dialog("Select Rules to Export", "EXPORT SELECTED", self.mapping_rules)
        if not selected:
            return
        subset = {k: self.mapping_rules[k] for k in selected if k in self.mapping_rules}
        path, _ = QFileDialog.getSaveFileName(self, "Save NER Mapping Rules", "NER_maps.json", "JSON Files (*.json)")
        if path:
            try:
                save_rules_to_json(path, subset)
                QMessageBox.information(self, "Success", f"Saved {len(subset)} rules to {os.path.basename(path)}")
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Could not save rules: {e}")

    def load_rules(self):
        path, _ = QFileDialog.getOpenFileName(self, "Load NER Mapping Rules", "", "JSON Files (*.json)")
        if path:
            try:
                incoming = read_json_rules(path)
                selected = self._select_rules_dialog("Select Rules to Import", "IMPORT SELECTED", incoming)
                if not selected:
                    return
                count = merge_rules_dict(incoming, self.mapping_rules, selected_keys=selected)
                self.refresh_main_list()
                self.refresh_variant_list()
                self.rules_changed.emit()
                QMessageBox.information(self, "Success", f"Imported {count} rules from {os.path.basename(path)}")
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Could not load rules: {e}")

    def save_rules_to_db(self):
        if not self.mapping_rules:
            QMessageBox.information(self, "Database Rules", "No mapping rules to save.")
            return
        selected = self._select_rules_dialog("Select Rules to Save to DB", "SAVE SELECTED", self.mapping_rules)
        if not selected:
            return
        subset = {k: self.mapping_rules[k] for k in selected if k in self.mapping_rules}
        try:
            database.save_ner_cleaner_rules(subset, replace=False)
            QMessageBox.information(self, "Success", f"Saved {len(subset)} rules to database.")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to save rules to database: {e}")

    def load_rules_from_db(self):
        try:
            db_rules = database.get_ner_cleaner_rules()
            if not db_rules:
                QMessageBox.information(self, "Database Rules", "No NER cleaner rules found in database.")
                return
            selected = self._select_rules_dialog("Select Rules to Import from DB", "IMPORT SELECTED", db_rules)
            if not selected:
                return
            count = merge_rules_dict(db_rules, self.mapping_rules, selected_keys=selected)
            self.refresh_main_list()
            self.refresh_variant_list()
            self.rules_changed.emit()
            QMessageBox.information(self, "Success", f"Loaded and merged {count} rules from database.")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to load rules from database: {e}")

    def stop_workers(self):
        if self._batch_worker is not None:
            bw = self._batch_worker
            self._batch_worker = None
            for sig in (bw.progress, bw.finished, bw.error):
                try:
                    sig.disconnect()
                except Exception:
                    pass
            if bw.isRunning():
                bw.stop()
                if not bw.wait(500):
                    bw.terminate()
                    bw.wait(500)
        if not hasattr(self, "_dying_workers"):
            self._dying_workers = set()
        for w in list(self._active_workers):
            if w.isRunning():
                if hasattr(w, "stop"):
                    w.stop()
                self._dying_workers.add(w)
                try:
                    QThread.finished.__get__(w, QThread).connect(
                        lambda wk=w: (self._dying_workers.discard(wk), wk.deleteLater())
                    )
                except Exception:
                    pass
                w.quit()
        self._active_workers.clear()
