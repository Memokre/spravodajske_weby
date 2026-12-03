from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QGridLayout, QLabel, QPushButton, QMessageBox,
    QSpinBox, QHBoxLayout
)
from AnyQt.QtCore import QThread, pyqtSignal
from Orange.widgets import gui
from Addons.Czech_journals.utils import database


class VacuumWorker(QThread):
    sig_done = pyqtSignal(int, int)
    sig_error = pyqtSignal(str)

    def run(self):
        try:
            size_before = database.get_database_file_size()
            database.vacuum_database()
            size_after = database.get_database_file_size()
            self.sig_done.emit(size_before, size_after)
        except Exception as e:
            self.sig_error.emit(str(e))


class MaintenanceTab(QWidget):
    def __init__(self, parent_tab, main_widget):
        super().__init__(parent_tab)
        self.main = main_widget
        self.vacuum_worker = None

        layout = QVBoxLayout()
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(12)
        self.setLayout(layout)

        box_size = gui.widgetBox(self, "Database Storage & Defragmentation")
        self.lbl_file_size = QLabel("Current Database File Size: Calculating...")
        self.lbl_file_size.setStyleSheet("font-size: 13px; font-weight: bold; color: #333;")
        box_size.layout().addWidget(self.lbl_file_size)

        self.btn_vacuum = QPushButton("DEFRAGMENT / COMPACT DATABASE (VACUUM)")
        self.btn_vacuum.setFixedHeight(42)
        self.btn_vacuum.setStyleSheet("QPushButton { font-weight: bold; background-color: #673AB7; color: white; border-radius: 4px; font-size: 12px; } QPushButton:hover { background-color: #512DA8; }")
        self.btn_vacuum.clicked.connect(self.start_vacuum)
        box_size.layout().addWidget(self.btn_vacuum)
        layout.addWidget(box_size)

        box_cache = gui.widgetBox(self, "Maintenance")
        btn_grid = QGridLayout()
        btn_grid.setSpacing(8)

        self.btn_clear_stanza = QPushButton("Clear Stanza Word Cache")
        self.btn_clear_stanza.setFixedHeight(36)
        self.btn_clear_stanza.setStyleSheet("background-color: #f5f5f5; border: 1px solid #ccc; border-radius: 4px; font-weight: 500;")
        self.btn_clear_stanza.clicked.connect(lambda: self.confirm_cache_clear("stanza"))
        btn_grid.addWidget(self.btn_clear_stanza, 0, 0, 1, 2)

        self.btn_clear_ner = QPushButton("Clear NER Predictions")
        self.btn_clear_ner.setFixedHeight(36)
        self.btn_clear_ner.setStyleSheet("background-color: #f5f5f5; border: 1px solid #ccc; border-radius: 4px; font-weight: 500;")
        self.btn_clear_ner.clicked.connect(lambda: self.confirm_cache_clear("ner"))
        btn_grid.addWidget(self.btn_clear_ner, 1, 0)

        self.btn_clear_sentiment = QPushButton("Clear Sentiment Predictions")
        self.btn_clear_sentiment.setFixedHeight(36)
        self.btn_clear_sentiment.setStyleSheet("background-color: #f5f5f5; border: 1px solid #ccc; border-radius: 4px; font-weight: 500;")
        self.btn_clear_sentiment.clicked.connect(lambda: self.confirm_cache_clear("sentiment"))
        btn_grid.addWidget(self.btn_clear_sentiment, 1, 1)

        self.btn_clear_topics = QPushButton("Clear Topic Predictions")
        self.btn_clear_topics.setFixedHeight(36)
        self.btn_clear_topics.setStyleSheet("background-color: #f5f5f5; border: 1px solid #ccc; border-radius: 4px; font-weight: 500;")
        self.btn_clear_topics.clicked.connect(lambda: self.confirm_cache_clear("topic"))
        btn_grid.addWidget(self.btn_clear_topics, 2, 0)

        self.btn_clear_insights = QPushButton("Clear Topic Insights Cache")
        self.btn_clear_insights.setFixedHeight(36)
        self.btn_clear_insights.setStyleSheet("background-color: #f5f5f5; border: 1px solid #ccc; border-radius: 4px; font-weight: 500;")
        self.btn_clear_insights.clicked.connect(lambda: self.confirm_cache_clear("insights"))
        btn_grid.addWidget(self.btn_clear_insights, 2, 1)

        self.btn_clear_entity_sentiment = QPushButton("Clear Entity Sentiment Cache")
        self.btn_clear_entity_sentiment.setFixedHeight(36)
        self.btn_clear_entity_sentiment.setStyleSheet("background-color: #f5f5f5; border: 1px solid #ccc; border-radius: 4px; font-weight: 500;")
        self.btn_clear_entity_sentiment.clicked.connect(lambda: self.confirm_cache_clear("entity_sentiment"))
        btn_grid.addWidget(self.btn_clear_entity_sentiment, 3, 0)

        self.btn_clear_ner_rules = QPushButton("Clear NER Cleaner Rules")
        self.btn_clear_ner_rules.setFixedHeight(36)
        self.btn_clear_ner_rules.setStyleSheet("background-color: #f5f5f5; border: 1px solid #ccc; border-radius: 4px; font-weight: 500;")
        self.btn_clear_ner_rules.clicked.connect(lambda: self.confirm_cache_clear("ner_rules"))
        btn_grid.addWidget(self.btn_clear_ner_rules, 3, 1)

        self.btn_clear_themes = QPushButton("Clear Theme Cache")
        self.btn_clear_themes.setFixedHeight(36)
        self.btn_clear_themes.setStyleSheet("background-color: #f5f5f5; border: 1px solid #ccc; border-radius: 4px; font-weight: 500;")
        self.btn_clear_themes.clicked.connect(lambda: self.confirm_cache_clear("themes"))
        btn_grid.addWidget(self.btn_clear_themes, 4, 0, 1, 2)

        box_cache.layout().addLayout(btn_grid)
        layout.addWidget(box_cache)

        box_age = gui.widgetBox(self, "Clear Old Model Cache")
        age_row = QHBoxLayout()
        age_row.setSpacing(8)

        age_label = QLabel("Clear entries not accessed in the last")
        age_label.setStyleSheet("font-size: 12px;")
        age_row.addWidget(age_label)

        self.spin_days = QSpinBox()
        self.spin_days.setMinimum(1)
        self.spin_days.setMaximum(365)
        self.spin_days.setValue(7)
        self.spin_days.setSuffix(" days")
        self.spin_days.setFixedWidth(90)
        age_row.addWidget(self.spin_days)

        age_row.addStretch()
        box_age.layout().addLayout(age_row)

        self.lbl_old_count = QLabel("Select a timeframe to see how many entries qualify.")
        self.lbl_old_count.setStyleSheet("font-size: 11px; color: #555; padding: 2px 0;")
        box_age.layout().addWidget(self.lbl_old_count)

        self.spin_days.valueChanged.connect(self.refresh_old_cache_count)

        self.btn_clear_old_cache = QPushButton("Clear Old Cache Entries")
        self.btn_clear_old_cache.setFixedHeight(36)
        self.btn_clear_old_cache.setStyleSheet(
            "background-color: #fff3e0; border: 1px solid #e65100; border-radius: 4px; "
            "font-weight: 500; color: #e65100;"
        )
        self.btn_clear_old_cache.clicked.connect(self.confirm_clear_old_cache)
        box_age.layout().addWidget(self.btn_clear_old_cache)

        layout.addWidget(box_age)
        layout.addStretch()

    def update_storage_size_label(self):
        size = database.get_database_file_size()
        mb = size / (1024 * 1024)
        self.lbl_file_size.setText(f"Current Database File Size: {mb:.2f} MB")

    def start_vacuum(self):
        if self.vacuum_worker and self.vacuum_worker.isRunning():
            return

        confirm = QMessageBox.question(
            self, "Confirm Defragmentation",
            "Do you want to proceed with database defragmentation (VACUUM)?\n\nThis will reclaim unused disk space and rebuild internal database indexes.",
            QMessageBox.Yes | QMessageBox.No
        )
        if confirm != QMessageBox.Yes:
            return

        self.btn_vacuum.setEnabled(False)
        self.btn_vacuum.setText("COMPACTING DATABASE... PLEASE WAIT")
        self.main.log_activity("Starting database defragmentation (VACUUM)...")
        self.vacuum_worker = VacuumWorker()
        self.vacuum_worker.sig_done.connect(self.on_vacuum_done)
        self.vacuum_worker.sig_error.connect(self.on_vacuum_error)
        self.vacuum_worker.start()

    def on_vacuum_done(self, before, after):
        self.btn_vacuum.setEnabled(True)
        self.btn_vacuum.setText("DEFRAGMENT / COMPACT DATABASE (VACUUM)")
        diff = before - after
        mb_before = before / (1024 * 1024)
        mb_after = after / (1024 * 1024)
        saved_mb = diff / (1024 * 1024)
        self.update_storage_size_label()
        self.main.log_activity(f"Vacuum complete! Reclaimed {saved_mb:.2f} MB. (Size: {mb_before:.2f} MB -> {mb_after:.2f} MB)")
        QMessageBox.information(
            self, "Defragmentation Complete",
            f"Database compacted successfully!\n\nBefore: {mb_before:.2f} MB\nAfter: {mb_after:.2f} MB\nSpace Reclaimed: {saved_mb:.2f} MB"
        )

    def on_vacuum_error(self, err):
        self.btn_vacuum.setEnabled(True)
        self.btn_vacuum.setText("DEFRAGMENT / COMPACT DATABASE (VACUUM)")
        self.main.log_activity(f"Vacuum failed: {err}")
        QMessageBox.critical(self, "Vacuum Error", f"Defragmentation failed: {err}")

    def confirm_cache_clear(self, cache_type):
        type_names = {
            "stanza": "Stanza Word Cache",
            "lemmas": "Lemmatized Article Texts",
            "ner": "NER Prediction Cache",
            "sentiment": "Sentiment & Emotion Prediction Cache",
            "entity_sentiment": "Entity Sentiment Cache",
            "topic": "Topic Predictions Cache",
            "insights": "Topic Insights Cache",
            "ner_rules": "NER Cleaner Rules Cache",
            "themes": "Theme Cache",
            "all_models": "ALL Model Predictions Cache",
            "all": "ALL intermediate caches"
        }
        name = type_names.get(cache_type, cache_type)
        confirm = QMessageBox.question(
            self, "Confirm Cache Deletion",
            f"Do you want to proceed?\n\nAre you sure you want to clear {name}?\nRaw scraped articles will remain preserved in the database.",
            QMessageBox.Yes | QMessageBox.No
        )
        if confirm == QMessageBox.Yes:
            try:
                if cache_type == "stanza":
                    database.clear_stanza_cache()
                elif cache_type == "lemmas":
                    database.clear_lemmatized_articles()
                elif cache_type == "ner":
                    database.clear_model_cache_task("NER")
                elif cache_type == "sentiment":
                    conn = database.get_connection()
                    try:
                        conn.execute("DELETE FROM model_cache WHERE task_type IN ('POLARITY', 'EMOTION')")
                        conn.commit()
                    finally:
                        conn.close()
                elif cache_type == "entity_sentiment":
                    database.clear_entity_sentiment_cache()
                elif cache_type == "topic":
                    database.clear_topic_cache()
                elif cache_type == "insights":
                    database.clear_insights_cache()
                elif cache_type == "ner_rules":
                    database.clear_ner_cleaner_rules()
                elif cache_type == "themes":
                    database.clear_theme_cache()
                elif cache_type == "all_models":
                    database.clear_model_cache_task()
                elif cache_type == "all":
                    database.clear_all_caches()

                self.main.log_activity(f"Successfully cleared: {name}")
                self.update_storage_size_label()
                if hasattr(self.main, "export_tab"):
                    self.main.export_tab.refresh_export_ui()
                QMessageBox.information(self, "Success", f"{name} cleared successfully! You can run VACUUM to reclaim disk space.")
            except Exception as e:
                self.main.log_activity(f"Error clearing {name}: {e}")
                QMessageBox.critical(self, "Error", f"Failed to clear {name}: {e}")

    def confirm_clear_old_cache(self):
        days = self.spin_days.value()
        confirm = QMessageBox.question(
            self, "Confirm Old Cache Deletion",
            f"Delete all model & word cache entries not accessed in the last {days} day(s)?\n\nRaw scraped articles will remain preserved.",
            QMessageBox.Yes | QMessageBox.No
        )
        if confirm != QMessageBox.Yes:
            return
        try:
            model_deleted, stanza_deleted = database.clear_model_cache_older_than(days)
            total = model_deleted + stanza_deleted
            self.main.log_activity(
                f"Cleared {model_deleted} model + {stanza_deleted} word cache entries older than {days} days."
            )
            self.update_storage_size_label()
            self.refresh_old_cache_count()
            if hasattr(self.main, "export_tab"):
                self.main.export_tab.refresh_export_ui()
            QMessageBox.information(
                self, "Done",
                f"Removed {total} entries ({model_deleted} model, {stanza_deleted} word cache) "
                f"not accessed in the last {days} day(s).\nRun VACUUM to reclaim disk space."
            )
        except Exception as e:
            self.main.log_activity(f"Error clearing old cache: {e}")
            QMessageBox.critical(self, "Error", f"Failed to clear old cache: {e}")

    def refresh_old_cache_count(self):
        days = self.spin_days.value()
        try:
            model_count, stanza_count = database.count_cache_older_than(days)
            total = model_count + stanza_count
            self.lbl_old_count.setText(
                f"{total} entries qualify ({model_count} model, {stanza_count} word cache)"
            )
        except Exception:
            self.lbl_old_count.setText("Could not fetch count.")
