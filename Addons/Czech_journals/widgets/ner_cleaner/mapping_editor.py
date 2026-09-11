import os
import json
from AnyQt.QtCore import Qt, QSize, pyqtSignal
from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QListWidget, QListWidgetItem,
    QPushButton, QLabel, QMessageBox, QFileDialog, QComboBox, QCheckBox
)
from Orange.widgets import gui
from Addons.Czech_journals.widgets.ner_cleaner.custom_widgets import RemovableItemWidget

class MappingEditorWidget(QWidget):
    rules_changed = pyqtSignal()
    apply_requested = pyqtSignal()
    auto_apply_changed = pyqtSignal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.mapping_rules = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        box_editor = gui.widgetBox(self, "Mapping Editor")

        main_header = QHBoxLayout()
        lbl_main = QLabel("<b>Main Entities</b>")
        lbl_main.setStyleSheet("font-size: 13px; color: #334155;")
        main_header.addWidget(lbl_main, 1)

        self.btn_add_main = QPushButton("+")
        self.btn_add_main.setFixedSize(24, 24)
        self.btn_add_main.setStyleSheet("QPushButton { font-weight: bold; font-size: 16px; background: #ea580c; color: white; border-radius: 12px; padding-bottom: 2px; } QPushButton:hover { background: #c2410c; }")
        main_header.addWidget(self.btn_add_main)
        box_editor.layout().addLayout(main_header)

        self.main_list = QListWidget()
        self.main_list.setSpacing(2)
        self.main_list.setStyleSheet("""
            QListWidget { border: 1px solid #cbd5e1; border-radius: 6px; background-color: #ffffff; }
            QListWidget::item { border-bottom: 1px solid #f1f5f9; border-radius: 4px; }
            QListWidget::item:selected { background-color: #ffedd5; }
            QListWidget::item:hover:!selected { background-color: #f8fafc; }
        """)
        self.main_list.itemClicked.connect(self._on_main_item_clicked)
        box_editor.layout().addWidget(self.main_list, 1)

        self.rules_panel = QWidget()
        self.rules_panel_layout = QVBoxLayout(self.rules_panel)
        self.rules_panel_layout.setContentsMargins(0, 5, 0, 5)
        self.rules_panel.setVisible(False)
        box_editor.layout().addWidget(self.rules_panel)
        cat_layout = QHBoxLayout()
        lbl_cat = QLabel("Override Target Category:")
        lbl_cat.setStyleSheet("font-size: 11px; color: #475569;")
        cat_layout.addWidget(lbl_cat)

        self.combo_override = QComboBox()
        self.combo_override.addItems(["Original", "PER", "ORG", "LOC", "MISC"])
        self.combo_override.currentTextChanged.connect(self._on_override_changed)
        cat_layout.addWidget(self.combo_override)
        self.rules_panel.layout().addLayout(cat_layout)

        lbl_variants = QLabel("<b>Included Subentities</b>")
        lbl_variants.setStyleSheet("margin-top: 5px; font-size: 13px; color: #334155;")
        box_editor.layout().addWidget(lbl_variants)

        self.variant_list = QListWidget()
        self.variant_list.setSpacing(2)
        self.variant_list.setStyleSheet("""
            QListWidget { border: 1px solid #cbd5e1; border-radius: 6px; background-color: #ffffff; }
            QListWidget::item { border-bottom: 1px solid #f1f5f9; border-radius: 4px; }
            QListWidget::item:hover { background-color: #f8fafc; }
        """)
        box_editor.layout().addWidget(self.variant_list, 1)

        box_actions = gui.widgetBox(self, "Actions")
        actions_layout = QHBoxLayout()

        self.btn_save = QPushButton("Export Rules (JSON)")
        self.btn_save.clicked.connect(self.save_rules)
        self.btn_load = QPushButton("Import Rules (JSON)")
        self.btn_load.clicked.connect(self.load_rules)

        for b in [self.btn_save, self.btn_load]:
            b.setStyleSheet("padding: 8px; font-weight: bold; background: #f1f5f9; border: 1px solid #cbd5e1; border-radius: 4px; color: #475569;")
            actions_layout.addWidget(b)

        self.cb_auto = QCheckBox("Auto Apply")
        self.cb_auto.setChecked(True)
        self.cb_auto.setStyleSheet("font-size: 12px; font-weight: 500; color: #475569; margin-left: 8px;")
        self.cb_auto.toggled.connect(self.auto_apply_changed.emit)
        actions_layout.addWidget(self.cb_auto)

        self.btn_apply = QPushButton("APPLY")
        self.btn_apply.setStyleSheet("""
            QPushButton { background-color: #ea580c; color: white; font-weight: bold; font-size: 14px; padding: 8px 24px; border-radius: 4px; }
            QPushButton:disabled { background-color: #cbd5e1; color: #94a3b8; }
        """)
        self.btn_apply.clicked.connect(self.apply_requested.emit)
        actions_layout.addWidget(self.btn_apply)

        box_actions.layout().addLayout(actions_layout)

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

    def handle_entity_click(self, unique_id):
        is_main_selected = bool(self.main_list.selectedItems())
        if is_main_selected:
            main_ent = self.main_list.selectedItems()[0].data(Qt.UserRole)
            if unique_id != main_ent and unique_id not in self.mapping_rules[main_ent]["variants"]:
                self.mapping_rules[main_ent]["variants"].append(unique_id)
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
                    break
        else:
            self.mapping_rules[unique_id] = {
                "variants": [],
                "ignore": False,
                "override": "Original"
            }
            self.refresh_main_list()
            self.rules_changed.emit()
            for i in range(self.main_list.count()):
                if self.main_list.item(i).data(Qt.UserRole) == unique_id:
                    self.main_list.setCurrentRow(i)
                    break

    def delete_main_entity(self, main_ent):
        if main_ent in self.mapping_rules:
            del self.mapping_rules[main_ent]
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
        selected = self.main_list.selectedItems()
        if selected and selected[0].data(Qt.UserRole) == main_ent:
            self.cb_ignore.blockSignals(True)
            self.cb_ignore.setChecked(not current)
            self.cb_ignore.blockSignals(False)
        self.refresh_main_list()
        self.rules_changed.emit()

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
                text = f"{orig_name} ({len(variants)} entities)"
            else:
                text = f"{main_ent} ({len(variants)} entities)"
            is_ignored = data.get("ignore", False)
            widget = RemovableItemWidget(
                text,
                lambda checked=False, m=main_ent: self.delete_main_entity(m),
                ignore_cb=lambda m=main_ent: self.toggle_ignore_main_entity(m),
                is_ignored=is_ignored,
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
                item.setSizeHint(QSize(0, 34))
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
                        rules = {"variants": rules, "ignore": False, "override": "Original"}
                    if main_ent not in self.mapping_rules:
                        self.mapping_rules[main_ent] = {"variants": [], "ignore": False, "override": "Original"}

                    self.mapping_rules[main_ent]["ignore"] = rules.get("ignore", False)
                    self.mapping_rules[main_ent]["override"] = rules.get("override", "Original")

                    for v in rules.get("variants", []):
                        if v not in self.mapping_rules[main_ent]["variants"]:
                            self.mapping_rules[main_ent]["variants"].append(v)

                self.refresh_main_list()
                self.refresh_variant_list()
                self.rules_changed.emit()
                QMessageBox.information(self, "Success", f"Rules loaded from {os.path.basename(path)}")
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Could not load rules: {e}")
