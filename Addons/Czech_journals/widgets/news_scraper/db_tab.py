from datetime import datetime, timedelta
import calendar
from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
    QComboBox, QSpinBox, QDateEdit, QStackedWidget,
    QRadioButton, QButtonGroup, QScrollArea, QGridLayout, 
    QCheckBox, QPushButton
)
from AnyQt.QtCore import QDate, Qt, QThread, pyqtSignal, QTimer
import pandas as pd
from Addons.Czech_journals.utils import database
from Orange.widgets import gui
from Addons.Czech_journals.widgets.common.style import style_button_primary, style_button_utility, style_combo, HelpButton, P, hover_color

class NewsDbStatsWorker(QThread):
    finished = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, start, end):
        super().__init__()
        self.start_date = start
        self.end_date = end
        self.is_stopped = False

    def stop(self):
        self.is_stopped = True

    def run(self):
        try:
            counts = database.get_domain_counts_filtered(self.start_date, self.end_date)
            if not self.is_stopped:
                self.finished.emit(counts)
        except Exception as e:
            if not self.is_stopped:
                self.error.emit(str(e))


class NewsDbLoadWorker(QThread):
    finished = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, start, end, limit, sort_newest, domains, cache_filter, limit_mode):
        super().__init__()
        self.start_date = start
        self.end_date = end
        self.limit = limit
        self.sort_newest = sort_newest
        self.domains = domains
        self.cache_filter = cache_filter
        self.limit_mode = limit_mode
        self.is_stopped = False

    def stop(self):
        self.is_stopped = True

    def run(self):
        try:
            rows = database.fetch_articles_filtered(
                self.start_date,
                self.end_date,
                limit=self.limit,
                sort_newest=self.sort_newest,
                domains=self.domains,
                cache_filter=self.cache_filter,
                limit_mode=self.limit_mode,
            )
            if not self.is_stopped:
                self.finished.emit(rows)
        except Exception as e:
            if not self.is_stopped:
                self.error.emit(str(e))


class NewsDbDeleteWorker(QThread):
    finished = pyqtSignal(list)
    error = pyqtSignal(str)

    def __init__(self, domains, start, end):
        super().__init__()
        self.domains = domains
        self.start_date = start
        self.end_date = end
        self.is_stopped = False

    def stop(self):
        self.is_stopped = True

    def run(self):
        try:
            database.delete_articles_by_domain(self.domains, self.start_date, self.end_date)
            if not self.is_stopped:
                self.finished.emit(self.domains)
        except Exception as e:
            if not self.is_stopped:
                self.error.emit(str(e))


class DatabaseTab(QWidget):
    def __init__(self, parent_tab, main_widget):
        super().__init__()
        self.main = main_widget
        self._updating = False
        self.checkboxes = []
        self._stats_worker = None
        self._load_worker = None
        self._delete_worker = None
        
        layout = QVBoxLayout()
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)
        self.setLayout(layout)

        # --- SECTION 1: TIMEFRAME FILTER ---
        box_filter = gui.widgetBox(self, "Timeframe Filter")
        
        self.combo_mode = gui.comboBox(box_filter, self.main, "db_timeframe_mode", items=["All Data", "By Month", "Newer Than", "Older Than", "Custom Range", "Last X Days"], callback=self.on_mode_changed)
        style_combo(self.combo_mode)

        self.stack = QStackedWidget()
        box_filter.layout().addWidget(self.stack)
        self.stack.addWidget(QWidget()) # Index 0: All Data (Empty)

        # Index 1: By Month
        p_month = QWidget()
        l_month = QHBoxLayout(p_month)
        self.spin_year = gui.spin(None, self.main, "db_spin_year", 2020, 2030)
        self.spin_year.valueChanged.connect(self.refresh_ui)
        self.combo_month = gui.comboBox(None, self.main, "db_combo_month", items=[calendar.month_name[i] for i in range(1, 13)])
        self.combo_month.currentIndexChanged.connect(self.refresh_ui)
        l_month.addWidget(QLabel("Year:"))
        l_month.addWidget(self.spin_year)
        l_month.addWidget(QLabel("Month:"))
        l_month.addWidget(self.combo_month)
        self.stack.addWidget(p_month)

        # Index 2: Newer Than
        p_newer = QWidget()
        l_newer = QHBoxLayout(p_newer)
        self.date_newer = QDateEdit(calendarPopup=True)
        if self.main.db_date_newer:
            self.date_newer.setDate(QDate.fromString(self.main.db_date_newer, Qt.ISODate))
        else:
            self.date_newer.setDate(QDate.currentDate().addDays(-30))
        self.date_newer.dateChanged.connect(self.on_date_newer_changed)
        l_newer.addWidget(QLabel("Articles from:"))
        l_newer.addWidget(self.date_newer)
        self.stack.addWidget(p_newer)

        # Index 3: Older Than
        p_older = QWidget()
        l_older = QHBoxLayout(p_older)
        self.date_older = QDateEdit(calendarPopup=True)
        if self.main.db_date_older:
            self.date_older.setDate(QDate.fromString(self.main.db_date_older, Qt.ISODate))
        else:
            self.date_older.setDate(QDate.currentDate())
        self.date_older.dateChanged.connect(self.on_date_older_changed)
        l_older.addWidget(QLabel("Articles until:"))
        l_older.addWidget(self.date_older)
        self.stack.addWidget(p_older)

        # Index 4: Custom Range
        p_range = QWidget()
        l_range = QHBoxLayout(p_range)
        self.date_from = QDateEdit(calendarPopup=True)
        self.date_to = QDateEdit(calendarPopup=True)
        if self.main.db_date_from:
            self.date_from.setDate(QDate.fromString(self.main.db_date_from, Qt.ISODate))
        else:
            self.date_from.setDate(QDate.currentDate().addDays(-7))
            
        if self.main.db_date_to:
            self.date_to.setDate(QDate.fromString(self.main.db_date_to, Qt.ISODate))
        else:
            self.date_to.setDate(QDate.currentDate())
            
        self.date_from.dateChanged.connect(self.on_date_from_changed)
        self.date_to.dateChanged.connect(self.on_date_to_changed)
        l_range.addWidget(QLabel("From:"))
        l_range.addWidget(self.date_from)
        l_range.addWidget(QLabel("To:"))
        l_range.addWidget(self.date_to)
        self.stack.addWidget(p_range)
        p_last_days = QWidget()
        l_last_days = QHBoxLayout(p_last_days)
        self.spin_last_days = gui.spin(None, self.main, "db_last_n_days", 1, 3650)
        self.spin_last_days.valueChanged.connect(self.refresh_ui)
        l_last_days.addWidget(QLabel("Articles from last:"))
        l_last_days.addWidget(self.spin_last_days)
        l_last_days.addWidget(QLabel("days"))
        self.stack.addWidget(p_last_days)

        layout.addWidget(box_filter)

        # --- SECTION 2: DOMAINS SELECTION (2-COLUMN GRID) ---
        box_sources = gui.widgetBox(self, "Domains (Articles in DB)")
        
        # Select All / None row
        sel_row = QHBoxLayout()
        self.btn_all = QPushButton("Select All")
        self.btn_all.clicked.connect(self.select_all)
        self.btn_none = QPushButton("Select None")
        self.btn_none.clicked.connect(self.select_none)
        sel_row.addWidget(self.btn_all)
        sel_row.addWidget(self.btn_none)
        sel_row.addStretch()
        box_sources.layout().addLayout(sel_row)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setMinimumHeight(150)
        self.scroll_content = QWidget()
        self.grid_layout = QGridLayout(self.scroll_content)
        self.grid_layout.setAlignment(Qt.AlignTop)
        self.scroll.setWidget(self.scroll_content)
        box_sources.layout().addWidget(self.scroll)
        layout.addWidget(box_sources)

        # --- SECTION 3: EXPORT CONFIGURATION ---
        box_export = gui.widgetBox(self, "Export Configuration")
        row1 = QHBoxLayout()
        row1.setSpacing(6)
        row1.addWidget(QLabel("Limit:"))
        self.spin_limit = gui.spin(None, self.main, "db_limit", 1, 100000)
        row1.addWidget(self.spin_limit)
        self.combo_articles_limit_mode = gui.comboBox(
            None, self.main, "db_articles_limit_mode",
            items=["Total limit", "Per category limit"]
        )
        style_combo(self.combo_articles_limit_mode)
        row1.addWidget(self.combo_articles_limit_mode)
        row1.addSpacing(12)

        cache_pair = QHBoxLayout()
        cache_pair.setSpacing(4)
        cache_pair.addWidget(QLabel("Cache:"))
        self.combo_cache_filter = gui.comboBox(
            None, self.main, "db_cache_filter",
            items=["Cached Only", "Uncached Only", "All"]
        )
        style_combo(self.combo_cache_filter)
        cache_pair.addWidget(self.combo_cache_filter)
        row1.addLayout(cache_pair)

        row1.addSpacing(12)
        sort_pair = QHBoxLayout()
        sort_pair.setSpacing(4)
        sort_pair.addWidget(QLabel("Sort Order:"))
        rb_sort = gui.radioButtonsInBox(None, self.main, "db_sort_newest", btnLabels=["Oldest First", "Newest First"], orientation=Qt.Horizontal)
        sort_pair.addWidget(rb_sort)
        row1.addLayout(sort_pair)
        row1.addStretch()

        box_export.layout().addLayout(row1)
        layout.addWidget(box_export)
        layout.addStretch()

        btn_row = QHBoxLayout()

        self.btn_db_hint = HelpButton(
            "Use Database Insights for more detailed database exports and management options.",
            parent=self,
        )

        self.btn_load = gui.button(None, self, "EXPORT ARTICLES", callback=self.load_data)
        self.btn_load.setFixedHeight(40)
        style_button_primary(self.btn_load, font_size=12)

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

        btn_row.addWidget(self.btn_db_hint)
        btn_row.addWidget(self.btn_load, 4)
        btn_row.addWidget(self.btn_save_startup)
        btn_row.addWidget(self.btn_freeze)
        layout.addLayout(btn_row)

        self.loaded = False
        self.stack.setCurrentIndex(self.combo_mode.currentIndex())


    def on_date_newer_changed(self, date):
        self.main.db_date_newer = date.toString(Qt.ISODate)
        self.refresh_ui()

    def on_date_older_changed(self, date):
        self.main.db_date_older = date.toString(Qt.ISODate)
        self.refresh_ui()

    def on_date_from_changed(self, date):
        self.main.db_date_from = date.toString(Qt.ISODate)
        self.refresh_ui()

    def on_date_to_changed(self, date):
        self.main.db_date_to = date.toString(Qt.ISODate)
        self.refresh_ui()

    def on_mode_changed(self, index=None):
        if index is None:
            index = self.combo_mode.currentIndex()
        self.stack.setCurrentIndex(index)
        self.refresh_ui()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and self.focusWidget() is self.btn_load:
            self.load_data()
        else:
            super().keyPressEvent(event)

    def save_startup_action(self):
        selected_doms = self.get_selected_domains()
        if not selected_doms:
            from AnyQt.QtWidgets import QMessageBox
            QMessageBox.warning(self, "Error", "Please select at least one domain to save as startup action.")
            return
            
        start, end = self.get_dates()
        mode_idx = self.combo_mode.currentIndex()

        timeframe_desc = "All Data"
        if mode_idx == 1:
            timeframe_desc = f"Month: {self.combo_month.currentText()} {self.spin_year.value()}"
        elif mode_idx == 2:
            timeframe_desc = f"Newer than {self.date_newer.date().toString(Qt.ISODate)}"
        elif mode_idx == 3:
            timeframe_desc = f"Older than {self.date_older.date().toString(Qt.ISODate)}"
        elif mode_idx == 4:
            timeframe_desc = f"From {self.date_from.date().toString(Qt.ISODate)} to {self.date_to.date().toString(Qt.ISODate)}"
        elif mode_idx == 5:
            days = self.spin_last_days.value()
            timeframe_desc = f"Last {days} Days"

        all_domains = (len(selected_doms) == len(self.checkboxes)) and (len(self.checkboxes) > 0)

        limit_mode = getattr(self.main, "db_articles_limit_mode", 1)
        self.main.startup_action = "export"
        settings = {
            "start": start,
            "end": end,
            "timeframe_mode": mode_idx,
            "timeframe_desc": timeframe_desc,
            "limit": self.spin_limit.value(),
            "limit_mode": limit_mode,
            "sort_newest": bool(self.main.db_sort_newest),
            "cache_filter": getattr(self.main, "db_cache_filter", 2),
            "all_domains": all_domains,
            "domains": selected_doms
        }
        if mode_idx == 1:
            settings["month"] = self.combo_month.currentIndex() + 1
            settings["year"] = self.spin_year.value()
        elif mode_idx == 2:
            settings["date_newer"] = self.date_newer.date().toString(Qt.ISODate)
        elif mode_idx == 3:
            settings["date_older"] = self.date_older.date().toString(Qt.ISODate)
        elif mode_idx == 4:
            settings["date_from"] = self.date_from.date().toString(Qt.ISODate)
            settings["date_to"] = self.date_to.date().toString(Qt.ISODate)
        elif mode_idx == 5:
            settings["last_n_days"] = self.spin_last_days.value()

        self.main.startup_settings = settings
        self.main.log_activity("Saved Database Export startup action.")
        self.main.switch_to_startup_tab()

    def get_dates(self):
        mode = self.combo_mode.currentIndex()
        if mode == 1:
            y, m = self.spin_year.value(), self.combo_month.currentIndex() + 1
            return datetime(y, m, 1), datetime(y, m, calendar.monthrange(y, m)[1])
        elif mode == 2:
            d = self.date_newer.date()
            return datetime(d.year(), d.month(), d.day()), None
        elif mode == 3:
            d = self.date_older.date()
            return None, datetime(d.year(), d.month(), d.day(), 23, 59, 59)
        elif mode == 4:
            df, dt = self.date_from.date(), self.date_to.date()
            return datetime(df.year(), df.month(), df.day()), datetime(dt.year(), dt.month(), dt.day(), 23, 59, 59)
        elif mode == 5:
            now = datetime.now()
            days = self.spin_last_days.value()
            start_date = now - timedelta(days=days)
            return datetime(start_date.year, start_date.month, start_date.day), None
        return None, None

    def select_all(self):
        for cb in self.checkboxes:
            cb.setChecked(True)

    def select_none(self):
        for cb in self.checkboxes:
            cb.setChecked(False)

    def stop_workers(self):
        for attr in ("_stats_worker", "_load_worker", "_delete_worker"):
            w = getattr(self, attr, None)
            if w is not None and w.isRunning():
                w.stop()
                if not w.wait(500):
                    w.terminate()
                    w.wait()
            setattr(self, attr, None)

    def refresh_ui(self):
        if self._updating:
            return
        self._updating = True
        self.loaded = True
        if self._stats_worker is not None and self._stats_worker.isRunning():
            self._stats_worker.stop()
        start, end = self.get_dates()
        self._stats_worker = NewsDbStatsWorker(start, end)
        self._stats_worker.finished.connect(self._on_stats_loaded)
        self._stats_worker.error.connect(self._on_stats_error)
        self._stats_worker.start()

    def _on_stats_error(self, err):
        self._updating = False
        self.main.log_activity(f"Error loading database stats: {err}")

    def _on_stats_loaded(self, counts):
        try:
            while self.grid_layout.count():
                item = self.grid_layout.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()
            self.checkboxes = []

            if not counts:
                self.grid_layout.addWidget(QLabel("(No data found in DB for this period)"), 0, 0)
                self.btn_load.setEnabled(True)
                self.btn_load.setText("REFRESH DATABASE VIEW")
                self.btn_load.setStyleSheet(f"QPushButton {{ font-weight: bold; background-color: {P.ACCENT}; color: white; border-radius: 4px; }} QPushButton:hover {{ background-color: {hover_color(P.ACCENT)}; }}")
            else:
                self.btn_load.setEnabled(True)
                self.btn_load.setText("EXPORT ARTICLES")
                self.btn_load.setStyleSheet(f"QPushButton {{ font-weight: bold; background-color: {P.ACCENT}; color: white; border-radius: 4px; }} QPushButton:hover {{ background-color: {hover_color(P.ACCENT)}; }}")

                sorted_items = sorted(counts.items())
                for i, (dom, count) in enumerate(sorted_items):
                    cb = QCheckBox(f"{dom} ({count})")
                    is_checked = (not self.main.db_selected_domains) or (dom in self.main.db_selected_domains)
                    cb.setChecked(is_checked)
                    cb.setProperty("domain", dom)
                    cb.stateChanged.connect(self.on_checkbox_changed)
                    self.grid_layout.addWidget(cb, i // 2, i % 2)
                    self.checkboxes.append(cb)
        finally:
            self._updating = False

    def on_checkbox_changed(self):
        if self._updating:
            return
        selected = [cb.property("domain") for cb in self.checkboxes if cb.isChecked()]
        self.main.db_selected_domains = selected

    def get_selected_domains(self):
        return [cb.property("domain") for cb in self.checkboxes if cb.isChecked()]

    def load_data(self):
        start, end = self.get_dates()
        selected_doms = self.get_selected_domains()

        if not selected_doms:
            self.refresh_ui()
            return

        if self._load_worker is not None and self._load_worker.isRunning():
            self._load_worker.stop()
        limit_mode = getattr(self.main, "db_articles_limit_mode", 1)
        self.btn_load.setEnabled(False)
        self.btn_load.setText("EXPORTING ARTICLES...")
        self._load_worker = NewsDbLoadWorker(
            start,
            end,
            limit=self.spin_limit.value(),
            sort_newest=bool(self.main.db_sort_newest),
            domains=selected_doms,
            cache_filter=getattr(self.main, "db_cache_filter", 2),
            limit_mode=limit_mode,
        )
        self._load_worker.finished.connect(self._on_articles_loaded)
        self._load_worker.error.connect(self._on_articles_error)
        self._load_worker.start()

    def _on_articles_loaded(self, rows):
        self.btn_load.setEnabled(True)
        if rows:
            for r in rows:
                r['source'] = r.get('domain', r.get('source'))
            self.main.log_activity(f"Exported {len(rows)} articles from DB.")
            self.main.process_output(pd.DataFrame(rows))
            self.btn_load.setText("ARTICLES EXPORTED!")
            QTimer.singleShot(2000, lambda: self.btn_load.setText("EXPORT ARTICLES"))
        else:
            self.btn_load.setText("EXPORT ARTICLES")
            self.main.log_activity("No articles matched the filter criteria.")

    def _on_articles_error(self, err):
        self.btn_load.setEnabled(True)
        self.btn_load.setText("EXPORT ARTICLES")
        self.main.log_activity(f"Database export error: {err}")

    def delete_data(self):
        selected_doms = self.get_selected_domains()
        if not selected_doms:
            return

        from AnyQt.QtWidgets import QMessageBox
        confirm = QMessageBox.question(
            self, "Confirm Delete",
            "Are you sure you want to delete articles for the following domains?\n\n" + "\n".join(selected_doms),
            QMessageBox.Yes | QMessageBox.No,
        )

        if confirm == QMessageBox.Yes:
            if self._delete_worker is not None and self._delete_worker.isRunning():
                return
            start, end = self.get_dates()
            self._delete_worker = NewsDbDeleteWorker(selected_doms, start, end)
            self._delete_worker.finished.connect(self._on_delete_finished)
            self._delete_worker.error.connect(lambda err: self.main.log_activity(f"Delete error: {err}"))
            self._delete_worker.start()

    def _on_delete_finished(self, deleted_doms):
        self.main.log_activity(f"Deleted articles for domains: {', '.join(deleted_doms)}")
        self.refresh_ui()
