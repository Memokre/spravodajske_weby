from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QListWidget, QListWidgetItem, 
    QPushButton, QMessageBox, QLabel, QFrame, QDialog, QTextEdit, 
    QStackedWidget, QFileDialog, QCheckBox
)
from AnyQt.QtCore import Qt
import json
from Addons.Czech_journals.widgets.smart_scraper.learning_tab.override_dialog import OverrideDialog

class ConflictDialog(QDialog):
    def __init__(self, domain, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Import Conflict")
        self.resize(400, 200)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"<h3>Profile Conflict: {domain}</h3>"))
        layout.addWidget(QLabel("This domain already exists in your library. What would you like to do?"))
        
        self.apply_all = QCheckBox("Apply this choice to all remaining conflicts")
        layout.addWidget(self.apply_all)
        
        btns = QHBoxLayout()
        self.btn_keep = QPushButton("Keep My Existing")
        self.btn_overwrite = QPushButton("Overwrite with New")
        self.btn_skip = QPushButton("Skip This One")
        
        btns.addWidget(self.btn_keep)
        btns.addWidget(self.btn_overwrite)
        btns.addWidget(self.btn_skip)
        layout.addLayout(btns)
        
        self.result_choice = None
        self.btn_keep.clicked.connect(lambda: self._close_with("keep"))
        self.btn_overwrite.clicked.connect(lambda: self._close_with("overwrite"))
        self.btn_skip.clicked.connect(lambda: self._close_with("skip"))

    def _close_with(self, choice):
        self.result_choice = choice
        self.accept()

class RulesViewerDialog(QDialog):
    def __init__(self, domain, site_data, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Rules for {domain}")
        self.resize(600, 500)
        layout = QVBoxLayout(self)
        
        self.stack = QStackedWidget()
        layout.addWidget(self.stack)
        
        # Simplified View
        page_sim = QWidget()
        v1 = QVBoxLayout(page_sim)
        self.recap_label = QLabel()
        self.recap_label.setWordWrap(True)
        v1.addWidget(self.recap_label)
        v1.addStretch()
        self.stack.addWidget(page_sim)
        
        # JSON View
        page_json = QWidget()
        v2 = QVBoxLayout(page_json)
        self.recap_text = QTextEdit()
        self.recap_text.setReadOnly(True)
        v2.addWidget(self.recap_text)
        self.stack.addWidget(page_json)
        
        # Toggle Buttons
        toggle = QHBoxLayout()
        b_sim = QPushButton("Simplified", clicked=lambda: self.stack.setCurrentIndex(0))
        b_json = QPushButton("JSON", clicked=lambda: self.stack.setCurrentIndex(1))
        toggle.addWidget(b_sim)
        toggle.addWidget(b_json)
        layout.addLayout(toggle)
        
        # Close Button
        btn_close = QPushButton("Close")
        btn_close.clicked.connect(self.accept)
        layout.addWidget(btn_close)
        
        # Populate
        self.recap_text.setPlainText(json.dumps(site_data, indent=4))
        
        summary = f"<h2>{site_data.get('friendly_name', domain)}</h2>"
        summary += f"<b>Domain:</b> {domain}<br><br>"
        summary += "<b>Global Selectors:</b><ul>"
        for k in ["title", "author", "date"]:
            sel = site_data.get(f"{k}_selector", "Not set")
            summary += f"<li><b>{k.capitalize()}:</b> {sel}</li>"
        summary += "</ul>"
        
        overrides = site_data.get("overrides", {})
        if overrides:
            summary += f"<b>Custom Section Rules:</b> {len(overrides)} sections defined.<br>"
            
        blocked = site_data.get("blocked_path_prefixes", [])
        if blocked:
            summary += f"<b>Blocked Paths:</b> {len(blocked)} paths blocked."
            
        self.recap_label.setText(summary)

class EditTab(QWidget):
    def __init__(self, parent_tab, main_widget):
        super().__init__(parent_tab)
        self.main = main_widget
        self.main_layout = QVBoxLayout(self)
        self.setLayout(self.main_layout)
        
        # Header Row with Export/Import
        header_row = QHBoxLayout()
        header_label = QLabel("<h2 style='color: #1976d2;'>Manage Smart Profiles</h2>")
        header_row.addWidget(header_label)
        header_row.addStretch()
        
        btn_import = QPushButton("📥 Import Rules")
        btn_import.clicked.connect(self.on_import)
        header_row.addWidget(btn_import)
        
        btn_export = QPushButton("📤 Export Rules")
        btn_export.clicked.connect(self.on_export)
        header_row.addWidget(btn_export)
        
        self.main_layout.addLayout(header_row)
        
        # Horizontal Master-Detail Layout
        self.content_layout = QHBoxLayout()
        self.main_layout.addLayout(self.content_layout)
        
        # LEFT: Profile List with explicit high-contrast styling
        self.source_list = QListWidget()
        self.source_list.setStyleSheet("""
            QListWidget {
                border: 1px solid #ddd;
                border-radius: 4px;
                background-color: white;
                outline: 0;
            }
            QListWidget::item { 
                padding: 12px; 
                border-bottom: 1px solid #f0f0f0;
                color: #333;
            }
            QListWidget::item:selected {
                background-color: #2196F3;
                color: white;
                font-weight: bold;
            }
            QListWidget::item:hover {
                background-color: #2196F3;
                color: white;
            }
        """)
        self.source_list.currentItemChanged.connect(self.on_selection_changed)
        self.content_layout.addWidget(self.source_list, 1)
        
        # RIGHT: Action Sidebar
        self.action_sidebar = QFrame()
        self.action_sidebar.setFrameShape(QFrame.StyledPanel)
        self.action_sidebar.setMinimumWidth(220)
        self.action_sidebar.setStyleSheet("background-color: #f9f9f9; border-radius: 8px; border: 1px solid #ddd;")
        sidebar_layout = QVBoxLayout(self.action_sidebar)
        
        self.details_label = QLabel("<b>Select a profile</b><br>to view actions")
        self.details_label.setAlignment(Qt.AlignCenter)
        self.details_label.setWordWrap(True)
        sidebar_layout.addWidget(self.details_label)
        
        sidebar_layout.addSpacing(20)
        
        # Discovery Button
        self.btn_discovery = QPushButton("Run Discovery")
        self.btn_discovery.setStyleSheet("background-color: #2196F3; color: white; font-weight: bold; padding: 10px;")
        self.btn_discovery.clicked.connect(self.on_run_discovery)
        self.btn_discovery.setEnabled(False)
        sidebar_layout.addWidget(self.btn_discovery)
        
        sidebar_layout.addSpacing(10)
        
        self.btn_view_rules = QPushButton("See Rules")
        self.btn_view_rules.setStyleSheet("padding: 8px;")
        self.btn_view_rules.clicked.connect(self.on_view_rules)
        self.btn_view_rules.setEnabled(False)
        sidebar_layout.addWidget(self.btn_view_rules)
        
        self.btn_overrides = QPushButton("Section Rules...")
        self.btn_overrides.setStyleSheet("background-color: #FF9800; color: white; font-weight: bold; padding: 8px;")
        self.btn_overrides.clicked.connect(self.on_manage_overrides)
        self.btn_overrides.setEnabled(False)
        sidebar_layout.addWidget(self.btn_overrides)
        
        self.btn_rename = QPushButton("Rename Profile")
        self.btn_rename.setStyleSheet("padding: 8px;")
        self.btn_rename.clicked.connect(self.on_rename)
        self.btn_rename.setEnabled(False)
        sidebar_layout.addWidget(self.btn_rename)
        
        sidebar_layout.addStretch()
        
        self.btn_delete = QPushButton("Delete Profile")
        self.btn_delete.setStyleSheet("background-color: #f44336; color: white; font-weight: bold; padding: 10px;")
        self.btn_delete.clicked.connect(self.on_delete)
        self.btn_delete.setEnabled(False)
        sidebar_layout.addWidget(self.btn_delete)
        
        self.content_layout.addWidget(self.action_sidebar)
        
        self.refresh()

    def refresh(self):
        self.source_list.clear()
        for domain, site_data in self.main.orch.knowledge.items():
            name = site_data.get("friendly_name") or domain
            item = QListWidgetItem(name)
            item.setData(Qt.UserRole, domain)
            self.source_list.addItem(item)

    def on_selection_changed(self, current, previous):
        has_selection = current is not None
        self.btn_discovery.setEnabled(has_selection)
        self.btn_view_rules.setEnabled(has_selection)
        self.btn_overrides.setEnabled(has_selection)
        self.btn_rename.setEnabled(has_selection)
        self.btn_delete.setEnabled(has_selection)
        
        if has_selection:
            name = current.text()
            domain = current.data(Qt.UserRole)
            self.details_label.setText(f"<b style='color: #1976d2;'>{name}</b><br><small>{domain}</small>")
        else:
            self.details_label.setText("<b>Select a profile</b><br>to view actions")

    def on_run_discovery(self):
        item = self.source_list.currentItem()
        if item:
            domain = item.data(Qt.UserRole)
            # Correctly target the nested url_input in Step 1
            self.main.learning_tab.step_discovery.url_input.setText(domain)
            # Switch to Learning Tab
            self.main.tabs_widget.setCurrentIndex(2)
            # Trigger the discovery logic
            self.main.learning_tab.step_discovery.on_start()

    def on_view_rules(self):
        item = self.source_list.currentItem()
        if item:
            domain = item.data(Qt.UserRole)
            site_data = self.main.orch.knowledge.get(domain, {})
            dlg = RulesViewerDialog(domain, site_data, self)
            dlg.exec_()

    def on_manage_overrides(self):
        item = self.source_list.currentItem()
        if item:
            domain = item.data(Qt.UserRole)
            dlg = OverrideDialog(domain, self.main.orch, self)
            dlg.exec_()

    def on_rename(self):
        item = self.source_list.currentItem()
        if not item: return
        domain = item.data(Qt.UserRole)
        from AnyQt.QtWidgets import QInputDialog
        new_name, ok = QInputDialog.getText(self, "Rename Profile", "Enter new friendly name:", text=item.text())
        if ok and new_name:
            self.main.orch.knowledge[domain]["friendly_name"] = new_name
            self.main.orch.save_knowledge()
            self.main.refresh_all_tabs()

    def on_delete(self):
        item = self.source_list.currentItem()
        if not item: return
        domain = item.data(Qt.UserRole)
        confirm = QMessageBox.question(self, "Confirm Delete", f"Delete profile for '{domain}'?", QMessageBox.Yes | QMessageBox.No)
        if confirm == QMessageBox.Yes:
            if domain in self.main.orch.knowledge:
                del self.main.orch.knowledge[domain]
                self.main.orch.save_knowledge()
                self.main.refresh_all_tabs()

    def on_export(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export Profiles", "site_knowledge_export.json", "JSON Files (*.json)")
        if path:
            try:
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(self.main.orch.knowledge, f, indent=4, ensure_ascii=False)
                QMessageBox.information(self, "Export Success", f"Successfully exported {len(self.main.orch.knowledge)} profiles.")
            except Exception as e:
                QMessageBox.critical(self, "Export Error", f"Failed to export: {e}")

    def on_import(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import Profiles", "", "JSON Files (*.json)")
        if not path: return
        
        try:
            with open(path, "r", encoding="utf-8") as f:
                new_data = json.load(f)
            
            if not isinstance(new_data, dict):
                raise ValueError("Invalid format: Root must be a JSON object (dictionary).")
                
            imported_count = 0
            skipped_count = 0
            batch_choice = None
            
            for domain, rules in new_data.items():
                if domain in self.main.orch.knowledge:
                    # Resolve conflict
                    choice = batch_choice
                    if not choice:
                        dlg = ConflictDialog(domain, self)
                        if dlg.exec_():
                            choice = dlg.result_choice
                            if dlg.apply_all.isChecked():
                                batch_choice = choice
                        else:
                            choice = "skip" # Dialog cancelled
                    
                    if choice == "keep" or choice == "skip":
                        skipped_count += 1
                        continue
                    # else choice is "overwrite" -> proceed
                
                self.main.orch.knowledge[domain] = rules
                imported_count += 1
            
            self.main.orch.save_knowledge()
            self.main.refresh_all_tabs()
            QMessageBox.information(self, "Import Complete", f"Imported: {imported_count}\nSkipped/Kept: {skipped_count}")
            
        except Exception as e:
            QMessageBox.critical(self, "Import Error", f"Failed to import: {e}")
