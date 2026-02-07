from datetime import datetime
import calendar
from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
    QComboBox, QSpinBox, QDateEdit, QStackedWidget,
    QListWidget, QListWidgetItem, QRadioButton, QButtonGroup
)
from AnyQt.QtCore import QDate, Qt
import pandas as pd
from Addons.Czech_journals import database
from Orange.widgets import gui

class DatabaseTab(QWidget):
    def __init__(self, parent_tab, main_widget):
        super().__init__()
        self.main = main_widget
        self._updating = False
        
        layout = QVBoxLayout()
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)
        self.setLayout(layout)

        # --- SECTION 1: TIMEFRAME FILTER ---
        box_filter = gui.widgetBox(self, "Timeframe Filter")
        self.combo_mode = QComboBox()
        self.combo_mode.addItems(["All Data", "By Month", "Newer Than", "Older Than", "Custom Range"])
        self.combo_mode.setCurrentIndex(self.main.db_filter_mode)
        self.combo_mode.currentIndexChanged.connect(self.on_mode_changed)
        box_filter.layout().addWidget(self.combo_mode)

        self.stack = QStackedWidget()
        box_filter.layout().addWidget(self.stack)
        self.stack.addWidget(QWidget()) # Index 0: All Data (Empty)

        # Index 1: By Month
        p_month = QWidget()
        l_month = QHBoxLayout(p_month)
        self.spin_year = QSpinBox()
        self.spin_year.setRange(2020, 2030)
        self.spin_year.setValue(datetime.now().year)
        self.spin_year.valueChanged.connect(self.refresh_ui)
        self.combo_month = QComboBox()
        self.combo_month.addItems([calendar.month_name[i] for i in range(1, 13)])
        self.combo_month.setCurrentIndex(datetime.now().month - 1)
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
        self.date_newer.setDate(QDate.currentDate().addDays(-30))
        self.date_newer.dateChanged.connect(self.refresh_ui)
        l_newer.addWidget(QLabel("Articles from:"))
        l_newer.addWidget(self.date_newer)
        self.stack.addWidget(p_newer)

        # Index 3: Older Than
        p_older = QWidget()
        l_older = QHBoxLayout(p_older)
        self.date_older = QDateEdit(calendarPopup=True)
        self.date_older.setDate(QDate.currentDate())
        self.date_older.dateChanged.connect(self.refresh_ui)
        l_older.addWidget(QLabel("Articles until:"))
        l_older.addWidget(self.date_older)
        self.stack.addWidget(p_older)

        # Index 4: Custom Range
        p_range = QWidget()
        l_range = QHBoxLayout(p_range)
        self.date_from = QDateEdit(calendarPopup=True)
        self.date_to = QDateEdit(calendarPopup=True)
        self.date_from.setDate(QDate.currentDate().addDays(-7))
        self.date_to.setDate(QDate.currentDate())
        self.date_from.dateChanged.connect(self.refresh_ui)
        self.date_to.dateChanged.connect(self.refresh_ui)
        l_range.addWidget(QLabel("From:"))
        l_range.addWidget(self.date_from)
        l_range.addWidget(QLabel("To:"))
        l_range.addWidget(self.date_to)
        self.stack.addWidget(p_range)

        layout.addWidget(box_filter)

        # --- SECTION 2: SOURCES & COUNTS ---
        box_sources = gui.widgetBox(self, "Available Sources (Articles in DB)")
        self.list_sources = QListWidget()
        box_sources.layout().addWidget(self.list_sources)
        layout.addWidget(box_sources)

        # --- SECTION 3: EXPORT CONFIGURATION ---
        box_export = gui.widgetBox(self, "Export Configuration")
        row1 = QHBoxLayout()
        row1.addWidget(QLabel("Limit per Source:"))
        self.spin_limit = QSpinBox()
        self.spin_limit.setRange(1, 10000)
        self.spin_limit.setValue(self.main.db_export_limit)
        row1.addWidget(self.spin_limit)
        
        self.rb_newest = QRadioButton("Newest First")
        self.rb_oldest = QRadioButton("Oldest First")
        if self.main.db_sort_newest: self.rb_newest.setChecked(True)
        else: self.rb_oldest.setChecked(True)
        row1.addWidget(self.rb_newest)
        row1.addWidget(self.rb_oldest)
        box_export.layout().addLayout(row1)

        # The button is always connected to load_data
        self.btn_load = gui.button(box_export, self, "EXPORT ARTICLES", callback=self.load_data)
        self.btn_load.setFixedHeight(40)
        self.btn_load.setStyleSheet("font-weight: bold; background-color: #4CAF50; color: white; border-radius: 4px;")
        layout.addWidget(box_export)

        self.on_mode_changed(self.main.db_filter_mode)

    def on_mode_changed(self, index):
        self.main.db_filter_mode = index
        self.stack.setCurrentIndex(index)
        self.refresh_ui()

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
        return None, None

    def refresh_ui(self):
        """Reactive update of article counts in the source list."""
        if self._updating: return
        self._updating = True
        
        start, end = self.get_dates()
        counts = database.get_source_counts_filtered(start, end)
        
        self.list_sources.clear()
        
        if not counts:
            self.list_sources.addItem("(No data found for this period)")
            # Fix: Keep button enabled so it can serve as a Refresh button
            self.btn_load.setEnabled(True) 
            self.btn_load.setText("REFRESH DATABASE VIEW")
            self.btn_load.setStyleSheet("""
                font-weight: bold; 
                background-color: #FF9800; 
                color: white; 
                border-radius: 4px;
            """)
        else:
            self.btn_load.setEnabled(True)
            self.btn_load.setText("EXPORT ARTICLES")
            self.btn_load.setStyleSheet("""
                font-weight: bold; 
                background-color: #4CAF50; 
                color: white; 
                border-radius: 4px;
            """)
            for src, count in counts.items():
                it = QListWidgetItem(f"{src} ({count})")
                it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                it.setCheckState(Qt.Checked)
                it.setData(Qt.UserRole, src)
                self.list_sources.addItem(it)
        
        self._updating = False

    def load_data(self):
        start, end = self.get_dates()
        selected_srcs = [self.list_sources.item(i).data(Qt.UserRole) 
                        for i in range(self.list_sources.count()) 
                        if self.list_sources.item(i).checkState() == Qt.Checked]
        
        # If no items exist to export, this button click acts as a Refresh
        if not selected_srcs: 
            self.main.log("Refreshing database counts...")
            self.refresh_ui()
            return

        self.main.db_export_limit = self.spin_limit.value()
        self.main.db_sort_newest = self.rb_newest.isChecked()

        rows = database.fetch_articles_filtered(
            start, end, selected_srcs, 
            limit=self.main.db_export_limit, 
            sort_newest=self.main.db_sort_newest
        )
        
        if rows:
            self.main.log(f"Exported {len(rows)} articles from DB.")
            self.main.process_output(pd.DataFrame(rows))