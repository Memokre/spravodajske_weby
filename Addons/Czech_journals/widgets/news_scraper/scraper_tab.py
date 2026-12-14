from AnyQt.QtWidgets import (
    QWidget, QListWidget, QCheckBox, QListWidgetItem, QSpinBox, 
    QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QMessageBox
)
from AnyQt.QtGui import QIcon, QColor, QPixmap, QPainter, QFont
from AnyQt.QtCore import Qt, QSize
from Orange.widgets import gui
from Addons.Czech_journals.widgets.news_scraper import orchestrator as news_orchestrator
from Addons.Czech_journals.widgets.common.style import style_button_primary, style_button_danger, style_button_utility, P, hover_color

class ScraperTab(QWidget):
    def __init__(self, parent_tab, main_widget):
        super().__init__(parent_tab) 
        self.main = main_widget
        self.is_scraping = False
        self._updating = False
        
        self.main_layout = QVBoxLayout()
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        self.setLayout(self.main_layout)

        # Row 1: Source Selection
        box_source = gui.widgetBox(self)
        title_layout = QHBoxLayout()
        title_label = QLabel("<b>Select Sources</b>")
        title_layout.addWidget(title_label)
        
        # Legend Button
        self.btn_legend = QPushButton("?")
        self.btn_legend.setFixedSize(20, 20)
        self.btn_legend.setToolTip("Show Status Legend")
        self.btn_legend.setStyleSheet(f"""
            QPushButton {{
                background-color: {P.INFO};
                color: white;
                border-radius: 10px;
                font-weight: bold;
                border: none;
            }}
            QPushButton:hover {{
                background-color: {hover_color(P.INFO)};
            }}
        """)
        self.btn_legend.clicked.connect(self.show_legend)
        title_layout.addStretch()
        title_layout.addWidget(self.btn_legend)
        box_source.layout().addLayout(title_layout)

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
        box_source.layout().addLayout(sel_row)

        lists_layout = QHBoxLayout()
        lists_layout.setSpacing(6)
        self.source_list_left = QListWidget()
        self.source_list_right = QListWidget()
        self.source_list_left.itemChanged.connect(self.on_item_changed)
        self.source_list_right.itemChanged.connect(self.on_item_changed)
        lists_layout.addWidget(self.source_list_left)
        lists_layout.addWidget(self.source_list_right)

        self.refresh_sources()
        box_source.layout().addLayout(lists_layout)
        self.main_layout.addWidget(box_source)

        box_settings = gui.widgetBox(self, "Settings")

        chk_box = gui.hBox(box_settings)
        gui.checkBox(
            chk_box, self.main, "only_new_articles",
            label="NEW ARTICLES ONLY",
            tooltip="If activated, only articles not already in the database are scraped."
        )
        
        gui.checkBox(chk_box, self.main, "fill_from_db", 
                     label="Fill missing from DB",
                     tooltip="If the scraper finds fewer new articles than the limit, fill the rest with the newest articles from the DB.")
        
        gui.separator(box_settings, height=10)
        
        limit_box = gui.hBox(box_settings)
        gui.label(limit_box, self, "Article Limit:")
        self.spin_limit = gui.spin(limit_box, self.main, "scraper_article_limit", 1, 100000)
        self.spin_limit.setValue(self.main.scraper_article_limit)
        self.combo_articles_limit_mode = gui.comboBox(
            limit_box, self.main, "scraper_articles_limit_mode",
            items=["Total limit", "Per category limit"]
        )

        gui.separator(box_settings, height=8)
        parallel_box = gui.hBox(box_settings)
        gui.checkBox(
            parallel_box, self.main, "is_multi", "PARALLEL TABS",
            callback=self.toggle_parallel_tabs
        )
        self.spin_tabs = gui.spin(
            parallel_box, self.main, "num_threads", 1, 16, step=1,
            label="MAX TABS:"
        )
        self.spin_tabs.setEnabled(self.main.is_multi)

        self.main_layout.addWidget(box_settings)

        # Row 3: Control
        box_control = gui.widgetBox(self, "Control")
        control_layout = QHBoxLayout()
        
        self.btn_toggle = gui.button(None, self, "START SCRAPING", callback=self.toggle_scraping)
        self.btn_toggle.setFixedHeight(40)
        
        self.btn_save_startup = QPushButton("💾")
        self.btn_save_startup.setFixedSize(40, 40)
        self.btn_save_startup.setToolTip("Save these settings to run automatically when workflow opens")
        style_button_utility(self.btn_save_startup, font_size=18)
        self.btn_save_startup.clicked.connect(self.save_startup_action)
        
        control_layout.addWidget(self.btn_toggle, 1)
        control_layout.addWidget(self.btn_save_startup)
        
        box_control.layout().addLayout(control_layout)
        self.update_button_style(scraping=False)
        self.main_layout.addStretch()
        self.main_layout.addWidget(box_control)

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
