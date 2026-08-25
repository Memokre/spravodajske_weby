from datetime import datetime
import calendar
from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
    QComboBox, QSpinBox, QDateEdit, QStackedWidget,
    QRadioButton, QButtonGroup, QScrollArea, QGridLayout, 
    QCheckBox, QPushButton
)
from AnyQt.QtCore import QDate, Qt
import pandas as pd
from Addons.Czech_journals.utils import database
from Orange.widgets import gui

class DatabaseTab(QWidget):
    def __init__(self, parent_tab, main_widget):
        super().__init__()
        self.main = main_widget
        self._updating = False
        self.checkboxes = []
        
        layout = QVBoxLayout()
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)
        self.setLayout(layout)

        # --- SECTION 1: TIMEFRAME FILTER ---
        box_filter = gui.widgetBox(self, "Timeframe Filter")
        
        self.combo_mode = QComboBox()
        self.combo_mode.addItems(["All Data", "By Month", "Newer Than", "Older Than", "Custom Range"])
        self.combo_mode.setCurrentIndex(0)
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
        row1.addWidget(QLabel("Limit per Domain:"))
        self.spin_limit = QSpinBox()
        self.spin_limit.setRange(1, 10000)
        self.spin_limit.setValue(10)
        row1.addWidget(self.spin_limit)
        
        self.rb_newest = QRadioButton("Newest First")
        self.rb_oldest = QRadioButton("Oldest First")
        self.rb_newest.setChecked(True)
        row1.addWidget(self.rb_newest)
        row1.addWidget(self.rb_oldest)
        box_export.layout().addLayout(row1)

        # Action Buttons Row
        btn_row = QHBoxLayout()
        self.btn_delete = gui.button(None, self, "DELETE SELECTED", callback=self.delete_data)
        self.btn_delete.setFixedHeight(40)
        self.btn_delete.setStyleSheet("QPushButton { font-weight: bold; background-color: #f44336; color: white; border-radius: 4px; } QPushButton:hover { background-color: #d32f2f; }")
        
        self.btn_load = gui.button(None, self, "EXPORT ARTICLES", callback=self.load_data)
        self.btn_load.setFixedHeight(40)
        self.btn_load.setStyleSheet("QPushButton { font-weight: bold; background-color: #FF9800; color: white; border-radius: 4px; } QPushButton:hover { background-color: #4CAF50; }")
        
        self.btn_save_startup = QPushButton("💾")
        self.btn_save_startup.setFixedSize(40, 40)
        self.btn_save_startup.setToolTip("Save these settings to run automatically when workflow opens")
        self.btn_save_startup.setStyleSheet("background-color: #607D8B; color: white; border-radius: 4px; font-size: 18px;")
        self.btn_save_startup.clicked.connect(self.save_startup_action)
        
        btn_row.addWidget(self.btn_delete, 1)
        btn_row.addWidget(self.btn_load, 4)
        btn_row.addWidget(self.btn_save_startup)
        box_export.layout().addLayout(btn_row)

        layout.addWidget(box_export)

        self.on_mode_changed(0)

    def on_mode_changed(self, index):
        self.stack.setCurrentIndex(index)
        self.refresh_ui()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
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
        self.main.startup_action = "export"
        self.main.startup_settings = {
            "start": start,
            "end": end,
            "limit": self.spin_limit.value(),
            "sort_newest": self.rb_newest.isChecked(),
            "domains": selected_doms
        }
        self.main.log("Saved Database Export startup action.")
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
        return None, None

    def select_all(self):
        for cb in self.checkboxes:
            cb.setChecked(True)

    def select_none(self):
        for cb in self.checkboxes:
            cb.setChecked(False)

    def refresh_ui(self):
        if self._updating: return
        self._updating = True
        
        start, end = self.get_dates()
        counts = database.get_domain_counts_filtered(start, end)
        
        # Clear existing grid
        while self.grid_layout.count():
            item = self.grid_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.checkboxes = []
        
        if not counts:
            self.grid_layout.addWidget(QLabel("(No data found in DB for this period)"), 0, 0)
            self.btn_load.setEnabled(True) 
            self.btn_load.setText("REFRESH DATABASE VIEW")
            self.btn_load.setStyleSheet("QPushButton { font-weight: bold; background-color: #FF9800; color: white; border-radius: 4px; } QPushButton:hover { background-color: #4CAF50; }")
            self.btn_delete.setEnabled(False)
        else:
            self.btn_load.setEnabled(True)
            self.btn_load.setText("EXPORT ARTICLES")
            self.btn_load.setStyleSheet("QPushButton { font-weight: bold; background-color: #FF9800; color: white; border-radius: 4px; } QPushButton:hover { background-color: #4CAF50; }")
            self.btn_delete.setEnabled(True)
            
            sorted_items = sorted(counts.items())
            for i, (dom, count) in enumerate(sorted_items):
                cb = QCheckBox(f"{dom} ({count})")
                cb.setChecked(True)
                cb.setProperty("domain", dom)
                self.grid_layout.addWidget(cb, i // 2, i % 2)
                self.checkboxes.append(cb)
        
        self._updating = False

    def get_selected_domains(self):
        return [cb.property("domain") for cb in self.checkboxes if cb.isChecked()]

    def load_data(self):
        start, end = self.get_dates()
        selected_doms = self.get_selected_domains()
        
        if not selected_doms: 
            self.refresh_ui()
            return

        rows = database.fetch_articles_filtered(
            start, end, 
            limit=self.spin_limit.value(), 
            sort_newest=self.rb_newest.isChecked(),
            domains=selected_doms
        )
        
        if rows:
            # Override 'source' column with 'domain' column for the export
            for r in rows:
                r['source'] = r.get('domain', r.get('source'))
                
            self.main.log(f"Exported {len(rows)} articles from DB.")
            self.main.process_output(pd.DataFrame(rows))
            
            from AnyQt.QtCore import QTimer
            self.btn_load.setText("ARTICLES EXPORTED!")
            QTimer.singleShot(2000, lambda: self.btn_load.setText("EXPORT ARTICLES"))

    def delete_data(self):
        selected_doms = self.get_selected_domains()
        if not selected_doms:
            return

        from AnyQt.QtWidgets import QMessageBox
        confirm = QMessageBox.question(
            self, "Confirm Delete", 
            f"Are you sure you want to delete articles for the following domains?\n\n" + "\n".join(selected_doms),
            QMessageBox.Yes | QMessageBox.No
        )
        
        if confirm == QMessageBox.Yes:
            start, end = self.get_dates()
            database.delete_articles_by_domain(selected_doms, start, end)
            self.main.log(f"Deleted articles for domains: {', '.join(selected_doms)}")
            self.refresh_ui()