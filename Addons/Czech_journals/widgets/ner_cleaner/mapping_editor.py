import os
import json
from AnyQt.QtCore import Qt, QSize, pyqtSignal
from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QListWidget, QListWidgetItem,
    QPushButton, QLabel, QMessageBox, QFileDialog, QComboBox,
    QDoubleSpinBox, QInputDialog
)
from Orange.widgets import gui
from Addons.Czech_journals.widgets.ner_cleaner.custom_widgets import RemovableItemWidget
from Addons.Czech_journals.widgets.ner_cleaner.workers import NERAutoSuggestWorker
from Addons.Czech_journals.utils import database
from Addons.Czech_journals.widgets.common.style import (
    P,
    style_list_widget,
    style_list_widget_no_select,
    style_button_secondary,
    style_button_icon_add,
    label_style_section,
    label_style_caption,
)

class MappingEditorWidget(QWidget):
    rules_changed = pyqtSignal()
    apply_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.mapping_rules = {}
        self.suggester = None
        self._active_workers = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        box_editor = gui.widgetBox(self, "Mapping Editor")

        editor_h_layout = QHBoxLayout()
        editor_h_layout.setSpacing(8)

        panel_main = QWidget()
        panel_main_layout = QVBoxLayout(panel_main)
        panel_main_layout.setContentsMargins(0, 0, 4, 0)
        panel_main_layout.setSpacing(4)

        header_main = QHBoxLayout()
        lbl_main = QLabel("<b>Main Entities</b>")
        label_style_section(lbl_main)
        header_main.addWidget(lbl_main, 1)

        lbl_thresh = QLabel("Thresh:")
        label_style_caption(lbl_thresh)
        header_main.addWidget(lbl_thresh)

        self.spin_thresh = QDoubleSpinBox()
        self.spin_thresh.setRange(0.10, 0.95)
        self.spin_thresh.setSingleStep(0.05)
        self.spin_thresh.setValue(0.45)
        self.spin_thresh.setFixedWidth(55)
        self.spin_thresh.setToolTip("AUTO Suggestion similarity threshold")
        header_main.addWidget(self.spin_thresh)

        self.btn_add_main = QPushButton("+")
        self.btn_add_main.setFixedSize(24, 24)
        style_button_icon_add(self.btn_add_main)
        header_main.addWidget(self.btn_add_main)
        panel_main_layout.addLayout(header_main)

        self.main_list = QListWidget()
        self.main_list.setSpacing(2)
        style_list_widget(self.main_list)
        self.main_list.itemClicked.connect(self._on_main_item_clicked)
        panel_main_layout.addWidget(self.main_list, 1)
        editor_h_layout.addWidget(panel_main, 1)

        panel_sub = QWidget()
        panel_sub_layout = QVBoxLayout(panel_sub)
        panel_sub_layout.setContentsMargins(4, 0, 0, 0)
        panel_sub_layout.setSpacing(4)

        header_sub = QHBoxLayout()
        lbl_variants = QLabel("<b>Included Subentities</b>")
        label_style_section(lbl_variants)
        header_sub.addWidget(lbl_variants, 1)

        self.btn_manual = QPushButton("+ MANUAL")
        self.btn_manual.setCheckable(True)
        self.btn_manual.setFixedHeight(24)
        self.btn_manual.setToolTip("Toggle on to add clicked sidebar entities as subentities")
        self.btn_manual.setStyleSheet("""
            QPushButton {
                background-color: #f8fafc;
                color: #334155;
                border: 1px solid #cbd5e1;
                border-radius: 4px;
                font-size: 11px;
                font-weight: bold;
                padding: 2px 8px;
            }
            QPushButton:hover {
                background-color: #f1f5f9;
                border-color: #94a3b8;
            }
        """)
        self.btn_manual.toggled.connect(self._on_manual_toggled)
        header_sub.addWidget(self.btn_manual)
        panel_sub_layout.addLayout(header_sub)

        type_row = QHBoxLayout()
        self.btn_type = QPushButton("Type a custom subentity...")
        self.btn_type.setFixedHeight(22)
        self.btn_type.setToolTip("Type a custom subentity name")
        self.btn_type.setStyleSheet("""
            QPushButton {
                background-color: #f8fafc;
                color: #64748b;
                border: 1px solid #e2e8f0;
                border-radius: 4px;
                font-size: 10px;
                padding: 2px 8px;
                text-align: left;
            }
            QPushButton:hover {
                background-color: #f1f5f9;
                border-color: #94a3b8;
                color: #334155;
            }
        """)
        self.btn_type.clicked.connect(self.add_manual_by_text)
        type_row.addWidget(self.btn_type)
        panel_sub_layout.addLayout(type_row)

        self.rules_panel = QWidget()
        self.rules_panel_layout = QVBoxLayout(self.rules_panel)
        self.rules_panel_layout.setContentsMargins(0, 2, 0, 2)
        self.rules_panel.setVisible(False)
        cat_layout = QHBoxLayout()
        lbl_cat = QLabel("Override Target Category:")
        label_style_caption(lbl_cat)
        cat_layout.addWidget(lbl_cat)

        self.combo_override = QComboBox()
        self.combo_override.addItems(["Original", "PER", "ORG", "LOC", "MISC"])
        self.combo_override.currentTextChanged.connect(self._on_override_changed)
        cat_layout.addWidget(self.combo_override)
        self.rules_panel.layout().addLayout(cat_layout)
        panel_sub_layout.addWidget(self.rules_panel)

        self.variant_list = QListWidget()
        self.variant_list.setSpacing(2)
        style_list_widget_no_select(self.variant_list)
        panel_sub_layout.addWidget(self.variant_list, 1)
        editor_h_layout.addWidget(panel_sub, 1)

        box_editor.layout().addLayout(editor_h_layout)

        box_actions = gui.widgetBox(self, "Actions")
        actions_layout = QHBoxLayout()

        self.btn_save = QPushButton("Export Rules (JSON)")
        self.btn_save.clicked.connect(self.save_rules)
        self.btn_load = QPushButton("Import Rules (JSON)")
        self.btn_load.clicked.connect(self.load_rules)
        self.btn_load_db = QPushButton("Load Rules (DB)")
        self.btn_load_db.clicked.connect(self.load_rules_from_db)

        for b in [self.btn_save, self.btn_load, self.btn_load_db]:
            style_button_secondary(b)
            actions_layout.addWidget(b)

        self.btn_apply = QPushButton("APPLY")
        self.btn_apply.clicked.connect(self.apply_requested.emit)
        actions_layout.addWidget(self.btn_apply)
        box_actions.layout().addLayout(actions_layout)

        self.set_applied()

    def set_suggester(self, suggester):
        self.suggester = suggester

    def set_apply_pending(self):
        self.btn_apply.setEnabled(True)
        self.btn_apply.setText("APPLY")
        self.btn_apply.setStyleSheet("""
            QPushButton {
                background-color: #ea580c;
                color: white;
                font-weight: bold;
                font-size: 14px;
                padding: 8px 24px;
                border-radius: 4px;
                border: none;
            }
            QPushButton:hover {
                background-color: #c2410c;
            }
        """)

    def set_applied(self):
        self.btn_apply.setEnabled(False)
        self.btn_apply.setText("Applied")
        self.btn_apply.setStyleSheet("""
            QPushButton {
                background-color: #e2e8f0;
                color: #94a3b8;
                font-weight: bold;
                font-size: 14px;
                padding: 8px 24px;
                border-radius: 4px;
                border: 1px solid #cbd5e1;
            }
        """)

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
            self.btn_manual.setText("MANUAL [ON]")
            self.btn_manual.setStyleSheet("""
                QPushButton {
                    background-color: #ea580c;
                    color: white;
                    border: 1px solid #c2410c;
                    border-radius: 4px;
                    font-size: 11px;
                    font-weight: bold;
                    padding: 2px 8px;
                }
            """)
        else:
            self.btn_manual.setText("+ MANUAL")
            self.btn_manual.setStyleSheet("""
                QPushButton {
                    background-color: #f8fafc;
                    color: #334155;
                    border: 1px solid #cbd5e1;
                    border-radius: 4px;
                    font-size: 11px;
                    font-weight: bold;
                    padding: 2px 8px;
                }
                QPushButton:hover {
                    background-color: #f1f5f9;
                    border-color: #94a3b8;
                }
            """)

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
                "auto_run": False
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
            excluded_lookup=self.get_assigned_lookup()
        )
        self._active_workers.append(worker)
        worker.finished.connect(lambda m, res, w=worker: self._on_auto_suggest_finished(m, res, w))
        worker.error.connect(lambda err, w=worker: self._on_auto_suggest_error(err, w))
        worker.start()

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
            f"Enter subentity name for '{main_ent}':"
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

    def _on_main_item_clicked(self, item):
        self.rules_panel.setVisible(True)
        main_ent = item.data(Qt.UserRole)
        data = self.mapping_rules.get(main_ent, {})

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

    def refresh_main_list(self):
        selected_main = self.main_list.selectedItems()[0].data(Qt.UserRole) if self.main_list.selectedItems() else None
        self.main_list.clear()

        for main_ent, data in sorted(self.mapping_rules.items()):
            if isinstance(data, list):
                continue
            item = QListWidgetItem()
            item.setData(Qt.UserRole, main_ent)
            variants = data.get("variants", [])
            if main_ent.endswith("]") and " [" in main_ent:
                orig_name, _ = main_ent.rsplit(" [", 1)
                text = f"{orig_name} ({len(variants)})"
            else:
                text = f"{main_ent} ({len(variants)})"
            is_ignored = data.get("ignore", False)
            auto_run = data.get("auto_run", False)
            show_auto = not auto_run
            widget = RemovableItemWidget(
                text,
                lambda checked=False, m=main_ent: self.delete_main_entity(m),
                ignore_cb=lambda m=main_ent: self.toggle_ignore_main_entity(m),
                is_ignored=is_ignored,
                auto_cb=lambda m=main_ent: self.run_auto_suggest(m),
                show_auto=show_auto
            )
            item.setSizeHint(QSize(0, 34))
            self.main_list.addItem(item)
            self.main_list.setItemWidget(item, widget)

            if main_ent == selected_main:
                item.setSelected(True)

    def refresh_variant_list(self):
        self.variant_list.clear()
        selected = self.main_list.selectedItems()
        if not selected:
            return

        main_ent = selected[0].data(Qt.UserRole)
        if main_ent in self.mapping_rules and isinstance(self.mapping_rules[main_ent], dict):
            for v in sorted(self.mapping_rules[main_ent].get("variants", [])):
                item = QListWidgetItem()
                item.setData(Qt.UserRole, v)
                widget = RemovableItemWidget(v, lambda checked=False, var=v, m=main_ent: self.delete_variant(m, var))
                item.setSizeHint(QSize(0, 26))
                self.variant_list.addItem(item)
                self.variant_list.setItemWidget(item, widget)

    def save_rules(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save NER Mapping Rules", "NER_maps.json", "JSON Files (*.json)")
        if path:
            try:
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(self.mapping_rules, f, ensure_ascii=False, indent=2)
                QMessageBox.information(self, "Success", f"Rules saved to {os.path.basename(path)}")
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Could not save rules: {e}")

    def load_rules(self):
        path, _ = QFileDialog.getOpenFileName(self, "Load NER Mapping Rules", "", "JSON Files (*.json)")
        if path:
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)

                for main_ent, rules in data.items():
                    if isinstance(rules, list):
                        rules = {"variants": rules, "ignore": False, "override": "Original", "auto_run": True}
                    if main_ent not in self.mapping_rules:
                        self.mapping_rules[main_ent] = {"variants": [], "ignore": False, "override": "Original", "auto_run": True}

                    self.mapping_rules[main_ent]["ignore"] = rules.get("ignore", False)
                    self.mapping_rules[main_ent]["override"] = rules.get("override", "Original")
                    self.mapping_rules[main_ent]["auto_run"] = rules.get("auto_run", True)

                    for v in rules.get("variants", []):
                        if v not in self.mapping_rules[main_ent]["variants"]:
                            self.mapping_rules[main_ent]["variants"].append(v)

                self.refresh_main_list()
                self.refresh_variant_list()
                self.rules_changed.emit()
                QMessageBox.information(self, "Success", f"Rules loaded from {os.path.basename(path)}")
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Could not load rules: {e}")

    def load_rules_from_db(self):
        try:
            db_rules = database.get_ner_cleaner_rules()
            if not db_rules:
                QMessageBox.information(self, "Database Rules", "No NER cleaner rules found in database model cache.")
                return
            count = 0
            for main_ent, data in db_rules.items():
                if isinstance(data, list):
                    data = {"variants": data, "ignore": False, "override": "Original", "auto_run": True}
                if main_ent not in self.mapping_rules:
                    self.mapping_rules[main_ent] = data
                    count += 1
                else:
                    curr_vars = self.mapping_rules[main_ent].get("variants", [])
                    merged = list(dict.fromkeys(curr_vars + data.get("variants", [])))
                    self.mapping_rules[main_ent]["variants"] = merged
                    self.mapping_rules[main_ent]["ignore"] = data.get("ignore", self.mapping_rules[main_ent].get("ignore", False))
                    self.mapping_rules[main_ent]["override"] = data.get("override", self.mapping_rules[main_ent].get("override", "Original"))
                    self.mapping_rules[main_ent]["auto_run"] = data.get("auto_run", True)
                    count += 1
            self.refresh_main_list()
            self.refresh_variant_list()
            self.rules_changed.emit()
            QMessageBox.information(self, "Success", f"Loaded and merged {count} rules from database.")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to load rules from database: {e}")

    def stop_workers(self):
        for w in list(self._active_workers):
            if w.isRunning():
                w.stop()
                w.wait(200)
        self._active_workers.clear()
