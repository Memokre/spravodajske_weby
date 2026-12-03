import calendar
import pandas as pd
from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QDateEdit, QStackedWidget, QScrollArea, QGridLayout,
    QCheckBox, QPushButton, QMessageBox
)
from AnyQt.QtCore import QDate, Qt, QTimer
from Orange.widgets import gui
from Orange.data.pandas_compat import table_from_frame
from Addons.Czech_journals.utils import database
from Addons.Czech_journals.widgets.news_scraper.db_helpers import get_dates_from_ui, build_startup_export_dict
from Addons.Czech_journals.widgets.db_data_exporter.toggle_dropdown import ToggleDropdown
from Addons.Czech_journals.widgets.db_data_exporter.workers import (
    DbExportArticlesWorker,
    DbExportStanzaWorker,
    DbExportModelWorker,
    DbStatsWorker
)


class ExportTab(QWidget):
    def __init__(self, parent_tab, main_widget):
        super().__init__(parent_tab)
        self.main = main_widget
        self._updating = False
        self.worker = None

        layout = QVBoxLayout()
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)
        self.setLayout(layout)

        box_table_sel = gui.widgetBox(self, "Database Table Selection")
        self.combo_table = gui.comboBox(
            box_table_sel, self.main, "db_selected_table",
            items=["Articles (articles)", "Stanza Lemma Cache (stanza_cache)", "Model Predictions Cache (model_cache)"],
            callback=self.on_table_changed
        )

        self.table_stack = QStackedWidget()
        layout.addWidget(self.table_stack)

        p_articles = QWidget()
        l_articles = QVBoxLayout(p_articles)
        l_articles.setContentsMargins(0, 0, 0, 0)
        l_articles.setSpacing(10)

        box_articles_filter = gui.widgetBox(p_articles, "Articles Filter & Output Options")

        a_row1 = QHBoxLayout()
        a_row1.addWidget(QLabel("Limit:"))
        self.spin_limit = gui.spin(None, self.main, "db_limit", 1, 100000)
        a_row1.addWidget(self.spin_limit)
        self.combo_articles_limit_mode = gui.comboBox(
            None, self.main, "db_articles_limit_mode",
            items=["Total limit", "Per category limit"]
        )
        a_row1.addWidget(self.combo_articles_limit_mode)
        a_row1.addSpacing(15)
        a_row1.addWidget(QLabel("Domain:"))
        self.combo_domain = ToggleDropdown(
            options=[],
            selected=getattr(self.main, "db_selected_domains", []),
            parent=self
        )
        self.combo_domain.changed.connect(self.on_domain_changed)
        a_row1.addWidget(self.combo_domain)
        box_articles_filter.layout().addLayout(a_row1)

        box_filter = gui.widgetBox(box_articles_filter, "Timeframe Filter")
        self.combo_mode = gui.comboBox(
            box_filter, self.main, "db_timeframe_mode",
            items=["All Data", "By Month", "Newer Than", "Older Than", "Custom Range", "Last X Days"],
            callback=self.on_mode_changed
        )

        self.stack = QStackedWidget()
        box_filter.layout().addWidget(self.stack)
        self.stack.addWidget(QWidget())

        p_month = QWidget()
        l_month = QHBoxLayout(p_month)
        self.spin_year = gui.spin(None, self.main, "db_spin_year", 2020, 2030)
        self.spin_year.valueChanged.connect(self.refresh_export_ui)
        self.combo_month = gui.comboBox(None, self.main, "db_combo_month", items=[calendar.month_name[i] for i in range(1, 13)])
        self.combo_month.currentIndexChanged.connect(self.refresh_export_ui)
        l_month.addWidget(QLabel("Year:"))
        l_month.addWidget(self.spin_year)
        l_month.addWidget(QLabel("Month:"))
        l_month.addWidget(self.combo_month)
        self.stack.addWidget(p_month)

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
        self.spin_last_days.valueChanged.connect(self.refresh_export_ui)
        l_last_days.addWidget(QLabel("Last N Days:"))
        l_last_days.addWidget(self.spin_last_days)
        self.stack.addWidget(p_last_days)

        a_row2 = QHBoxLayout()
        a_row2.addWidget(QLabel("Sort Order:"))
        self.combo_sort = gui.comboBox(
            None, self.main, "db_sort_newest",
            items=["Newest First", "Oldest First"],
            sendSelectedValue=False
        )
        a_row2.addWidget(self.combo_sort)
        a_row2.addSpacing(15)
        a_row2.addWidget(QLabel("Cache Filter:"))
        self.combo_cache = gui.comboBox(
            None, self.main, "db_cache_filter",
            items=["Cached", "Uncached", "All"],
            callback=self.refresh_export_ui
        )
        a_row2.addWidget(self.combo_cache)
        box_articles_filter.layout().addLayout(a_row2)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        self.btn_delete = gui.button(None, self, "DELETE SELECTED", callback=self.delete_selected_data)
        self.btn_delete.setFixedHeight(44)
        self.btn_delete.setStyleSheet("QPushButton { font-weight: bold; background-color: #f44336; color: white; border-radius: 4px; font-size: 13px; padding: 0 12px; } QPushButton:hover { background-color: #d32f2f; }")

        self.btn_load = gui.button(None, self, "EXPORT ARTICLES", callback=self.export_articles)
        self.btn_load.setFixedHeight(44)
        self.btn_load.setStyleSheet("QPushButton { font-weight: bold; background-color: #FF9800; color: white; border-radius: 4px; font-size: 13px; padding: 0 16px; } QPushButton:hover { background-color: #4CAF50; }")

        self.btn_save_startup = QPushButton("💾")
        self.btn_save_startup.setFixedSize(44, 44)
        self.btn_save_startup.setToolTip("Save these settings to run automatically when workflow opens")
        self.btn_save_startup.setStyleSheet("background-color: #607D8B; color: white; border-radius: 4px; font-size: 20px;")
        self.btn_save_startup.clicked.connect(self.save_startup_action)

        btn_row.addWidget(self.btn_delete, 2)
        btn_row.addWidget(self.btn_load, 5)
        btn_row.addWidget(self.btn_save_startup)
        box_articles_filter.layout().addLayout(btn_row)

        l_articles.addStretch()
        self.table_stack.addWidget(p_articles)

        p_stanza = QWidget()
        l_stanza = QVBoxLayout(p_stanza)
        l_stanza.setContentsMargins(0, 0, 0, 0)
        l_stanza.setSpacing(10)

        box_stanza_filter = gui.widgetBox(p_stanza, "Stanza Cache Filter & Output Options")

        s_row1 = QHBoxLayout()
        s_row1.addWidget(QLabel("Limit:"))
        self.spin_stanza_limit = gui.spin(None, self.main, "db_table_limit", 10, 100000)
        s_row1.addWidget(self.spin_stanza_limit)
        self.combo_stanza_limit_mode = gui.comboBox(
            None, self.main, "db_stanza_limit_mode",
            items=["Total limit", "Per category limit"]
        )
        s_row1.addWidget(self.combo_stanza_limit_mode)
        s_row1.addSpacing(15)
        s_row1.addWidget(QLabel("POS Tag:"))
        pos_options = [
            ("NOUN", "NOUN"),
            ("PROPN", "PROPN"),
            ("VERB", "VERB"),
            ("ADJ", "ADJ"),
            ("ADV", "ADV"),
            ("NUM", "NUM"),
            ("OTHER", "OTHER"),
        ]
        self.combo_stanza_pos = ToggleDropdown(
            options=pos_options,
            selected=getattr(self.main, "db_stanza_pos_selected", [k for k, _ in pos_options]),
            parent=self
        )
        self.combo_stanza_pos.changed.connect(self.on_stanza_pos_changed)
        s_row1.addWidget(self.combo_stanza_pos)
        box_stanza_filter.layout().addLayout(s_row1)

        s_row2 = QHBoxLayout()
        s_row2.addWidget(QLabel("Word Form:"))
        word_options = [
            ("single", "Single Words Only"),
            ("multi", "Multi-word Phrases Only"),
        ]
        self.combo_stanza_word_type = ToggleDropdown(
            options=word_options,
            selected=getattr(self.main, "db_stanza_word_type_selected", [k for k, _ in word_options]),
            parent=self
        )
        self.combo_stanza_word_type.changed.connect(self.on_stanza_word_type_changed)
        s_row2.addWidget(self.combo_stanza_word_type)
        s_row2.addSpacing(15)
        s_row2.addWidget(QLabel("Sort Order:"))
        self.combo_stanza_sort = gui.comboBox(
            None, self.main, "db_stanza_sort",
            items=["Recently Accessed First", "Oldest Accessed First", "Alphabetical by Raw Text", "Alphabetical by Lemma"]
        )
        s_row2.addWidget(self.combo_stanza_sort)
        box_stanza_filter.layout().addLayout(s_row2)

        self.btn_export_stanza = QPushButton("EXPORT STANZA CACHE")
        self.btn_export_stanza.setFixedHeight(44)
        self.btn_export_stanza.setStyleSheet("QPushButton { font-weight: bold; background-color: #2196F3; color: white; border-radius: 4px; font-size: 13px; } QPushButton:hover { background-color: #1976D2; }")
        self.btn_export_stanza.clicked.connect(self.export_stanza_cache)
        box_stanza_filter.layout().addWidget(self.btn_export_stanza)

        l_stanza.addStretch()
        self.table_stack.addWidget(p_stanza)

        p_model = QWidget()
        l_model = QVBoxLayout(p_model)
        l_model.setContentsMargins(0, 0, 0, 0)
        l_model.setSpacing(10)

        box_model_filter = gui.widgetBox(p_model, "Model Cache Filter & Output Options")
        m_row1 = QHBoxLayout()
        m_row1.addWidget(QLabel("Limit:"))
        self.spin_model_limit = gui.spin(None, self.main, "db_table_limit", 10, 100000)
        m_row1.addWidget(self.spin_model_limit)
        self.combo_model_limit_mode = gui.comboBox(
            None, self.main, "db_model_limit_mode",
            items=["Total limit", "Per category limit"]
        )
        m_row1.addWidget(self.combo_model_limit_mode)
        m_row1.addSpacing(15)
        m_row1.addWidget(QLabel("Task Type:"))
        task_options = [
            ("NER", "NER"),
            ("TOPIC", "TOPIC"),
            ("EMOTION", "EMOTION"),
            ("POLARITY", "POLARITY"),
            ("ENTITY_SENTIMENT", "ENTITY_SENTIMENT"),
            ("INSIGHTS", "INSIGHTS"),
            ("THEMES", "THEMES"),
        ]
        self.combo_model_task = ToggleDropdown(
            options=task_options,
            selected=getattr(self.main, "db_model_tasks_selected", [k for k, _ in task_options]),
            parent=self
        )
        self.combo_model_task.changed.connect(self.on_model_task_changed)
        m_row1.addWidget(self.combo_model_task)
        box_model_filter.layout().addLayout(m_row1)

        m_row2 = QHBoxLayout()
        m_row2.addWidget(QLabel("Sort Order:"))
        self.combo_model_sort = gui.comboBox(
            None, self.main, "db_model_sort",
            items=["Recently Accessed First", "Oldest Accessed First"]
        )
        m_row2.addWidget(self.combo_model_sort)
        m_row2.addStretch()
        box_model_filter.layout().addLayout(m_row2)

        self.btn_export_model = QPushButton("EXPORT MODEL CACHE")
        self.btn_export_model.setFixedHeight(44)
        self.btn_export_model.setStyleSheet("QPushButton { font-weight: bold; background-color: #2196F3; color: white; border-radius: 4px; font-size: 13px; } QPushButton:hover { background-color: #1976D2; }")
        self.btn_export_model.clicked.connect(self.export_model_cache)
        box_model_filter.layout().addWidget(self.btn_export_model)

        l_model.addStretch()
        self.table_stack.addWidget(p_model)

        self.on_table_changed()
        self.on_mode_changed()

    def stop_workers(self):
        if self.worker and self.worker.isRunning():
            self.worker.stop()
            if not self.worker.wait(500):
                self.worker.terminate()
                self.worker.wait()
            self.worker = None

    def on_table_changed(self, index=None):
        if index is None:
            index = self.combo_table.currentIndex()
        self.table_stack.setCurrentIndex(index)

    def on_mode_changed(self, index=None):
        if index is None:
            index = self.combo_mode.currentIndex()
        self.stack.setCurrentIndex(index)
        self.refresh_export_ui()

    def on_date_newer_changed(self, date):
        self.main.db_date_newer = date.toString(Qt.ISODate)
        self.refresh_export_ui()

    def on_date_older_changed(self, date):
        self.main.db_date_older = date.toString(Qt.ISODate)
        self.refresh_export_ui()

    def on_date_from_changed(self, date):
        self.main.db_date_from = date.toString(Qt.ISODate)
        self.refresh_export_ui()

    def on_date_to_changed(self, date):
        self.main.db_date_to = date.toString(Qt.ISODate)
        self.refresh_export_ui()

    def on_domain_changed(self, selected):
        self.main.db_selected_domains = list(selected)

    def get_selected_domains(self):
        return self.combo_domain.get_selected()

    def get_dates(self):
        return get_dates_from_ui(
            self.combo_mode, self.spin_year, self.combo_month,
            self.date_newer, self.date_older, self.date_from, self.date_to,
            self.spin_last_days
        )

    def refresh_export_ui(self):
        self.stop_workers()
        start, end = self.get_dates()
        self.worker = DbStatsWorker(start, end)
        self.worker.finished.connect(self._on_stats_loaded)
        self.worker.error.connect(self._on_stats_error)
        self.worker.start()

    def _on_stats_loaded(self, stats):
        if not stats:
            self.combo_domain.set_options([], [])
            self.btn_load.setEnabled(False)
            self.btn_delete.setEnabled(False)
            return

        self.btn_load.setEnabled(True)
        self.btn_delete.setEnabled(True)

        previously_selected = set(self.main.db_selected_domains or [])
        domain_options = []
        for s in stats:
            dom = s["domain"]
            cnt = s["count"]
            cached_cnt = s.get("cached_count", 0)
            domain_options.append((dom, f"{dom} ({cached_cnt}/{cnt})"))

        if previously_selected:
            initial_selected = [dom for dom, _ in domain_options if dom in previously_selected]
            if not initial_selected:
                initial_selected = [dom for dom, _ in domain_options]
        else:
            initial_selected = [dom for dom, _ in domain_options]

        self.combo_domain.set_options(domain_options, initial_selected)
        self.main.db_selected_domains = self.combo_domain.get_selected()

    def _on_stats_error(self, err):
        self.main.log_activity(f"Error fetching domain stats: {err}")
        self.combo_domain.set_options([], [])
        self.btn_load.setEnabled(False)
        self.btn_delete.setEnabled(False)

    def export_articles(self):
        self.stop_workers()
        start, end = self.get_dates()
        selected_doms = self.get_selected_domains()
        if not selected_doms:
            self.refresh_export_ui()
            return

        sort_newest = True
        if hasattr(self, 'combo_sort'):
            sort_newest = (self.combo_sort.currentIndex() == 0)
        elif hasattr(self.main, 'db_sort_newest'):
            sort_newest = self.main.db_sort_newest in (True, 0, "0")

        limit_mode = getattr(self.main, "db_articles_limit_mode", 0)
        self.btn_load.setEnabled(False)
        self.btn_load.setText("EXPORTING ARTICLES...")

        self.worker = DbExportArticlesWorker(
            start,
            end,
            limit=self.spin_limit.value(),
            sort_newest=sort_newest,
            domains=selected_doms,
            cache_filter=getattr(self.main, "db_cache_filter", 2),
            limit_mode=limit_mode
        )
        self.worker.finished.connect(self._on_articles_exported)
        self.worker.error.connect(self._on_articles_error)
        self.worker.start()

    def _on_articles_exported(self, rows):
        self.btn_load.setEnabled(True)
        if rows:
            self.main.log_activity(f"Exported {len(rows)} articles from database.")
            self.main.process_output(pd.DataFrame(rows))
            self.btn_load.setText("ARTICLES EXPORTED!")
            QTimer.singleShot(2000, lambda: self.btn_load.setText("EXPORT ARTICLES"))
        else:
            self.btn_load.setText("EXPORT ARTICLES")
            self.main.log_activity("No articles matched the filter criteria.")

    def _on_articles_error(self, err):
        self.btn_load.setEnabled(True)
        self.btn_load.setText("EXPORT ARTICLES")
        self.main.log_activity(f"Articles export error: {err}")

    def on_stanza_pos_changed(self, selected):
        self.main.db_stanza_pos_selected = list(selected)

    def on_stanza_word_type_changed(self, selected):
        self.main.db_stanza_word_type_selected = list(selected)

    def export_stanza_cache(self):
        all_pos = ["NOUN", "PROPN", "VERB", "ADJ", "ADV", "NUM", "OTHER"]
        selected_pos = list(getattr(self.main, "db_stanza_pos_selected", all_pos))
        selected_word_types = list(getattr(self.main, "db_stanza_word_type_selected", ["single", "multi"]))
        sort_mode = getattr(self.main, "db_stanza_sort", 0)
        limit = int(self.main.db_table_limit)

        if not selected_pos:
            self.main.log_activity("No POS tags selected for export.")
            return

        if not selected_word_types:
            self.main.log_activity("No Word Form options selected for export.")
            return

        where_clauses = []
        params = []

        if len(selected_pos) < len(all_pos):
            standard_tags = [p for p in selected_pos if p != "OTHER"]
            has_other = "OTHER" in selected_pos
            known_pos_str = "'NOUN', 'PROPN', 'VERB', 'ADJ', 'ADV', 'NUM'"

            pos_conditions = []
            if standard_tags:
                placeholders = ", ".join(["?"] * len(standard_tags))
                pos_conditions.append(f"pos_tag IN ({placeholders})")
                params.extend(standard_tags)
            if has_other:
                pos_conditions.append(f"pos_tag NOT IN ({known_pos_str})")

            if pos_conditions:
                where_clauses.append("(" + " OR ".join(pos_conditions) + ")")

        if len(selected_word_types) == 1:
            if "single" in selected_word_types:
                where_clauses.append("raw_text NOT LIKE '% %'")
            elif "multi" in selected_word_types:
                where_clauses.append("raw_text LIKE '% %'")

        where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""

        sort_sql_map = {
            0: "ORDER BY last_accessed DESC",
            1: "ORDER BY last_accessed ASC",
            2: "ORDER BY raw_text ASC",
            3: "ORDER BY lemma_text ASC"
        }
        order_sql = sort_sql_map.get(sort_mode, "ORDER BY last_accessed DESC")
        limit_mode = getattr(self.main, "db_stanza_limit_mode", 0)

        self.btn_export_stanza.setEnabled(False)
        self.btn_export_stanza.setText("EXPORTING STANZA CACHE...")

        self.worker = DbExportStanzaWorker(where_sql, params, order_sql, limit, limit_mode)
        self.worker.finished.connect(lambda rows, p_len=len(selected_pos): self._on_stanza_exported(rows, p_len))
        self.worker.error.connect(self._on_stanza_error)
        self.worker.start()

    def _on_stanza_exported(self, rows, p_len):
        self.btn_export_stanza.setEnabled(True)
        if rows:
            df = pd.DataFrame(rows)
            table = table_from_frame(df)
            if self.main.TRY_CORPUS and self.main.Outputs.corpus:
                self.main.Outputs.corpus.send(None)
            self.main.Outputs.data.send(table)
            self.main.log_activity(f"Exported {len(rows)} raw entries from Stanza cache ({p_len} POS tags selected).")
            self.btn_export_stanza.setText("STANZA CACHE EXPORTED!")
            QTimer.singleShot(2000, lambda: self.btn_export_stanza.setText("EXPORT STANZA CACHE"))
        else:
            self.btn_export_stanza.setText("EXPORT STANZA CACHE")
            self.main.log_activity("No entries matched the Stanza filter criteria.")

    def _on_stanza_error(self, err):
        self.btn_export_stanza.setEnabled(True)
        self.btn_export_stanza.setText("EXPORT STANZA CACHE")
        self.main.log_activity(f"Error reading Stanza cache: {err}")

    def on_model_task_changed(self, selected):
        self.main.db_model_tasks_selected = list(selected)

    def export_model_cache(self):
        self.stop_workers()
        all_tasks = ["NER", "TOPIC", "EMOTION", "POLARITY", "ENTITY_SENTIMENT", "INSIGHTS"]
        selected_tasks = list(getattr(self.main, "db_model_tasks_selected", all_tasks))
        limit = int(self.main.db_table_limit)
        limit_mode = getattr(self.main, "db_model_limit_mode", 0)
        sort_mode = getattr(self.main, "db_model_sort", 0)
        order_sql = "ORDER BY last_accessed DESC" if sort_mode == 0 else "ORDER BY last_accessed ASC"

        if not selected_tasks:
            self.main.log_activity("No Task Types selected for Model cache export.")
            return

        where_clauses = []
        params = []
        if len(selected_tasks) < len(all_tasks):
            placeholders = ", ".join(["?"] * len(selected_tasks))
            where_clauses.append(f"task_type IN ({placeholders})")
            params.extend(selected_tasks)

        where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""

        self.btn_export_model.setEnabled(False)
        self.btn_export_model.setText("EXPORTING MODEL CACHE...")

        self.worker = DbExportModelWorker(where_sql, params, order_sql, limit, limit_mode)
        self.worker.finished.connect(lambda rows, t_len=len(selected_tasks): self._on_model_exported(rows, t_len))
        self.worker.error.connect(self._on_model_error)
        self.worker.start()

    def _on_model_exported(self, rows, t_len):
        self.btn_export_model.setEnabled(True)
        if rows:
            df = pd.DataFrame(rows)
            table = table_from_frame(df)
            if self.main.TRY_CORPUS and self.main.Outputs.corpus:
                self.main.Outputs.corpus.send(None)
            self.main.Outputs.data.send(table)
            self.main.log_activity(f"Exported {len(rows)} entries from Model cache ({t_len} tasks selected).")
            self.btn_export_model.setText("MODEL CACHE EXPORTED!")
            QTimer.singleShot(2000, lambda: self.btn_export_model.setText("EXPORT MODEL CACHE"))
        else:
            self.btn_export_model.setText("EXPORT MODEL CACHE")
            self.main.log_activity("No entries matched the Model filter criteria.")

    def _on_model_error(self, err):
        self.btn_export_model.setEnabled(True)
        self.btn_export_model.setText("EXPORT MODEL CACHE")
        self.main.log_activity(f"Error reading Model cache: {err}")

    def delete_selected_data(self):
        selected_doms = self.get_selected_domains()
        if not selected_doms:
            return

        confirm = QMessageBox.question(
            self, "Confirm Delete",
            f"Do you want to proceed?\n\nAre you sure you want to permanently delete articles for domains:\n\n" + "\n".join(selected_doms) + "\n\nThis action cannot be undone.",
            QMessageBox.Yes | QMessageBox.No
        )
        if confirm == QMessageBox.Yes:
            start, end = self.get_dates()
            database.delete_articles_by_domain(selected_doms, start, end)
            self.main.log_activity(f"Deleted articles for domains: {', '.join(selected_doms)}")
            self.refresh_export_ui()
            if hasattr(self.main, "maintenance_tab"):
                self.main.maintenance_tab.update_storage_size_label()

    def save_startup_action(self):
        start, end = self.get_dates()
        selected = self.get_selected_domains()
        if not selected:
            QMessageBox.warning(self, "Error", "Please select at least one domain to export.")
            return

        all_checked = len(selected) == len(self.combo_domain.options)
        settings = build_startup_export_dict(
            self.combo_mode.currentIndex(),
            start, end, self.spin_limit,
            self.main.db_sort_newest, self.main.db_cache_filter,
            selected, all_checked, self.combo_month,
            self.spin_year, self.date_newer, self.date_older,
            self.date_from, self.date_to, self.spin_last_days,
            limit_mode=getattr(self.main, "db_articles_limit_mode", 0)
        )
        self.main.startup_export = True
        self.main.startup_settings = settings
        self.main.log_activity("Saved auto-export startup action!")
        if hasattr(self.main, "on_start_tab"):
            self.main.on_start_tab.refresh_ui()
        self.main.tabs_widget.setCurrentIndex(2)
