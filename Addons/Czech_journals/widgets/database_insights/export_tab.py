import pandas as pd
from AnyQt.QtWidgets import QWidget, QMessageBox
from AnyQt.QtCore import Qt, QTimer
from Orange.data.pandas_compat import table_from_frame
from Addons.Czech_journals.utils import database
from Addons.Czech_journals.widgets.news_scraper.db_helpers import get_dates_from_ui, build_startup_export_dict
from Addons.Czech_journals.widgets.database_insights.export_ui import build_export_tab_ui
from Addons.Czech_journals.widgets.database_insights.export_query import (
    ALL_STANZA_POS,
    ALL_MODEL_TASKS,
    build_stanza_export_query,
    build_model_export_query,
)
from Addons.Czech_journals.widgets.database_insights.workers import (
    DbExportArticlesWorker,
    DbExportStanzaWorker,
    DbExportModelWorker,
    DbStatsWorker,
    DbDeleteArticlesWorker,
)


class ExportTab(QWidget):
    def __init__(self, parent_tab, main_widget):
        super().__init__(parent_tab)
        self.main = main_widget
        self._updating = False
        self.worker = None

        build_export_tab_ui(self)
        self.on_table_changed()
        self.on_limit_toggle_changed()
        self.on_timeframe_toggle_changed()
        self.on_domains_toggle_changed()
        self.on_authors_toggle_changed()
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

    def on_author_changed(self, selected):
        self.main.db_selected_authors = list(selected)

    def get_selected_domains(self):
        return self.list_domain.get_selected()

    def get_selected_authors(self):
        return self.list_author.get_selected()

    def on_limit_toggle_changed(self):
        enabled = bool(getattr(self.main, "db_limit_enabled", True))
        self.spin_limit.setEnabled(enabled)
        self.combo_articles_limit_mode.setEnabled(enabled)

    def on_timeframe_toggle_changed(self):
        enabled = bool(getattr(self.main, "db_timeframe_enabled", True))
        self.combo_mode.setEnabled(enabled)
        self.stack.setEnabled(enabled)
        self.refresh_export_ui()

    def on_domains_toggle_changed(self):
        enabled = bool(getattr(self.main, "db_domains_enabled", True))
        self.list_domain.set_filtering_enabled(enabled)

    def on_authors_toggle_changed(self):
        enabled = bool(getattr(self.main, "db_authors_enabled", True))
        self.list_author.set_filtering_enabled(enabled)
        self.chk_coauthors.setEnabled(enabled)

    def get_dates(self):
        if not getattr(self.main, "db_timeframe_enabled", True):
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

    def refresh_export_ui(self):
        self.stop_workers()
        start, end = self.get_dates()
        self.worker = DbStatsWorker(start, end)
        self.worker.finished.connect(self._on_stats_loaded)
        self.worker.error.connect(self._on_stats_error)
        self.worker.start()

    def _on_stats_loaded(self, stats):
        domain_stats = stats.get("domains", []) if isinstance(stats, dict) else (stats or [])
        author_stats = stats.get("authors", []) if isinstance(stats, dict) else []

        if not domain_stats:
            self.list_domain.set_options([], [])
            self.list_author.set_options([], [])
            self.btn_load.setEnabled(False)
            return

        self.btn_load.setEnabled(True)

        prev_doms = set(self.main.db_selected_domains or [])
        domain_options = [
            (s["domain"], f"{s['domain']} ({s['count']})")
            for s in domain_stats
        ]
        if prev_doms:
            init_doms = [d for d, _ in domain_options if d in prev_doms] or [d for d, _ in domain_options]
        else:
            init_doms = [d for d, _ in domain_options]
        self.list_domain.set_options(domain_options, init_doms)
        self.main.db_selected_domains = self.list_domain.get_selected()

        prev_auths = set(getattr(self.main, "db_selected_authors", []) or [])
        author_options = [
            (s["author"], f"{s['author']} ({s['count']})")
            for s in author_stats
        ]
        if prev_auths:
            init_auths = [a for a, _ in author_options if a in prev_auths] or [a for a, _ in author_options]
        else:
            init_auths = [a for a, _ in author_options]
        self.list_author.set_options(author_options, init_auths)
        self.main.db_selected_authors = self.list_author.get_selected()

    def _on_stats_error(self, err):
        self.main.log_activity(f"Error fetching domain stats: {err}")
        self.list_domain.set_options([], [])
        self.list_author.set_options([], [])
        self.btn_load.setEnabled(False)

    def export_articles(self):
        self.stop_workers()
        start, end = self.get_dates()
        domains_enabled = bool(getattr(self.main, "db_domains_enabled", True))
        authors_enabled = bool(getattr(self.main, "db_authors_enabled", True))
        selected_doms = self.get_selected_domains() if domains_enabled else []
        selected_authors = self.get_selected_authors() if authors_enabled else []
        if (domains_enabled and not selected_doms) or (
            authors_enabled and self.list_author.total_count() > 0 and not selected_authors
        ):
            self._on_articles_exported([])
            return

        domains_arg = None if (not domains_enabled or len(selected_doms) == self.list_domain.total_count()) else selected_doms
        authors_arg = None if (not authors_enabled or len(selected_authors) == self.list_author.total_count()) else selected_authors

        sort_newest = True
        if hasattr(self, "combo_sort"):
            sort_newest = self.combo_sort.currentIndex() == 0
        elif hasattr(self.main, "db_sort_newest"):
            sort_newest = self.main.db_sort_newest in (True, 0, "0")

        limit_mode = getattr(self.main, "db_articles_limit_mode", 0)
        self.btn_load.setEnabled(False)
        self.btn_load.setText("EXPORTING ARTICLES...")

        limit_val = self.spin_limit.value() if getattr(self.main, "db_limit_enabled", True) else None
        self.worker = DbExportArticlesWorker(
            start,
            end,
            limit=limit_val,
            sort_newest=sort_newest,
            domains=domains_arg,
            cache_filter=getattr(self.main, "db_cache_filter", 2),
            limit_mode=limit_mode,
            authors=authors_arg,
            allow_coauthors=bool(getattr(self.main, "db_allow_coauthors", True)),
        )
        self.worker.finished.connect(self._on_articles_exported)
        self.worker.error.connect(self._on_articles_error)
        self.worker.start()

    def _on_articles_exported(self, rows):
        self.btn_load.setEnabled(True)
        if rows:
            self.main.log_activity(f"Exported {len(rows)} articles from database.")
            self.main.process_output(rows)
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
        selected_pos = list(getattr(self.main, "db_stanza_pos_selected", ALL_STANZA_POS))
        selected_word_types = list(getattr(self.main, "db_stanza_word_type_selected", ["single", "multi"]))
        sort_mode = getattr(self.main, "db_stanza_sort", 0)
        limit = int(self.main.db_table_limit)

        if not selected_pos:
            self.main.log_activity("No POS tags selected for export.")
            return

        if not selected_word_types:
            self.main.log_activity("No Word Form options selected for export.")
            return

        where_sql, params, order_sql = build_stanza_export_query(selected_pos, selected_word_types, sort_mode)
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
        selected_tasks = list(getattr(self.main, "db_model_tasks_selected", ALL_MODEL_TASKS))
        limit = int(self.main.db_table_limit)
        limit_mode = getattr(self.main, "db_model_limit_mode", 0)
        sort_mode = getattr(self.main, "db_model_sort", 0)

        if not selected_tasks:
            self.main.log_activity("No Task Types selected for Model cache export.")
            return

        where_sql, params, order_sql = build_model_export_query(selected_tasks, sort_mode)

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
            self,
            "Confirm Delete",
            "Do you want to proceed?\n\nAre you sure you want to permanently delete articles for domains:\n\n"
            + "\n".join(selected_doms)
            + "\n\nThis action cannot be undone.",
            QMessageBox.Yes | QMessageBox.No,
        )
        if confirm == QMessageBox.Yes:
            start, end = self.get_dates()
            self.worker = DbDeleteArticlesWorker(selected_doms, start, end)
            self.worker.finished.connect(self._on_articles_deleted)
            self.worker.error.connect(lambda err: self.main.log_activity(f"Delete error: {err}"))
            self.worker.start()

    def _on_articles_deleted(self, deleted_doms):
        self.main.log_activity(f"Deleted articles for domains: {', '.join(deleted_doms)}")
        self.refresh_export_ui()
        if hasattr(self.main, "maintenance_tab"):
            self.main.maintenance_tab.refresh_all_async()

    def save_startup_action(self):
        start, end = self.get_dates()
        domains_enabled = bool(getattr(self.main, "db_domains_enabled", True))
        selected = self.get_selected_domains() if domains_enabled else []
        if domains_enabled and not selected:
            QMessageBox.warning(self, "Error", "Please select at least one domain to export.")
            return

        all_checked = (not domains_enabled) or (len(selected) == self.list_domain.total_count())
        settings = build_startup_export_dict(
            self.combo_mode.currentIndex(),
            start,
            end,
            self.spin_limit,
            self.main.db_sort_newest,
            self.main.db_cache_filter,
            selected,
            all_checked,
            self.combo_month,
            self.spin_year,
            self.date_newer,
            self.date_older,
            self.date_from,
            self.date_to,
            self.spin_last_days,
            limit_mode=getattr(self.main, "db_articles_limit_mode", 0),
        )
        if not getattr(self.main, "db_limit_enabled", True):
            settings["limit"] = None
        if not getattr(self.main, "db_timeframe_enabled", True):
            settings["mode"] = 0
            settings["start"] = None
            settings["end"] = None
        self.main.startup_export = True
        self.main.startup_settings = settings
        self.main.log_activity("Saved auto-export startup action!")
        if hasattr(self.main, "on_start_tab"):
            self.main.on_start_tab.refresh_ui()
        self.main.tabs_widget.setCurrentIndex(3)
