from datetime import datetime, timedelta
from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
    QComboBox, QSpinBox, QDateEdit, QStackedWidget,
    QListWidget, QListWidgetItem, QPushButton, QFrame,
    QCheckBox
)
from AnyQt.QtCore import QDate, Qt, QTimer
import pandas as pd

from Addons.Czech_journals import database

class DatabaseTab(QWidget):
    def __init__(self, parent_tab, main_widget):
        super().__init__()
        self.main = main_widget
        
        layout = QVBoxLayout()
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(15)
        self.setLayout(layout)

        top_row = QHBoxLayout()
        layout.addLayout(top_row)

        # === LEFT COLUMN: FILTERS ===
        left_col = QVBoxLayout()
        top_row.addLayout(left_col, stretch=1)

        self.lbl_stats = QLabel("Checking DB...")
        self.lbl_stats.setStyleSheet("color: #666; font-size: 10px;")
        left_col.addWidget(self.lbl_stats)

        left_col.addWidget(QLabel("<b>Select Period:</b>"))
        self.combo_time = QComboBox()
        self.combo_time.addItems([
            "Today", "Yesterday", "This Week", "This Month", 
            "Last 7 Days", "Last 30 Days", 
            "Custom Age (Days)", "Custom Date Range"
        ])
        self.combo_time.currentIndexChanged.connect(self.on_ui_changed)
        left_col.addWidget(self.combo_time)

        self.stack = QStackedWidget()
        left_col.addWidget(self.stack)
        self.stack.addWidget(QWidget()) # Page 0: Empty

        # Page 1: Custom Age
        p_age = QWidget()
        l_age = QVBoxLayout(p_age)
        l_age.setContentsMargins(0,5,0,0)
        l_age.addWidget(QLabel("Include last X days:"))
        self.spin_age = QSpinBox()
        self.spin_age.setRange(1, 3650)
        self.spin_age.setValue(3)
        self.spin_age.valueChanged.connect(self.on_ui_changed)
        l_age.addWidget(self.spin_age)
        l_age.addStretch()
        self.stack.addWidget(p_age)

        # Page 2: Date Range
        p_range = QWidget()
        l_range = QVBoxLayout(p_range)
        l_range.setContentsMargins(0,5,0,0)
        l_range.addWidget(QLabel("From:"))
        self.date_from = QDateEdit()
        self.date_from.setCalendarPopup(True)
        self.date_from.setDate(QDate.currentDate().addDays(-7))
        self.date_from.dateChanged.connect(self.on_ui_changed)
        l_range.addWidget(self.date_from)
        l_range.addWidget(QLabel("To:"))
        self.date_to = QDateEdit()
        self.date_to.setCalendarPopup(True)
        self.date_to.setDate(QDate.currentDate())
        self.date_to.dateChanged.connect(self.on_ui_changed)
        l_range.addWidget(self.date_to)
        l_range.addStretch()
        self.stack.addWidget(p_range)

        # --- LIMIT CHECKBOX (For DB Return) ---
        limit_box = QHBoxLayout()
        limit_box.setContentsMargins(0, 5, 0, 0)
        
        self.chk_db_limit = QCheckBox("Limit per source:")
        self.chk_db_limit.setChecked(False) # Default: Return All (Unchecked)
        self.chk_db_limit.toggled.connect(self.on_db_limit_toggled)
        
        self.spin_db_limit = QSpinBox()
        self.spin_db_limit.setRange(1, 100000)
        self.spin_db_limit.setValue(100)
        self.spin_db_limit.setEnabled(False) 
        
        limit_box.addWidget(self.chk_db_limit)
        limit_box.addWidget(self.spin_db_limit)
        left_col.addLayout(limit_box)
        
        left_col.addStretch()

        # === RIGHT COLUMN: SOURCES ===
        right_col = QVBoxLayout()
        top_row.addLayout(right_col, stretch=1)

        head_src = QHBoxLayout()
        head_src.addWidget(QLabel("<b>Sources:</b>"))
        btn_refresh = QPushButton("↻")
        btn_refresh.setFixedSize(24, 24)
        btn_refresh.setToolTip("Refresh DB Sources")
        btn_refresh.clicked.connect(self.refresh_sources)
        head_src.addWidget(btn_refresh)
        right_col.addLayout(head_src)

        self.list_sources = QListWidget()
        self.list_sources.itemChanged.connect(self.on_ui_changed)
        right_col.addWidget(self.list_sources)

        # --- SEPARATOR ---
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setFrameShadow(QFrame.Sunken)
        layout.addWidget(line)

        # --- LOAD BUTTON ---
        self.btn_load = QPushButton("CALCULATING...")
        self.btn_load.setFixedHeight(45)
        self.btn_load.setStyleSheet("font-weight: bold; font-size: 13px; background-color: #e0e0e0;")
        self.btn_load.clicked.connect(self.load_data)
        layout.addWidget(self.btn_load)

        self.refresh_sources()
        self.update_stats()
        self.on_ui_changed()

    def on_db_limit_toggled(self, checked):
        self.spin_db_limit.setEnabled(checked)

    def update_stats(self):
        min_d, max_d = database.get_data_range()
        if min_d and max_d:
            try:
                self.lbl_stats.setText(f"DB Range: {min_d[:10]} - {max_d[:10]}")
            except: pass
        else:
            self.lbl_stats.setText("DB Empty")

    def refresh_sources(self):
        self.list_sources.blockSignals(True)
        self.list_sources.clear()
        srcs = database.get_unique_sources()
        if not srcs:
            self.list_sources.addItem("(No Data)")
            self.list_sources.setEnabled(False)
        else:
            self.list_sources.setEnabled(True)
            for s in srcs:
                it = QListWidgetItem(s)
                it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                it.setCheckState(Qt.Checked)
                self.list_sources.addItem(it)
        self.list_sources.blockSignals(False)
        self.on_ui_changed()

    def get_date_range(self):
        mode = self.combo_time.currentText()
        now = datetime.now()
        end = now.replace(hour=23, minute=59, second=59)
        start = now.replace(hour=0, minute=0, second=0)

        if mode == "Yesterday":
            start = start - timedelta(days=1)
            end = end - timedelta(days=1)
        elif "Week" in mode:
            start = start - timedelta(days=now.weekday())
        elif "This Month" in mode:
            start = now.replace(day=1, hour=0, minute=0, second=0)
        elif "Last 7" in mode:
            start = start - timedelta(days=7)
        elif "Last 30" in mode:
            start = start - timedelta(days=30)
        elif "Custom Age" in mode:
            start = start - timedelta(days=self.spin_age.value())
        elif "Custom Date" in mode:
            d1 = self.date_from.date()
            d2 = self.date_to.date()
            start = datetime(d1.year(), d1.month(), d1.day())
            end = datetime(d2.year(), d2.month(), d2.day(), 23, 59, 59)
        return start, end

    def get_selected_sources(self):
        res = []
        for i in range(self.list_sources.count()):
            it = self.list_sources.item(i)
            if it.checkState() == Qt.Checked:
                res.append(it.text())
        return res

    def on_ui_changed(self):
        txt = self.combo_time.currentText()
        if "Age" in txt: self.stack.setCurrentIndex(1)
        elif "Date Range" in txt: self.stack.setCurrentIndex(2)
        else: self.stack.setCurrentIndex(0)
        QTimer.singleShot(100, self._update_count)

    def _update_count(self):
        srcs = self.get_selected_sources()
        s, e = self.get_date_range()
        count = database.count_articles_filtered(s, e, srcs)
        
        # Always set text to EXPORT ARTICLES, but change color based on availability
        self.btn_load.setText("EXPORT ARTICLES")
        
        if count == 0:
            # Yellow/Orange for empty/warning state
            self.btn_load.setStyleSheet("font-weight: bold; background-color: #ffecb3; color: #bf360c;")
        else:
            # Green for ready state
            self.btn_load.setStyleSheet("font-weight: bold; background-color: #c8e6c9; color: #1b5e20;")

    def load_data(self):
        s, e = self.get_date_range()
        srcs = self.get_selected_sources()
        
        # Check if limit is enabled
        limit = None
        if self.chk_db_limit.isChecked():
            limit = self.spin_db_limit.value()
            self.main.log(f"Exporting (Limit {limit}/source) {s.date()} -> {e.date()} ({len(srcs)} sources)")
        else:
            self.main.log(f"Exporting (All) {s.date()} -> {e.date()} ({len(srcs)} sources)")
            
        rows = database.fetch_articles_filtered(s, e, srcs, limit=limit)
        
        if rows:
            df = pd.DataFrame(rows)
            self.main.process_output(df)
        else:
            self.main.log("Query returned 0 rows.")
            self.main.process_output(None)