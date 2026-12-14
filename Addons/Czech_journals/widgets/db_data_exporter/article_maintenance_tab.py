import calendar
from AnyQt.QtCore import Qt, QDate
from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QMessageBox,
    QTableWidget, QTableWidgetItem, QHeaderView, QDateEdit, QStackedWidget,
    QComboBox, QSpinBox, QCheckBox
)
from Orange.widgets import gui

from Addons.Czech_journals.utils import database
from Addons.Czech_journals.widgets.db_data_exporter.toggle_dropdown import ToggleDropdown
from Addons.Czech_journals.widgets.db_data_exporter.workers import DbStatsWorker
from Addons.Czech_journals.widgets.news_scraper.db_helpers import get_dates_from_ui
from Addons.Czech_journals.widgets.news_scraper.stats_tab import (
    StatsWorker,
    NumericTableWidgetItem,
)
from Addons.Czech_journals.widgets.common.style import P, hover_color


class ArticleMaintenanceTab(QWidget):
    def __init__(self, parent_tab, main_widget):
        super().__init__(parent_tab)
        self.main = main_widget
        self.stats_worker = None
        self.dom_worker = None
        self.loaded = False

        layout = QVBoxLayout()
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)
        self.setLayout(layout)

        box_stats = gui.widgetBox(self, "Articles Overview")
        stats_top = QHBoxLayout()
        self.lbl_articles_total = QLabel("Total Articles: 0")
        self.lbl_articles_total.setStyleSheet("font-size: 13px; font-weight: bold;")
        self.lbl_articles_cached = QLabel("Cached: 0 (0.0%)")
        self.lbl_articles_cached.setStyleSheet(f"font-size: 13px; font-weight: bold; color: {P.GREEN_700};")
        self.btn_refresh = QPushButton("REFRESH")
        self.btn_refresh.setFixedHeight(28)
        self.btn_refresh.clicked.connect(self.refresh_all)
        stats_top.addWidget(self.lbl_articles_total)
        stats_top.addSpacing(16)
        stats_top.addWidget(self.lbl_articles_cached)
        stats_top.addStretch()
        stats_top.addWidget(self.btn_refresh)
        box_stats.layout().addLayout(stats_top)

        self.table_domains = QTableWidget()
        self.table_domains.setColumnCount(3)
        self.table_domains.setHorizontalHeaderLabels(["Domain", "Articles", "Cached"])
        self.table_domains.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table_domains.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table_domains.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.table_domains.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table_domains.setSelectionBehavior(QTableWidget.SelectRows)
        self.table_domains.setSortingEnabled(True)
        self.table_domains.setMinimumHeight(180)
        box_stats.layout().addWidget(self.table_domains)
        layout.addWidget(box_stats)

        box_del = gui.widgetBox(self, "Delete Articles")

        row_dom = QHBoxLayout()
        row_dom.addWidget(QLabel("Domain:"))
        self.combo_domain = ToggleDropdown(options=[], selected=[], parent=self)
        row_dom.addWidget(self.combo_domain, stretch=1)
        box_del.layout().addLayout(row_dom)

        self.chk_timeframe = QCheckBox("Timeframe Filter")
        self.chk_timeframe.setChecked(True)
        self.chk_timeframe.stateChanged.connect(self.on_timeframe_toggled)
        box_del.layout().addWidget(self.chk_timeframe)

        self.combo_mode = QComboBox()
        self.combo_mode.addItems(["All Data", "By Month", "Newer Than", "Older Than", "Custom Range", "Last X Days"])
        self.combo_mode.currentIndexChanged.connect(self.on_mode_changed)
        box_del.layout().addWidget(self.combo_mode)

        self.stack = QStackedWidget()
        box_del.layout().addWidget(self.stack)
        self.stack.addWidget(QWidget())

        p_month = QWidget()
        l_month = QHBoxLayout(p_month)
        self.spin_year = QSpinBox()
        self.spin_year.setRange(2020, 2030)
        self.spin_year.setValue(QDate.currentDate().year())
        self.spin_year.valueChanged.connect(self.refresh_domain_counts)
        self.combo_month = QComboBox()
        self.combo_month.addItems([calendar.month_name[i] for i in range(1, 13)])
        self.combo_month.setCurrentIndex(QDate.currentDate().month() - 1)
        self.combo_month.currentIndexChanged.connect(self.refresh_domain_counts)
        l_month.addWidget(QLabel("Year:"))
        l_month.addWidget(self.spin_year)
        l_month.addWidget(QLabel("Month:"))
        l_month.addWidget(self.combo_month)
        self.stack.addWidget(p_month)

        p_newer = QWidget()
        l_newer = QHBoxLayout(p_newer)
        self.date_newer = QDateEdit(calendarPopup=True)
        self.date_newer.setDate(QDate.currentDate().addDays(-30))
        self.date_newer.dateChanged.connect(self.refresh_domain_counts)
        l_newer.addWidget(QLabel("Articles from:"))
        l_newer.addWidget(self.date_newer)
        self.stack.addWidget(p_newer)

        p_older = QWidget()
        l_older = QHBoxLayout(p_older)
        self.date_older = QDateEdit(calendarPopup=True)
        self.date_older.setDate(QDate.currentDate())
        self.date_older.dateChanged.connect(self.refresh_domain_counts)
        l_older.addWidget(QLabel("Articles until:"))
        l_older.addWidget(self.date_older)
        self.stack.addWidget(p_older)

        p_range = QWidget()
        l_range = QHBoxLayout(p_range)
        self.date_from = QDateEdit(calendarPopup=True)
        self.date_from.setDate(QDate.currentDate().addDays(-7))
        self.date_to = QDateEdit(calendarPopup=True)
        self.date_to.setDate(QDate.currentDate())
        self.date_from.dateChanged.connect(self.refresh_domain_counts)
        self.date_to.dateChanged.connect(self.refresh_domain_counts)
        l_range.addWidget(QLabel("From:"))
        l_range.addWidget(self.date_from)
        l_range.addWidget(QLabel("To:"))
        l_range.addWidget(self.date_to)
        self.stack.addWidget(p_range)

        p_last = QWidget()
        l_last = QHBoxLayout(p_last)
        self.spin_last_days = QSpinBox()
        self.spin_last_days.setRange(1, 3650)
        self.spin_last_days.setValue(30)
        self.spin_last_days.valueChanged.connect(self.refresh_domain_counts)
        l_last.addWidget(QLabel("Last N Days:"))
        l_last.addWidget(self.spin_last_days)
        self.stack.addWidget(p_last)

        self.btn_delete = QPushButton("DELETE SELECTED")
        self.btn_delete.setFixedHeight(40)
        self.btn_delete.setStyleSheet(
            f"QPushButton {{ font-weight: bold; background-color: {P.DANGER}; color: white; border-radius: 4px; font-size: 13px; }} "
            f"QPushButton:hover {{ background-color: {hover_color(P.DANGER)}; }}"
        )
        self.btn_delete.clicked.connect(self.delete_selected_data)
        box_del.layout().addWidget(self.btn_delete)

        layout.addWidget(box_del)
        layout.addStretch()

    def stop_workers(self):
        for attr in ("stats_worker", "dom_worker"):
            w = getattr(self, attr, None)
            if w is not None and w.isRunning():
                w.terminate()
                w.wait(500)
            setattr(self, attr, None)

    def get_dates(self):
        if not self.chk_timeframe.isChecked():
            return None, None
        return get_dates_from_ui(
            self.combo_mode,
            self.spin_year,
            self.combo_month,
            self.date_newer,
            self.date_older,
            self.date_from,
            self.date_to,
            self.spin_last_days,
        )

    def on_timeframe_toggled(self):
        enabled = self.chk_timeframe.isChecked()
        self.combo_mode.setEnabled(enabled)
        self.stack.setEnabled(enabled)
        self.refresh_domain_counts()

    def on_mode_changed(self, idx):
        self.stack.setCurrentIndex(idx)
        self.refresh_domain_counts()

    def refresh_all(self):
        self.refresh_stats()
        self.refresh_domain_counts()

    def refresh_stats(self):
        if self.stats_worker is not None and self.stats_worker.isRunning():
            return
        self.btn_refresh.setEnabled(False)
        self.btn_refresh.setText("CALCULATING...")
        self.stats_worker = StatsWorker()
        self.stats_worker.sig_done.connect(self._on_stats_ready)
        self.stats_worker.start()

    def _on_stats_ready(self, stats):
        self.loaded = True
        self.btn_refresh.setEnabled(True)
        self.btn_refresh.setText("REFRESH")

        total_arts = stats.get("total_articles", 0)
        cached_arts = stats.get("cached_articles", 0)
        pct = (cached_arts / total_arts * 100.0) if total_arts > 0 else 0.0
        self.lbl_articles_total.setText(f"Total Articles: {total_arts:,}")
        self.lbl_articles_cached.setText(f"Cached: {cached_arts:,} ({pct:.1f}%)")

        breakdown = stats.get("domain_breakdown", [])
        self.table_domains.setSortingEnabled(False)
        self.table_domains.setRowCount(len(breakdown))
        for row_idx, item in enumerate(breakdown):
            dom_item = QTableWidgetItem(str(item.get("domain", "")))
            tot_val = item.get("total", 0)
            tot_item = NumericTableWidgetItem(f"{tot_val:,}", int(tot_val))
            tot_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            c_val = item.get("cached", 0)
            d_pct = (c_val / tot_val * 100.0) if tot_val > 0 else 0.0
            cach_item = NumericTableWidgetItem(f"{c_val:,} ({d_pct:.1f}%)", float(d_pct))
            cach_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.table_domains.setItem(row_idx, 0, dom_item)
            self.table_domains.setItem(row_idx, 1, tot_item)
            self.table_domains.setItem(row_idx, 2, cach_item)
        self.table_domains.setSortingEnabled(True)

    def refresh_domain_counts(self):
        if self.dom_worker is not None and self.dom_worker.isRunning():
            self.dom_worker.stop()
            self.dom_worker.wait(300)
        start, end = self.get_dates()
        self.dom_worker = DbStatsWorker(start, end)
        self.dom_worker.finished.connect(self._on_dom_counts_loaded)
        self.dom_worker.error.connect(self._on_dom_counts_error)
        self.dom_worker.start()

    def _on_dom_counts_error(self, err_msg):
        self.combo_domain.set_options([], [])
        self.btn_delete.setEnabled(False)
        self.main.log_activity(f"Domain stats error: {err_msg}")

    def _on_dom_counts_loaded(self, stats):
        domain_stats = stats.get("domains", []) if isinstance(stats, dict) else (stats or [])
        if not domain_stats:
            self.combo_domain.set_options([], [])
            self.btn_delete.setEnabled(False)
            return
        self.btn_delete.setEnabled(True)
        prev = set(self.combo_domain.get_selected())
        opts = [(s["domain"], f"{s['domain']} ({s['count']})") for s in domain_stats]
        selected = [d for d, _ in opts if d in prev] if prev else [d for d, _ in opts]
        if not selected:
            selected = [d for d, _ in opts]
        self.combo_domain.set_options(opts, selected)

    def delete_selected_data(self):
        selected_doms = self.combo_domain.get_selected()
        if not selected_doms:
            return
        confirm = QMessageBox.question(
            self,
            "Confirm Delete",
            "Are you sure you want to permanently delete articles for domains:\n\n"
            + "\n".join(selected_doms)
            + "\n\nThis action cannot be undone.",
            QMessageBox.Yes | QMessageBox.No,
        )
        if confirm == QMessageBox.Yes:
            from Addons.Czech_journals.widgets.db_data_exporter.workers import DbDeleteArticlesWorker
            start, end = self.get_dates()
            self._del_worker = DbDeleteArticlesWorker(selected_doms, start, end)
            self._del_worker.finished.connect(self._on_articles_deleted)
            self._del_worker.error.connect(lambda err: self.main.log_activity(f"Delete error: {err}"))
            self._del_worker.start()

    def _on_articles_deleted(self, deleted_doms):
        self.main.log_activity(f"Deleted articles for domains: {', '.join(deleted_doms)}")
        self.refresh_all()
        if hasattr(self.main, "export_tab"):
            self.main.export_tab.refresh_export_ui()
        if hasattr(self.main, "maintenance_tab"):
            self.main.maintenance_tab.refresh_all_async()
