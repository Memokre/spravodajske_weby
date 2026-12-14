from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
    QPushButton, QTableWidget, QTableWidgetItem, QHeaderView
)
from AnyQt.QtCore import Qt, QThread, pyqtSignal
from Addons.Czech_journals.utils import database
from Orange.widgets import gui
from Addons.Czech_journals.widgets.common.style import style_button_info, P

class StatsWorker(QThread):
    sig_done = pyqtSignal(dict)
    sig_error = pyqtSignal(str)

    def run(self):
        try:
            stats = database.get_database_stats()
            self.sig_done.emit(stats)
        except Exception as e:
            self.sig_error.emit(str(e))

class NumericTableWidgetItem(QTableWidgetItem):
    def __init__(self, text, sort_key):
        super().__init__(text)
        self.sort_key = sort_key

    def __lt__(self, other):
        if hasattr(other, 'sort_key'):
            return self.sort_key < other.sort_key
        return super().__lt__(other)


class StatsTab(QWidget):
    def __init__(self, parent_tab, main_widget):
        super().__init__(parent_tab)
        self.main = main_widget
        self.worker = None
        self.loaded = False
        
        layout = QVBoxLayout()
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)
        self.setLayout(layout)

        box_summary = gui.widgetBox(self, "Database Overview")

        row1_layout = QHBoxLayout()
        self.lbl_articles_total = QLabel("Total Articles: 0")
        self.lbl_articles_total.setStyleSheet("font-size: 13px; font-weight: bold;")
        self.lbl_articles_cached = QLabel("Cached: 0 (0.0%)")
        self.lbl_articles_cached.setStyleSheet(f"font-size: 13px; font-weight: bold; color: {P.GREEN_700};")
        row1_layout.addWidget(self.lbl_articles_total)
        row1_layout.addWidget(self.lbl_articles_cached)
        box_summary.layout().addLayout(row1_layout)

        row2_layout = QHBoxLayout()
        self.lbl_words_total = QLabel("Total Words: 0")
        self.lbl_words_total.setStyleSheet("font-size: 13px; font-weight: bold;")
        self.lbl_models_total = QLabel("Model Cache Entries: 0")
        self.lbl_models_total.setStyleSheet(f"font-size: 13px; font-weight: bold; color: {P.INDIGO_800};")
        row2_layout.addWidget(self.lbl_words_total)
        row2_layout.addWidget(self.lbl_models_total)
        box_summary.layout().addLayout(row2_layout)

        layout.addWidget(box_summary)

        box_domains = gui.widgetBox(self, "Domain Breakdown")
        self.table_domains = QTableWidget()
        self.table_domains.setColumnCount(3)
        self.table_domains.setHorizontalHeaderLabels(["Domain", "Total Articles", "Lemmatized"])
        self.table_domains.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table_domains.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table_domains.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.table_domains.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table_domains.setSelectionBehavior(QTableWidget.SelectRows)
        self.table_domains.setSortingEnabled(True)
        box_domains.layout().addWidget(self.table_domains)
        layout.addWidget(box_domains)

        self.btn_refresh = QPushButton("REFRESH STATS")
        self.btn_refresh.setFixedHeight(36)
        style_button_info(self.btn_refresh, font_size=12)
        self.btn_refresh.clicked.connect(self.refresh_stats)
        layout.addWidget(self.btn_refresh)

    def stop_workers(self):
        if self.worker is not None and self.worker.isRunning():
            if not hasattr(self, "_dying_workers"):
                self._dying_workers = set()
            w = self.worker
            self._dying_workers.add(w)
            try:
                QThread.finished.__get__(w, QThread).connect(
                    lambda wk=w: (self._dying_workers.discard(wk), wk.deleteLater())
                )
            except Exception:
                pass
            w.quit()
        self.worker = None

    def refresh_stats(self):
        if self.worker is not None and self.worker.isRunning():
            return
        self.btn_refresh.setEnabled(False)
        self.btn_refresh.setText("CALCULATING STATS...")
        self.worker = StatsWorker()
        self.worker.sig_done.connect(self.on_stats_ready)
        self.worker.sig_error.connect(self.on_stats_error)
        self.worker.start()

    def on_stats_error(self, err_msg):
        self.btn_refresh.setEnabled(True)
        self.btn_refresh.setText("REFRESH STATS")
        self.main.log_activity(f"<b><font color='red'>Stats Error: {err_msg}</font></b>")

    def on_stats_ready(self, stats):
        self.loaded = True
        self.btn_refresh.setEnabled(True)
        self.btn_refresh.setText("REFRESH STATS")
        total_arts = stats.get("total_articles", 0)
        cached_arts = stats.get("cached_articles", 0)
        cached_words = stats.get("cached_words", 0)
        model_entries = stats.get("model_cache_entries", 0)

        pct = (cached_arts / total_arts * 100.0) if total_arts > 0 else 0.0

        self.lbl_articles_total.setText(f"Total Articles: {total_arts}")
        self.lbl_articles_cached.setText(f"Cached: {cached_arts} ({pct:.1f}%)")
        self.lbl_words_total.setText(f"Total Words: {cached_words}")
        self.lbl_models_total.setText(f"Model Cache: {model_entries}")

        breakdown = stats.get("domain_breakdown", [])
        self.table_domains.setSortingEnabled(False)
        self.table_domains.setRowCount(len(breakdown))
        for row_idx, item in enumerate(breakdown):
            dom_item = QTableWidgetItem(str(item.get("domain", "")))

            tot_val = item.get("total", 0)
            tot_item = NumericTableWidgetItem(f"{tot_val}", int(tot_val))
            tot_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)

            c_val = item.get("cached", 0)
            d_pct = (c_val / tot_val * 100.0) if tot_val > 0 else 0.0
            cach_item = NumericTableWidgetItem(f"{c_val} ({d_pct:.1f}%)", float(d_pct))
            cach_item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)

            self.table_domains.setItem(row_idx, 0, dom_item)
            self.table_domains.setItem(row_idx, 1, tot_item)
            self.table_domains.setItem(row_idx, 2, cach_item)
        self.table_domains.setSortingEnabled(True)
