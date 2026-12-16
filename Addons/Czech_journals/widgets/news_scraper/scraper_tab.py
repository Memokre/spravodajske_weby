import os
import sys
from AnyQt.QtWidgets import (
    QWidget, QListWidget, QCheckBox, QListWidgetItem, QSpinBox,
    QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QMessageBox,
    QDialog, QLineEdit, QApplication
)
from AnyQt.QtGui import QIcon, QColor, QPixmap, QPainter, QFont
from AnyQt.QtCore import Qt, QSize
from Orange.widgets import gui
from Addons.Czech_journals.widgets.news_scraper import orchestrator as news_orchestrator
from Addons.Czech_journals.widgets.common.style import (
    style_button_primary, style_button_danger, style_button_utility,
    style_combo, make_cli_icon, make_clipboard_icon,
    build_card, HelpButton, P, hover_color
)

class ScraperTab(QWidget):
    def __init__(self, parent_tab, main_widget):
        super().__init__(parent_tab) 
        self.main = main_widget
        self.is_scraping = False
        self._updating = False
        
        self.main_layout = QVBoxLayout()
        self.main_layout.setContentsMargins(8, 8, 8, 8)
        self.main_layout.setSpacing(6)
        self.setLayout(self.main_layout)

        box_source, box_source_layout = build_card(parent=self, padding=10)
        title_layout = QHBoxLayout()
        title_label = QLabel("Select Sources")
        title_label.setStyleSheet(f"font-weight: bold; font-size: 12px; color: {P.SLATE_800}; border: none;")
        title_layout.addWidget(title_label)

        self.btn_legend = HelpButton(
            "Green = scraped ok | Blue = running | Red = failed | Yellow = partial\nClick for full status legend.",
            parent=box_source,
        )
        self.btn_legend.clicked.connect(self.show_legend)
        title_layout.addStretch()
        title_layout.addWidget(self.btn_legend)
        box_source_layout.addLayout(title_layout)

        sel_row = QHBoxLayout()
        self.btn_select_all = QPushButton("All")
        self.btn_select_all.setFixedHeight(22)
        self.btn_select_all.clicked.connect(lambda: self._set_all_checked(True))
        self.btn_select_none = QPushButton("None")
        self.btn_select_none.setFixedHeight(22)
        self.btn_select_none.clicked.connect(lambda: self._set_all_checked(False))
        self.lbl_selected_count = QLabel("0 / 0 selected")
        self.lbl_selected_count.setStyleSheet(f"color: {P.SLATE_500}; font-size: 11px;")
        sel_row.addWidget(self.btn_select_all)
        sel_row.addWidget(self.btn_select_none)
        sel_row.addStretch()
        sel_row.addWidget(self.lbl_selected_count)
        box_source_layout.addLayout(sel_row)

        lists_layout = QHBoxLayout()
        lists_layout.setSpacing(6)
        self.source_list_left = QListWidget()
        self.source_list_right = QListWidget()
        self.source_list_left.itemChanged.connect(self.on_item_changed)
        self.source_list_right.itemChanged.connect(self.on_item_changed)
        lists_layout.addWidget(self.source_list_left)
        lists_layout.addWidget(self.source_list_right)

        self.refresh_sources()
        box_source_layout.addLayout(lists_layout)
        self.main_layout.addWidget(box_source, 1)

        box_settings, box_settings_layout = build_card(title="Settings", parent=self, padding=8)
        box_settings_layout.setSpacing(4)

        chk_row = QHBoxLayout()
        cb_new = gui.checkBox(
            None, self.main, "only_new_articles",
            label="NEW ARTICLES ONLY",
            tooltip="If activated, only articles not already in the database are scraped."
        )
        cb_fill = gui.checkBox(
            None, self.main, "fill_from_db",
            label="Fill missing from DB",
            tooltip="If the scraper finds fewer new articles than the limit, fill the rest with the newest articles from the DB."
        )
        chk_row.addWidget(cb_new)
        chk_row.addSpacing(12)
        chk_row.addWidget(cb_fill)
        chk_row.addStretch()
        box_settings_layout.addLayout(chk_row)

        limit_row = QHBoxLayout()
        limit_row.addWidget(QLabel("Article Limit:"))
        self.spin_limit = gui.spin(None, self.main, "scraper_article_limit", 1, 100000)
        self.spin_limit.setValue(self.main.scraper_article_limit)
        limit_row.addWidget(self.spin_limit)
        self.combo_articles_limit_mode = gui.comboBox(
            None, self.main, "scraper_articles_limit_mode",
            items=["Total limit", "Per category limit"]
        )
        style_combo(self.combo_articles_limit_mode)
        limit_row.addWidget(self.combo_articles_limit_mode)
        limit_row.addSpacing(12)
        cb_multi = gui.checkBox(
            None, self.main, "is_multi", "PARALLEL TABS",
            callback=self.toggle_parallel_tabs
        )
        limit_row.addWidget(cb_multi)
        self.spin_tabs = gui.spin(
            None, self.main, "num_threads", 1, 16, step=1,
            label="MAX TABS:"
        )
        self.spin_tabs.setEnabled(self.main.is_multi)
        limit_row.addWidget(self.spin_tabs)
        box_settings_layout.addLayout(limit_row)

        self.main_layout.addWidget(box_settings)

        control_layout = QHBoxLayout()
        control_layout.setSpacing(6)

        self.btn_toggle = gui.button(None, self, "START SCRAPING", callback=self.toggle_scraping)
        self.btn_toggle.setFixedHeight(40)

        self.btn_save_startup = QPushButton("💾")
        self.btn_save_startup.setFixedSize(40, 40)
        self.btn_save_startup.setToolTip("Save these settings to run automatically when workflow opens")
        style_button_utility(self.btn_save_startup, font_size=18)
        self.btn_save_startup.clicked.connect(self.save_startup_action)

        self.btn_freeze = QPushButton("❄️")
        self.btn_freeze.setCheckable(True)
        self.btn_freeze.setFixedSize(40, 40)
        self.btn_freeze.setToolTip("FREEZE CURRENT\nOUTPUTS")
        self.btn_freeze.toggled.connect(self.main.on_freeze_toggled)

        self.btn_cli = QPushButton("")
        self.btn_cli.setFixedSize(40, 40)
        self.btn_cli.setIcon(make_cli_icon(P.WHITE, size=22))
        self.btn_cli.setIconSize(QSize(22, 22))
        self.btn_cli.setToolTip("Show CLI scraper command")
        style_button_utility(self.btn_cli, font_size=14)
        self.btn_cli.clicked.connect(self.show_cli_dialog)

        control_layout.addWidget(self.btn_toggle, 1)
        control_layout.addWidget(self.btn_save_startup)
        control_layout.addWidget(self.btn_freeze)
        control_layout.addWidget(self.btn_cli)

        self.update_button_style(scraping=False)
        self.main_layout.addLayout(control_layout)

    def _iter_source_items(self):
        for lst in (self.source_list_left, self.source_list_right):
            for i in range(lst.count()):
                yield lst.item(i)

    def _update_selected_count_label(self):
        items = list(self._iter_source_items())
        checked = sum(1 for it in items if it.checkState() == Qt.Checked)
        self.lbl_selected_count.setText(f"{checked} / {len(items)} selected")

    def toggle_parallel_tabs(self):
        if hasattr(self, "spin_tabs"):
            self.spin_tabs.setEnabled(self.main.is_multi)

    def refresh_sources(self):
        self._updating = True
        self.source_list_left.clear()
        self.source_list_right.clear()
        hardcoded_sources = sorted(news_orchestrator.get_available_sources(), key=lambda s: s.lower())
        mid = (len(hardcoded_sources) + 1) // 2
        for idx, src in enumerate(hardcoded_sources):
            item = QListWidgetItem(f"🔒 {src}")
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            if src in self.main.scraper_selected_sources:
                item.setCheckState(Qt.Checked)
            else:
                item.setCheckState(Qt.Unchecked)
            item.setData(Qt.UserRole, ("hardcoded", src))
            item.setIcon(self.create_dot_icon("gray"))
            target_list = self.source_list_left if idx < mid else self.source_list_right
            target_list.addItem(item)
        self._updating = False
        self._update_selected_count_label()

    def create_dot_icon(self, color_name):
        size = 12
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        color_map = {
            "green": QColor(P.EMERALD_500),
            "yellow": QColor(P.AMBER_500),
            "red": QColor(P.DANGER),
            "gray": QColor(P.SLATE_300),
            "blue": QColor(P.INFO)
        }
        color = color_map.get(color_name, QColor("gray"))
        painter.setBrush(color)
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(1, 1, size-2, size-2)
        painter.end()
        return QIcon(pixmap)

    def show_cli_dialog(self):
        repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
        py_exec = sys.executable
        try:
            rel_py = os.path.relpath(py_exec, repo_root)
            if not rel_py.startswith(".."):
                py_exec = rel_py
        except ValueError:
            pass
        py_token = f'"{py_exec}"' if " " in py_exec else py_exec

        all_sources = news_orchestrator.get_available_sources()
        selected = [it.data(Qt.UserRole) for it in self._iter_source_items() if it.checkState() == Qt.Checked]
        cmd_parts = [
            py_token,
            "Scheduled_scripts/run_automation.py",
            "--limit",
            str(int(self.main.scraper_article_limit)),
            "--workers",
            str(int(self.main.num_threads) if self.main.is_multi else 1),
        ]
        if not self.main.only_new_articles:
            cmd_parts.append("--db-match")
        if selected and len(selected) < len(all_sources):
            cmd_parts.append("--sources")
            for val in selected:
                src_name = str(val[1] if isinstance(val, (tuple, list)) and len(val) > 1 else val)
                cmd_parts.append(f'"{src_name}"' if " " in src_name else src_name)
        cmd_str = " ".join(cmd_parts)

        dlg = QDialog(self)
        dlg.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        dlg.setWindowTitle("CLI Scraper Command")
        dlg.setMinimumWidth(580)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(8)

        lbl_head = QLabel("<b>For scraping without opening an app</b>, run the following command from folder:")
        lay.addWidget(lbl_head)

        clip_icon = make_clipboard_icon(P.WHITE, size=16)

        row_path = QHBoxLayout()
        txt_path = QLineEdit(repo_root)
        txt_path.setReadOnly(True)
        btn_cp_path = QPushButton("")
        btn_cp_path.setIcon(clip_icon)
        btn_cp_path.setIconSize(QSize(16, 16))
        btn_cp_path.setFixedSize(28, 28)
        btn_cp_path.setToolTip("Copy folder path")
        style_button_utility(btn_cp_path, font_size=11)
        btn_cp_path.clicked.connect(lambda: QApplication.clipboard().setText(repo_root))
        row_path.addWidget(txt_path, 1)
        row_path.addWidget(btn_cp_path)
        lay.addLayout(row_path)

        lay.addWidget(QLabel("Command:"))
        row_cmd = QHBoxLayout()
        txt_cmd = QLineEdit(cmd_str)
        txt_cmd.setReadOnly(True)
        btn_cp_cmd = QPushButton("")
        btn_cp_cmd.setIcon(clip_icon)
        btn_cp_cmd.setIconSize(QSize(16, 16))
        btn_cp_cmd.setFixedSize(28, 28)
        btn_cp_cmd.setToolTip("Copy command")
        style_button_utility(btn_cp_cmd, font_size=11)
        btn_cp_cmd.clicked.connect(lambda: QApplication.clipboard().setText(cmd_str))
        row_cmd.addWidget(txt_cmd, 1)
        row_cmd.addWidget(btn_cp_cmd)
        lay.addLayout(row_cmd)

        dlg.exec()

    def show_legend(self):
        msg = QMessageBox(self)
        msg.setWindowTitle("Scraper Status Legend")
        msg.setIcon(QMessageBox.NoIcon)
        msg.setText("<b>Status Signaling Guide:</b>")
        msg.setInformativeText(
            "<ul style='margin-left: -20px;'>"
            f"<li><span style='color: {P.INFO};'>●</span> <b>Blue:</b> Running...</li>"
            f"<li><span style='color: {P.EMERALD_500};'>●</span> <b>Green:</b> Success!</li>"
            f"<li><span style='color: {P.DANGER};'>●</span> <b>Red:</b> Critical Failure!</li>"
            f"<li><span style='color: {P.AMBER_500};'>●</span> <b>Yellow:</b> Partial Success.</li>"
            f"<li><span style='color: {P.SLATE_300};'>●</span> <b>Gray:</b> Idle / Pending.</li>"
            "<li><b>🔒 Lock Icon:</b> Hardcoded source.</li>"
            "</ul>"
        )
        msg.exec_()

    def update_button_style(self, scraping=False):
        if hasattr(self, '_db_error_state') and self._db_error_state: return
        text = "STOP SCRAPING" if scraping else "START SCRAPING"
        self.btn_toggle.setText(text)
        if scraping:
            style_button_danger(self.btn_toggle, font_size=12)
        else:
            style_button_primary(self.btn_toggle, font_size=12)

    def show_db_error(self):
        self._db_error_state = True
        self.btn_toggle.setText("DELETE AND RECREATE DATABASE")
        self.btn_toggle.setStyleSheet(f"background-color: {P.DANGER}; color: white; font-weight: bold; padding: 10px; border-radius: 4px;")
        try:
            self.btn_toggle.clicked.disconnect()
        except:
            pass
        self.btn_toggle.clicked.connect(self._recreate_db)
        
    def _recreate_db(self):
        reply = QMessageBox.question(self, "Recreate Database", 
                                    "This will permanently delete your existing database and recreate it from scratch. Are you sure?",
                                    QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if reply == QMessageBox.Yes:
            from Addons.Czech_journals.utils import database
            try:
                database.reset_db()
                QMessageBox.information(self, "Success", "Database recreated successfully! Please click OK to continue.")
                
                self._db_error_state = False
                try:
                    self.btn_toggle.clicked.disconnect()
                except:
                    pass
                self.btn_toggle.clicked.connect(self.toggle_scraping)
                self.update_button_style(scraping=False)
                self.main.refresh_all_tabs()
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Failed to recreate database: {e}")

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and self.focusWidget() is self.btn_toggle:
            self.toggle_scraping()
        else:
            super().keyPressEvent(event)

    def save_startup_action(self):
        selected = self.get_selected_sources()
        if not selected:
            QMessageBox.warning(self, "Error", "Please select at least one source to save as startup action.")
            return
            
        limit_mode = getattr(self.main, "scraper_articles_limit_mode", 1)
        is_multi = getattr(self.main, "is_multi", True)
        num_threads = getattr(self.main, "num_threads", 4)
        self.main.startup_action = "scrape"
        self.main.startup_settings = {
            "sources": selected,
            "limit": self.spin_limit.value(),
            "limit_mode": limit_mode,
            "only_new_articles": getattr(self.main, "only_new_articles", False),
            "fill_from_db": getattr(self.main, "fill_from_db", False),
            "is_multi": is_multi,
            "num_threads": num_threads,
            "max_workers": num_threads if is_multi else 1,
        }
        self.main.log_activity("Saved Scraper startup action.")
        self.main.switch_to_startup_tab()

    def toggle_scraping(self):
        self.btn_toggle.setEnabled(False)
        if self.is_scraping:
            self.stop_scraping()
        else:
            self.start_scraping()

    def start_scraping(self):
        selected = self.get_selected_sources()
        if not selected:
            QMessageBox.warning(self, "Error", "Please select at least one source.")
            self.btn_toggle.setEnabled(True)
            return

        for item in self._iter_source_items():
            if item.checkState() == Qt.Checked:
                item.setIcon(self.create_dot_icon("gray"))

        self.is_scraping = True
        self.update_button_style(scraping=True)
        self.btn_toggle.setEnabled(True)
        self.main.should_stop = False
        limit_mode = getattr(self.main, "scraper_articles_limit_mode", 1)
        self.main.start_scraping(selected, self.spin_limit.value(), limit_mode=limit_mode)

    def stop_scraping(self):
        self.main.log_activity("Stopping requested...")
        self.btn_toggle.setText("Stopping...")
        self.btn_toggle.setEnabled(False)
        self.main.stop_scraping()

    def update_status(self, source_id, color):
        for item in self._iter_source_items():
            if item.data(Qt.UserRole)[1] == source_id:
                item.setIcon(self.create_dot_icon(color))
                break

    def on_finished(self, statuses=None):
        self.is_scraping = False
        self.update_button_style(scraping=False)
        self.btn_toggle.setEnabled(True)
        if statuses:
            for item in self._iter_source_items():
                domain = item.data(Qt.UserRole)[1]
                if domain in statuses:
                    item.setIcon(self.create_dot_icon(statuses[domain]))

    def _set_all_checked(self, checked):
        if self._updating:
            return
        self._updating = True
        state = Qt.Checked if checked else Qt.Unchecked
        for item in self._iter_source_items():
            item.setCheckState(state)
        self._updating = False
        self._sync_selected_sources()

    def _sync_selected_sources(self):
        selected = [
            it.data(Qt.UserRole)[1]
            for it in self._iter_source_items()
            if it.checkState() == Qt.Checked
        ]
        self.main.scraper_selected_sources = selected
        self._update_selected_count_label()

    def on_item_changed(self, item):
        if self._updating:
            return
        self._sync_selected_sources()

    def get_selected_sources(self):
        return [
            it.data(Qt.UserRole)
            for it in self._iter_source_items()
            if it.checkState() == Qt.Checked
        ]
