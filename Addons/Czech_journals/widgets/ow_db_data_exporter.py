import datetime
import pandas as pd
from AnyQt.QtCore import QTimer
from Orange.widgets import gui
from Orange.widgets.widget import Output
from Orange.widgets.settings import Setting
from Orange.data import Table

from Addons.Czech_journals.utils.signals import Corpus, HAS_CORPUS as TRY_CORPUS

from Addons.Czech_journals.widgets.core_ui import CzechJournalsBaseWidget
from Addons.Czech_journals.utils import database
from Addons.Czech_journals.utils import funcs
from Addons.Czech_journals.widgets.db_data_exporter.export_tab import ExportTab
from Addons.Czech_journals.widgets.db_data_exporter.maintenance_tab import MaintenanceTab
from Addons.Czech_journals.widgets.db_data_exporter.article_maintenance_tab import ArticleMaintenanceTab
from Addons.Czech_journals.widgets.db_data_exporter.on_start_tab import OnStartTab
from Addons.Czech_journals.widgets.db_data_exporter.startup_executor import execute_startup_export


class OWDbDataExporter(CzechJournalsBaseWidget):
    name = "Database Insights"
    description = "Exports articles from local database to Orange Data/Corpus and manages database cache & defragmentation."
    icon = "icons/db_data_exporter.svg"
    priority = 11
    category = "Czech Journals"
    keywords = ["database", "export", "cache", "vacuum", "defragment", "czech"]
    help = "widgets/db_data_exporter"

    want_main_area = False
    resizing_enabled = True
    width = 780
    height = 450

    db_selected_table = Setting(0, schema_only=True)
    db_table_limit = Setting(1000, schema_only=True)
    db_stanza_pos_selected = Setting(["NOUN", "PROPN", "VERB", "ADJ", "ADV", "NUM", "OTHER"], schema_only=True)
    db_stanza_word_type_selected = Setting(["single", "multi"], schema_only=True)
    db_stanza_limit_mode = Setting(0, schema_only=True)
    db_stanza_sort = Setting(0, schema_only=True)
    db_model_task = Setting(0, schema_only=True)
    db_model_limit_mode = Setting(0, schema_only=True)
    db_model_tasks_selected = Setting(["NER", "TOPIC", "EMOTION", "POLARITY", "ENTITY_SENTIMENT", "INSIGHTS", "THEMES"], schema_only=True)
    db_model_sort = Setting(0, schema_only=True)
    db_articles_limit_mode = Setting(0, schema_only=True)
    db_limit_enabled = Setting(True, schema_only=True)
    db_timeframe_enabled = Setting(True, schema_only=True)
    db_timeframe_mode = Setting(0, schema_only=True)
    db_spin_year = Setting(datetime.datetime.now().year, schema_only=True)
    db_combo_month = Setting(datetime.datetime.now().month - 1, schema_only=True)
    db_date_newer = Setting("", schema_only=True)
    db_date_older = Setting("", schema_only=True)
    db_date_from = Setting("", schema_only=True)
    db_date_to = Setting("", schema_only=True)
    db_limit = Setting(1000, schema_only=True)
    db_sort_newest = Setting(True, schema_only=True)
    db_cache_filter = Setting(2, schema_only=True)
    db_selected_domains = Setting([], schema_only=True)
    db_selected_authors = Setting([], schema_only=True)
    db_allow_coauthors = Setting(True, schema_only=True)
    db_last_n_days = Setting(7, schema_only=True)
    startup_export = Setting(False, schema_only=True)
    startup_settings = Setting({}, schema_only=True)
    freeze_outputs = Setting(False, schema_only=True)
    frozen_snapshot_id = Setting("", schema_only=True)

    TRY_CORPUS = TRY_CORPUS

    class Outputs:
        corpus = Output("Corpus", Corpus, default=True)
        data = Output("Data", Table)

    def __init__(self):
        super().__init__()

        self.main_h_layout.setStretchFactor(self.controls_panel, 3)
        self.main_h_layout.setStretchFactor(self.log_panel, 1)

        self.tabs_widget = gui.tabWidget(self.controls_panel)
        self.controls_layout.addWidget(self.tabs_widget)

        t1 = gui.createTabPage(self.tabs_widget, "Export Data")
        self.export_tab = ExportTab(t1, self)
        t1.layout().addWidget(self.export_tab)

        t2 = gui.createTabPage(self.tabs_widget, "Cache Maintenance")
        self.maintenance_tab = MaintenanceTab(t2, self)
        t2.layout().addWidget(self.maintenance_tab)

        t3 = gui.createTabPage(self.tabs_widget, "Article Maintenance")
        self.article_maintenance_tab = ArticleMaintenanceTab(t3, self)
        t3.layout().addWidget(self.article_maintenance_tab)

        t4 = gui.createTabPage(self.tabs_widget, "On Start")
        self.on_start_tab = OnStartTab(t4, self)
        t4.layout().addWidget(self.on_start_tab)

        self.tabs_widget.currentChanged.connect(self.on_tab_changed)

        database.init_db()
        self._last_emitted_corpus = None
        funcs.style_freeze_button(
            self.export_tab.btn_freeze,
            self.freeze_outputs,
            export_btn=self.export_tab.btn_load,
        )
        self.resize(860, 620)

        if self.freeze_outputs and self.frozen_snapshot_id:
            QTimer.singleShot(300, self._restore_frozen_outputs)
        QTimer.singleShot(400, self._preload_db_tabs)
        QTimer.singleShot(1000, self.check_startup_export)

    def _preload_db_tabs(self):
        self.maintenance_tab.update_storage_size_label()
        self.maintenance_tab.refresh_old_cache_count()
        self.maintenance_tab.refresh_old_tagged_count()
        if not getattr(self.article_maintenance_tab, "loaded", False):
            self.article_maintenance_tab.refresh_all()

    def on_tab_changed(self, index):
        if index == 1:
            self.maintenance_tab.update_storage_size_label()
            self.maintenance_tab.refresh_old_cache_count()
            self.maintenance_tab.refresh_old_tagged_count()
        elif index == 2:
            if not self.article_maintenance_tab.loaded:
                self.article_maintenance_tab.refresh_all()
        elif index == 3:
            self.on_start_tab.refresh_ui()

    def on_freeze_toggled(self, checked):
        funcs.handle_freeze_toggle(
            self,
            checked,
            self.export_tab.btn_freeze,
            self.export_tab.btn_load,
        )

    def _restore_frozen_outputs(self):
        funcs.restore_frozen_outputs(self, Corpus if TRY_CORPUS else None)

    def check_startup_export(self):
        execute_startup_export(self)

    def process_output(self, rows_or_df):
        if getattr(self, "freeze_outputs", False):
            self.log_activity("Outputs are frozen — skipping export update.")
            return
        if rows_or_df is None:
            self._last_emitted_corpus = None
            self.Outputs.corpus.send(None)
            self.Outputs.data.send(None)
            return
        data_list = rows_or_df.to_dict('records') if hasattr(rows_or_df, "to_dict") else rows_or_df
        if not data_list:
            self._last_emitted_corpus = None
            self.Outputs.corpus.send(None)
            self.Outputs.data.send(None)
            return

        for row in data_list:
            if 'date' in row and 'date_published' not in row:
                row['date_published'] = row['date']
            if 'full_content' in row and 'body' not in row:
                row['body'] = row['full_content']
            for key in list(row.keys()):
                if key in ('date', 'date_published', 'scraped_at'):
                    row[key] = funcs.to_unix_timestamp(row[key])

        try:
            corpus = funcs.transform_to_corpus(data_list)
            if corpus is not None:
                self._last_emitted_corpus = corpus
                if TRY_CORPUS and isinstance(corpus, Corpus):
                    self.Outputs.corpus.send(corpus)
                self.Outputs.data.send(corpus)
            else:
                self._last_emitted_corpus = None
                self.Outputs.corpus.send(None)
                self.Outputs.data.send(None)
        except Exception as e:
            self._last_emitted_corpus = None
            self.Outputs.corpus.send(None)
            self.Outputs.data.send(None)
            self.log_activity(f"Orange Output Error: {e}")

    def onDeleteWidget(self):
        if hasattr(self, "export_tab") and self.export_tab:
            self.export_tab.stop_workers()
        self.stop_worker("_startup_worker")
        super().onDeleteWidget()


if __name__ == "__main__":
    from Orange.widgets.utils.widgetpreview import WidgetPreview
    WidgetPreview(OWDbDataExporter).run()
