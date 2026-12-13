from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QGridLayout, QLabel, QPushButton, QMessageBox,
    QSpinBox, QHBoxLayout, QCheckBox
)
from AnyQt.QtCore import QThread, pyqtSignal
from Orange.widgets import gui
from Addons.Czech_journals.utils import database
from Addons.Czech_journals.widgets.common.style import style_button_outline_warning, P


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
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(6)
        self.setLayout(layout)

        box_size = gui.widgetBox(self, "Database Storage")
        self.lbl_file_size = QLabel("Current Database File Size: Calculating...")
        self.lbl_file_size.setStyleSheet(f"font-size: 13px; font-weight: bold; color: {P.SLATE_800};")
        box_size.layout().addWidget(self.lbl_file_size)

        self.lbl_cache_stats = QLabel("Stanza Word Cache: ... | Model Cache: ...")
        self.lbl_cache_stats.setStyleSheet(f"font-size: 12px; color: {P.SLATE_500};")
        box_size.layout().addWidget(self.lbl_cache_stats)
        layout.addWidget(box_size)

        box_cache = gui.widgetBox(self, "Maintenance")
        btn_grid = QGridLayout()
        btn_grid.setSpacing(5)

        self.btn_clear_stanza = QPushButton("Clear Stanza Word Cache")
        self.btn_clear_stanza.setFixedHeight(28)
        self.btn_clear_stanza.setStyleSheet(f"background-color: {P.SLATE_100}; border: 1px solid {P.SLATE_300}; border-radius: 4px; font-weight: 500;")
        self.btn_clear_stanza.clicked.connect(lambda: self.confirm_cache_clear("stanza"))
        btn_grid.addWidget(self.btn_clear_stanza, 0, 0, 1, 2)

        self.btn_clear_ner = QPushButton("Clear NER Predictions")
        self.btn_clear_ner.setFixedHeight(28)
        self.btn_clear_ner.setStyleSheet(f"background-color: {P.SLATE_100}; border: 1px solid {P.SLATE_300}; border-radius: 4px; font-weight: 500;")
        self.btn_clear_ner.clicked.connect(lambda: self.confirm_cache_clear("ner"))
        btn_grid.addWidget(self.btn_clear_ner, 1, 0)

        self.btn_clear_sentiment = QPushButton("Clear Sentiment Predictions")
        self.btn_clear_sentiment.setFixedHeight(28)
        self.btn_clear_sentiment.setStyleSheet(f"background-color: {P.SLATE_100}; border: 1px solid {P.SLATE_300}; border-radius: 4px; font-weight: 500;")
        self.btn_clear_sentiment.clicked.connect(lambda: self.confirm_cache_clear("sentiment"))
        btn_grid.addWidget(self.btn_clear_sentiment, 1, 1)

        self.btn_clear_topics = QPushButton("Clear Topic Predictions")
        self.btn_clear_topics.setFixedHeight(28)
        self.btn_clear_topics.setStyleSheet(f"background-color: {P.SLATE_100}; border: 1px solid {P.SLATE_300}; border-radius: 4px; font-weight: 500;")
        self.btn_clear_topics.clicked.connect(lambda: self.confirm_cache_clear("topic"))
        btn_grid.addWidget(self.btn_clear_topics, 2, 0)

        self.btn_clear_insights = QPushButton("Clear Topic Insights Cache")
        self.btn_clear_insights.setFixedHeight(28)
        self.btn_clear_insights.setStyleSheet(f"background-color: {P.SLATE_100}; border: 1px solid {P.SLATE_300}; border-radius: 4px; font-weight: 500;")
        self.btn_clear_insights.clicked.connect(lambda: self.confirm_cache_clear("insights"))
        btn_grid.addWidget(self.btn_clear_insights, 2, 1)

        self.btn_clear_entity_sentiment = QPushButton("Clear Entity Sentiment Cache")
        self.btn_clear_entity_sentiment.setFixedHeight(28)
        self.btn_clear_entity_sentiment.setStyleSheet(f"background-color: {P.SLATE_100}; border: 1px solid {P.SLATE_300}; border-radius: 4px; font-weight: 500;")
        self.btn_clear_entity_sentiment.clicked.connect(lambda: self.confirm_cache_clear("entity_sentiment"))
        btn_grid.addWidget(self.btn_clear_entity_sentiment, 3, 0)

        self.btn_clear_ner_rules = QPushButton("Clear NER Cleaner Rules")
        self.btn_clear_ner_rules.setFixedHeight(28)
        self.btn_clear_ner_rules.setStyleSheet(f"background-color: {P.SLATE_100}; border: 1px solid {P.SLATE_300}; border-radius: 4px; font-weight: 500;")
        self.btn_clear_ner_rules.clicked.connect(lambda: self.confirm_cache_clear("ner_rules"))
        btn_grid.addWidget(self.btn_clear_ner_rules, 3, 1)

        self.btn_clear_themes = QPushButton("Clear Theme Cache")
        self.btn_clear_themes.setFixedHeight(28)
        self.btn_clear_themes.setStyleSheet(f"background-color: {P.SLATE_100}; border: 1px solid {P.SLATE_300}; border-radius: 4px; font-weight: 500;")
        self.btn_clear_themes.clicked.connect(lambda: self.confirm_cache_clear("themes"))
        btn_grid.addWidget(self.btn_clear_themes, 4, 0, 1, 2)

        box_cache.layout().addLayout(btn_grid)
        layout.addWidget(box_cache)

        box_age = gui.widgetBox(self, "Clear Cache")

        def _add_age_row(label_text, default_days, btn_text, clear_cb, refresh_cb):
            row = QHBoxLayout()
            row.setSpacing(8)
            lbl = QLabel(label_text)
            lbl.setStyleSheet("font-size: 12px;")
            row.addWidget(lbl)
            spin = QSpinBox()
            spin.setMinimum(1)
            spin.setMaximum(365)
            spin.setValue(default_days)
            spin.setSuffix(" days")
            spin.setFixedWidth(85)
            row.addWidget(spin)
            row.addStretch()
            btn = QPushButton(btn_text)
            btn.setFixedHeight(28)
            style_button_outline_warning(btn)
            btn.clicked.connect(clear_cb)
            row.addWidget(btn)
            box_age.layout().addLayout(row)
            count_lbl = QLabel("Select a timeframe to see how many entries qualify.")
            count_lbl.setStyleSheet(f"font-size: 11px; color: {P.SLATE_500}; padding: 0;")
            box_age.layout().addWidget(count_lbl)
            spin.valueChanged.connect(refresh_cb)
            return spin, btn, count_lbl

        self.spin_word_days, self.btn_clear_old_word, self.lbl_word_count = _add_age_row(
            "Stanza Word Cache not accessed in last",
            7,
            "Clear Word Cache",
            self.confirm_clear_old_word_cache,
            self.refresh_old_word_cache_count,
        )
        self.spin_model_days, self.btn_clear_old_model, self.lbl_model_count = _add_age_row(
            "Model Cache not accessed in last",
            7,
            "Clear Model Cache",
            self.confirm_clear_old_model_cache,
            self.refresh_old_model_cache_count,
        )
        self.spin_tagged_days, self.btn_clear_old_tagged, self.lbl_old_tagged_count = _add_age_row(
            "Tagged Content older than",
            30,
            "Clear Tagged Content",
            self.confirm_clear_old_tagged,
            self.refresh_old_tagged_count,
        )

        layout.addWidget(box_age)

        box_limits = gui.widgetBox(self, "Cache Limits")
        self._saved_limits = database.get_cache_limits()

        stanza_row = QHBoxLayout()
        self.chk_stanza_limit = QCheckBox("Stanza Word Cache Limit:")
        self.chk_stanza_limit.setChecked(self._saved_limits["stanza_enabled"])
        self.spin_stanza_limit = QSpinBox()
        self.spin_stanza_limit.setRange(1000, 5000000)
        self.spin_stanza_limit.setSingleStep(10000)
        self.spin_stanza_limit.setValue(self._saved_limits["stanza_limit"])
        self.spin_stanza_limit.setEnabled(self._saved_limits["stanza_enabled"])
        self.spin_stanza_limit.setFixedWidth(115)
        stanza_row.addWidget(self.chk_stanza_limit)
        stanza_row.addStretch()
        stanza_row.addWidget(self.spin_stanza_limit)
        box_limits.layout().addLayout(stanza_row)

        model_row = QHBoxLayout()
        self.chk_model_limit = QCheckBox("Model Cache Limit:")
        self.chk_model_limit.setChecked(self._saved_limits["model_enabled"])
        self.spin_model_limit = QSpinBox()
        self.spin_model_limit.setRange(1000, 5000000)
        self.spin_model_limit.setSingleStep(10000)
        self.spin_model_limit.setValue(self._saved_limits["model_limit"])
        self.spin_model_limit.setEnabled(self._saved_limits["model_enabled"])
        self.spin_model_limit.setFixedWidth(115)
        model_row.addWidget(self.chk_model_limit)
        model_row.addStretch()
        model_row.addWidget(self.spin_model_limit)
        box_limits.layout().addLayout(model_row)

        limits_btn_row = QHBoxLayout()
        limits_btn_row.addStretch()
        self.btn_limits_cancel = QPushButton("Cancel")
        self.btn_limits_cancel.setEnabled(False)
        self.btn_limits_cancel.clicked.connect(self.cancel_cache_limits)
        self.btn_limits_apply = QPushButton("Apply")
        self.btn_limits_apply.setEnabled(False)
        self.btn_limits_apply.setStyleSheet(
            f"background-color: {P.INFO}; color: white; border-radius: 4px; "
            "font-weight: 500; padding: 4px 14px;"
        )
        self.btn_limits_apply.clicked.connect(self.apply_cache_limits)
        limits_btn_row.addWidget(self.btn_limits_cancel)
        limits_btn_row.addWidget(self.btn_limits_apply)
        box_limits.layout().addLayout(limits_btn_row)

        self.chk_stanza_limit.stateChanged.connect(self._on_limits_edited)
        self.spin_stanza_limit.valueChanged.connect(self._on_limits_edited)
        self.chk_model_limit.stateChanged.connect(self._on_limits_edited)
        self.spin_model_limit.valueChanged.connect(self._on_limits_edited)

        layout.addWidget(box_limits)
        layout.addStretch()

    def update_storage_size_label(self):
        size = database.get_database_file_size()
        mb = size / (1024 * 1024)
        self.lbl_file_size.setText(f"Current Database File Size: {mb:.2f} MB")
        try:
            model_cnt, stanza_cnt = database.get_cache_table_counts()
            self.lbl_cache_stats.setText(
                f"Stanza Word Cache: {stanza_cnt:,} entries | Model Cache: {model_cnt:,} entries"
            )
        except Exception:
            self.lbl_cache_stats.setText("Cache counts unavailable.")

    def _confirm_with_vacuum_option(self, title, text):
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Question)
        box.setWindowTitle(title)
        box.setText(text)
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        box.setDefaultButton(QMessageBox.No)
        chk = QCheckBox("Defragment database (VACUUM) after data removal")
        chk.setChecked(False)
        box.setCheckBox(chk)
        return box.exec() == QMessageBox.Yes, chk.isChecked()

    def _run_vacuum_if_requested(self, do_vacuum):
        if not do_vacuum:
            return
        if self.vacuum_worker and self.vacuum_worker.isRunning():
            return
        self.main.log_activity("Starting database defragmentation (VACUUM)...")
        self.vacuum_worker = VacuumWorker()
        self.vacuum_worker.sig_done.connect(self.on_vacuum_done)
        self.vacuum_worker.sig_error.connect(self.on_vacuum_error)
        self.vacuum_worker.start()

    def on_vacuum_done(self, before, after):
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
        confirmed, do_vacuum = self._confirm_with_vacuum_option(
            "Confirm Cache Deletion",
            f"Do you want to proceed?\n\nAre you sure you want to clear {name}?\nRaw scraped articles will remain preserved in the database.",
        )
        if confirmed:
            try:
                if cache_type == "stanza":
                    database.clear_stanza_cache()
                elif cache_type == "lemmas":
                    database.clear_lemmatized_articles()
                elif cache_type == "ner":
                    database.clear_model_cache_task("NER")
                elif cache_type == "sentiment":
                    database.clear_model_cache_task(("POLARITY", "EMOTION"))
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
                QMessageBox.information(self, "Success", f"{name} cleared successfully!")
                self._run_vacuum_if_requested(do_vacuum)
            except Exception as e:
                self.main.log_activity(f"Error clearing {name}: {e}")
                QMessageBox.critical(self, "Error", f"Failed to clear {name}: {e}")

    def confirm_clear_old_word_cache(self):
        days = self.spin_word_days.value()
        confirmed, do_vacuum = self._confirm_with_vacuum_option(
            "Confirm Word Cache Deletion",
            f"Delete all Stanza Word Cache entries not accessed in the last {days} day(s)?\n\nRaw scraped articles will remain preserved.",
        )
        if not confirmed:
            return
        try:
            deleted = database.clear_stanza_cache_older_than(days)
            self.main.log_activity(f"Cleared {deleted:,} Stanza Word Cache entries older than {days} days.")
            self.update_storage_size_label()
            self.refresh_old_word_cache_count()
            if hasattr(self.main, "export_tab"):
                self.main.export_tab.refresh_export_ui()
            QMessageBox.information(self, "Done", f"Removed {deleted:,} Stanza Word Cache entries not accessed in the last {days} day(s).")
            self._run_vacuum_if_requested(do_vacuum)
        except Exception as e:
            self.main.log_activity(f"Error clearing old word cache: {e}")
            QMessageBox.critical(self, "Error", f"Failed to clear old word cache: {e}")

    def confirm_clear_old_model_cache(self):
        days = self.spin_model_days.value()
        confirmed, do_vacuum = self._confirm_with_vacuum_option(
            "Confirm Model Cache Deletion",
            f"Delete all Model Cache entries not accessed in the last {days} day(s)?\n\nRaw scraped articles will remain preserved.",
        )
        if not confirmed:
            return
        try:
            deleted = database.clear_model_cache_only_older_than(days)
            self.main.log_activity(f"Cleared {deleted:,} Model Cache entries older than {days} days.")
            self.update_storage_size_label()
            self.refresh_old_model_cache_count()
            if hasattr(self.main, "export_tab"):
                self.main.export_tab.refresh_export_ui()
            QMessageBox.information(self, "Done", f"Removed {deleted:,} Model Cache entries not accessed in the last {days} day(s).")
            self._run_vacuum_if_requested(do_vacuum)
        except Exception as e:
            self.main.log_activity(f"Error clearing old model cache: {e}")
            QMessageBox.critical(self, "Error", f"Failed to clear old model cache: {e}")

    def refresh_old_word_cache_count(self):
        days = self.spin_word_days.value()
        try:
            cnt = database.count_stanza_cache_older_than(days)
            self.lbl_word_count.setText(f"{cnt:,} entries qualify")
        except Exception:
            self.lbl_word_count.setText("Could not fetch count.")

    def refresh_old_model_cache_count(self):
        days = self.spin_model_days.value()
        try:
            cnt = database.count_model_cache_only_older_than(days)
            self.lbl_model_count.setText(f"{cnt:,} entries qualify")
        except Exception:
            self.lbl_model_count.setText("Could not fetch count.")

    def refresh_old_cache_count(self):
        self.refresh_old_word_cache_count()
        self.refresh_old_model_cache_count()

    def refresh_old_tagged_count(self):
        days = self.spin_tagged_days.value()
        try:
            cnt = database.count_tagged_articles_older_than(days)
            self.lbl_old_tagged_count.setText(f"{cnt:,} articles qualify")
        except Exception:
            self.lbl_old_tagged_count.setText("Could not fetch count.")

    def confirm_clear_old_tagged(self):
        days = self.spin_tagged_days.value()
        try:
            qualifying = database.count_tagged_articles_older_than(days)
        except Exception:
            qualifying = 0
        if qualifying == 0:
            QMessageBox.information(
                self, "Nothing to Clear",
                f"No articles older than {days} day(s) have tagged content."
            )
            return
        confirmed, do_vacuum = self._confirm_with_vacuum_option(
            "Confirm Tagged Content Cleanup",
            f"Clear lemmatized tagged content from {qualifying:,} article(s) scraped more than {days} day(s) ago?\n\n"
            "Raw scraped article text will remain preserved.",
        )
        if not confirmed:
            return
        try:
            cleared = database.clear_tagged_articles_older_than(days)
            self.main.log_activity(f"Cleared tagged_content from {cleared:,} articles older than {days} days.")
            self.update_storage_size_label()
            self.refresh_old_tagged_count()
            if hasattr(self.main, "export_tab"):
                self.main.export_tab.refresh_export_ui()
            if hasattr(self.main, "article_maintenance_tab"):
                self.main.article_maintenance_tab.loaded = False
            QMessageBox.information(
                self, "Done",
                f"Cleared tagged content from {cleared:,} article(s)."
            )
            self._run_vacuum_if_requested(do_vacuum)
        except Exception as e:
            self.main.log_activity(f"Error clearing old tagged content: {e}")
            QMessageBox.critical(self, "Error", f"Failed to clear old tagged content: {e}")

    def _on_limits_edited(self):
        self.spin_stanza_limit.setEnabled(self.chk_stanza_limit.isChecked())
        self.spin_model_limit.setEnabled(self.chk_model_limit.isChecked())
        dirty = (
            self.chk_stanza_limit.isChecked() != self._saved_limits["stanza_enabled"]
            or self.spin_stanza_limit.value() != self._saved_limits["stanza_limit"]
            or self.chk_model_limit.isChecked() != self._saved_limits["model_enabled"]
            or self.spin_model_limit.value() != self._saved_limits["model_limit"]
        )
        self.btn_limits_apply.setEnabled(dirty)
        self.btn_limits_cancel.setEnabled(dirty)

    def cancel_cache_limits(self):
        for w in (
            self.chk_stanza_limit,
            self.spin_stanza_limit,
            self.chk_model_limit,
            self.spin_model_limit,
        ):
            w.blockSignals(True)
        self.chk_stanza_limit.setChecked(self._saved_limits["stanza_enabled"])
        self.spin_stanza_limit.setValue(self._saved_limits["stanza_limit"])
        self.spin_stanza_limit.setEnabled(self._saved_limits["stanza_enabled"])
        self.chk_model_limit.setChecked(self._saved_limits["model_enabled"])
        self.spin_model_limit.setValue(self._saved_limits["model_limit"])
        self.spin_model_limit.setEnabled(self._saved_limits["model_enabled"])
        for w in (
            self.chk_stanza_limit,
            self.spin_stanza_limit,
            self.chk_model_limit,
            self.spin_model_limit,
        ):
            w.blockSignals(False)
        self.btn_limits_apply.setEnabled(False)
        self.btn_limits_cancel.setEnabled(False)

    def apply_cache_limits(self):
        new_cfg = {
            "stanza_enabled": self.chk_stanza_limit.isChecked(),
            "stanza_limit": self.spin_stanza_limit.value(),
            "model_enabled": self.chk_model_limit.isChecked(),
            "model_limit": self.spin_model_limit.value(),
        }
        try:
            model_cnt, stanza_cnt = database.get_cache_table_counts()
        except Exception:
            model_cnt, stanza_cnt = 0, 0

        excess_stanza = max(0, stanza_cnt - new_cfg["stanza_limit"]) if new_cfg["stanza_enabled"] else 0
        excess_model = max(0, model_cnt - new_cfg["model_limit"]) if new_cfg["model_enabled"] else 0

        if excess_stanza > 0 or excess_model > 0:
            parts = []
            if excess_stanza > 0:
                parts.append(f"{excess_stanza:,} Stanza word cache entries")
            if excess_model > 0:
                parts.append(f"{excess_model:,} Model cache entries")
            confirm = QMessageBox.question(
                self,
                "Confirm Cache Limit Pruning",
                "Applying these cache limits will immediately delete:\n\n- "
                + "\n- ".join(parts)
                + "\n\nOldest accessed entries will be removed. Continue?",
                QMessageBox.Yes | QMessageBox.No,
            )
            if confirm != QMessageBox.Yes:
                return

        self._saved_limits = database.save_cache_limits(new_cfg)
        deleted_stanza = database.prune_lemmas_cache() if new_cfg["stanza_enabled"] else 0
        deleted_model = database.prune_model_cache() if new_cfg["model_enabled"] else 0

        self.btn_limits_apply.setEnabled(False)
        self.btn_limits_cancel.setEnabled(False)
        self.main.log_activity(
            f"Updated cache limits (Stanza={'ON' if new_cfg['stanza_enabled'] else 'OFF'}:{new_cfg['stanza_limit']}, "
            f"Model={'ON' if new_cfg['model_enabled'] else 'OFF'}:{new_cfg['model_limit']})."
        )
        if (deleted_stanza or 0) > 0 or (deleted_model or 0) > 0:
            self.main.log_activity(
                f"Pruned {deleted_stanza or 0} Stanza and {deleted_model or 0} Model cache entries."
            )
            self.update_storage_size_label()
            self.refresh_old_cache_count()
