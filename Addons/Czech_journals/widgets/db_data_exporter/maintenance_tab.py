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


class MaintenanceStatsWorker(QThread):
    sig_done = pyqtSignal(dict)

    def __init__(self, word_days, model_days, tagged_days):
        super().__init__()
        self.word_days = word_days
        self.model_days = model_days
        self.tagged_days = tagged_days

    def run(self):
        out = {}
        try:
            out["size"] = database.get_database_file_size()
        except Exception:
            out["size"] = None
        try:
            out["counts"] = database.get_cache_table_counts()
        except Exception:
            out["counts"] = None
        try:
            out["word_old"] = database.count_stanza_cache_older_than(self.word_days)
        except Exception:
            out["word_old"] = None
        try:
            out["model_old"] = database.count_model_cache_only_older_than(self.model_days)
        except Exception:
            out["model_old"] = None
        try:
            out["tagged_old"] = database.count_tagged_articles_older_than(self.tagged_days)
        except Exception:
            out["tagged_old"] = None
        self.sig_done.emit(out)


class MaintenanceActionWorker(QThread):
    sig_done = pyqtSignal(str, object)
    sig_error = pyqtSignal(str, str)

    def __init__(self, action, payload=None):
        super().__init__()
        self.action = action
        self.payload = payload

    def run(self):
        try:
            if self.action == "clear_type":
                ct = self.payload
                if ct == "stanza":
                    database.clear_stanza_cache()
                elif ct == "lemmas":
                    database.clear_lemmatized_articles()
                elif ct == "ner":
                    database.clear_model_cache_task("NER")
                elif ct == "sentiment":
                    database.clear_model_cache_task(("POLARITY", "EMOTION"))
                elif ct == "entity_sentiment":
                    database.clear_entity_sentiment_cache()
                elif ct == "topic":
                    database.clear_topic_cache()
                elif ct == "insights":
                    database.clear_insights_cache()
                elif ct == "ner_rules":
                    database.clear_ner_cleaner_rules()
                elif ct == "themes":
                    database.clear_theme_cache()
                elif ct == "all_models":
                    database.clear_model_cache_task()
                elif ct == "all":
                    database.clear_all_caches()
                self.sig_done.emit(self.action, ct)
            elif self.action == "clear_old_word":
                deleted = database.clear_stanza_cache_older_than(self.payload)
                self.sig_done.emit(self.action, deleted)
            elif self.action == "clear_old_model":
                deleted = database.clear_model_cache_only_older_than(self.payload)
                self.sig_done.emit(self.action, deleted)
            elif self.action == "count_old_tagged":
                qualifying = database.count_tagged_articles_older_than(self.payload)
                self.sig_done.emit(self.action, qualifying)
            elif self.action == "clear_old_tagged":
                cleared = database.clear_tagged_articles_older_than(self.payload)
                self.sig_done.emit(self.action, cleared)
            elif self.action == "check_limits":
                model_cnt, stanza_cnt = database.get_cache_table_counts()
                self.sig_done.emit(self.action, (model_cnt, stanza_cnt))
            elif self.action == "apply_limits":
                new_cfg = self.payload
                saved = database.save_cache_limits(new_cfg)
                deleted_stanza = database.prune_lemmas_cache() if new_cfg["stanza_enabled"] else 0
                deleted_model = database.prune_model_cache() if new_cfg["model_enabled"] else 0
                self.sig_done.emit(self.action, (saved, deleted_stanza, deleted_model, new_cfg))
        except Exception as e:
            self.sig_error.emit(self.action, str(e))


class MaintenanceTab(QWidget):
    def __init__(self, parent_tab, main_widget):
        super().__init__(parent_tab)
        self.main = main_widget
        self.vacuum_worker = None
        self.stats_worker = None
        self.clear_worker = None
        self.loaded = False

        layout = QVBoxLayout()
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(6)
        self.setLayout(layout)

        box_size = gui.widgetBox(self, "Database Storage")
        size_row = QHBoxLayout()
        self.lbl_file_size = QLabel("Current Database File Size: Calculating...")
        self.lbl_file_size.setStyleSheet(f"font-size: 13px; font-weight: bold; color: {P.SLATE_800};")
        size_row.addWidget(self.lbl_file_size, 1)

        self.btn_migrate_db = QPushButton("Migrate")
        self.btn_migrate_db.setFixedHeight(28)
        self.btn_migrate_db.setFixedWidth(90)
        self.btn_migrate_db.setStyleSheet(f"background-color: {P.SLATE_100}; border: 1px solid {P.SLATE_300}; border-radius: 4px; font-weight: 500;")
        self.btn_migrate_db.clicked.connect(self.prompt_migrate_old_db)
        size_row.addWidget(self.btn_migrate_db)
        box_size.layout().addLayout(size_row)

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

    def refresh_all_async(self):
        if self.stats_worker is not None and self.stats_worker.isRunning():
            return
        self.stats_worker = MaintenanceStatsWorker(
            self.spin_word_days.value(),
            self.spin_model_days.value(),
            self.spin_tagged_days.value(),
        )
        self.stats_worker.sig_done.connect(self._on_stats_loaded)
        self.stats_worker.start()

    def _on_stats_loaded(self, out):
        self.loaded = True
        size = out.get("size")
        if size is not None:
            mb = size / (1024 * 1024)
            self.lbl_file_size.setText(f"Current Database File Size: {mb:.2f} MB")
        counts = out.get("counts")
        if counts is not None:
            model_cnt, stanza_cnt = counts
            self.lbl_cache_stats.setText(
                f"Stanza Word Cache: {stanza_cnt:,} entries | Model Cache: {model_cnt:,} entries"
            )
        else:
            self.lbl_cache_stats.setText("Cache counts unavailable.")
        word_old = out.get("word_old")
        self.lbl_word_count.setText(f"{word_old:,} entries qualify" if word_old is not None else "Could not fetch count.")
        model_old = out.get("model_old")
        self.lbl_model_count.setText(f"{model_old:,} entries qualify" if model_old is not None else "Could not fetch count.")
        tagged_old = out.get("tagged_old")
        self.lbl_old_tagged_count.setText(f"{tagged_old:,} articles qualify" if tagged_old is not None else "Could not fetch count.")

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

    def stop_workers(self):
        for attr in ("vacuum_worker", "clear_worker", "stats_worker"):
            w = getattr(self, attr, None)
            if w is not None and w.isRunning():
                if not hasattr(self, "_dying_workers"):
                    self._dying_workers = set()
                self._dying_workers.add(w)
                try:
                    QThread.finished.__get__(w, QThread).connect(
                        lambda wk=w: (self._dying_workers.discard(wk), wk.deleteLater())
                    )
                except Exception:
                    pass
                w.quit()
            setattr(self, attr, None)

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

    def _start_action_worker(self, action, payload, on_done, on_error=None):
        if self.clear_worker is not None and self.clear_worker.isRunning():
            return
        self.clear_worker = MaintenanceActionWorker(action, payload)
        self.clear_worker.sig_done.connect(on_done)
        if on_error is not None:
            self.clear_worker.sig_error.connect(on_error)
        else:
            self.clear_worker.sig_error.connect(lambda _act, err: self.main.log_activity(f"Maintenance error: {err}"))
        self.clear_worker.start()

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
            self._start_action_worker(
                "clear_type",
                cache_type,
                lambda _act, _res, nm=name, vac=do_vacuum: self._on_cache_type_cleared(nm, vac),
                lambda _act, err, nm=name: self._on_action_error(f"clear {nm}", err),
            )

    def _on_cache_type_cleared(self, name, do_vacuum):
        self.main.log_activity(f"Successfully cleared: {name}")
        self.refresh_all_async()
        if hasattr(self.main, "export_tab"):
            self.main.export_tab.refresh_export_ui()
        QMessageBox.information(self, "Success", f"{name} cleared successfully!")
        self._run_vacuum_if_requested(do_vacuum)

    def _on_action_error(self, label, err):
        self.main.log_activity(f"Error {label}: {err}")
        QMessageBox.critical(self, "Error", f"Failed to {label}: {err}")

    def confirm_clear_old_word_cache(self):
        days = self.spin_word_days.value()
        confirmed, do_vacuum = self._confirm_with_vacuum_option(
            "Confirm Word Cache Deletion",
            f"Delete all Stanza Word Cache entries not accessed in the last {days} day(s)?\n\nRaw scraped articles will remain preserved.",
        )
        if not confirmed:
            return
        self._start_action_worker(
            "clear_old_word",
            days,
            lambda _act, deleted, d=days, vac=do_vacuum: self._on_old_word_cleared(deleted, d, vac),
            lambda _act, err: self._on_action_error("clear old word cache", err),
        )

    def _on_old_word_cleared(self, deleted, days, do_vacuum):
        self.main.log_activity(f"Cleared {deleted:,} Stanza Word Cache entries older than {days} days.")
        self.refresh_all_async()
        if hasattr(self.main, "export_tab"):
            self.main.export_tab.refresh_export_ui()
        QMessageBox.information(self, "Done", f"Removed {deleted:,} Stanza Word Cache entries not accessed in the last {days} day(s).")
        self._run_vacuum_if_requested(do_vacuum)

    def confirm_clear_old_model_cache(self):
        days = self.spin_model_days.value()
        confirmed, do_vacuum = self._confirm_with_vacuum_option(
            "Confirm Model Cache Deletion",
            f"Delete all Model Cache entries not accessed in the last {days} day(s)?\n\nRaw scraped articles will remain preserved.",
        )
        if not confirmed:
            return
        self._start_action_worker(
            "clear_old_model",
            days,
            lambda _act, deleted, d=days, vac=do_vacuum: self._on_old_model_cleared(deleted, d, vac),
            lambda _act, err: self._on_action_error("clear old model cache", err),
        )

    def _on_old_model_cleared(self, deleted, days, do_vacuum):
        self.main.log_activity(f"Cleared {deleted:,} Model Cache entries older than {days} days.")
        self.refresh_all_async()
        if hasattr(self.main, "export_tab"):
            self.main.export_tab.refresh_export_ui()
        QMessageBox.information(self, "Done", f"Removed {deleted:,} Model Cache entries not accessed in the last {days} day(s).")
        self._run_vacuum_if_requested(do_vacuum)

    def refresh_old_word_cache_count(self):
        self.refresh_all_async()

    def refresh_old_model_cache_count(self):
        self.refresh_all_async()

    def refresh_old_cache_count(self):
        self.refresh_all_async()

    def refresh_old_tagged_count(self):
        self.refresh_all_async()

    def confirm_clear_old_tagged(self):
        days = self.spin_tagged_days.value()
        self._start_action_worker(
            "count_old_tagged",
            days,
            lambda _act, qualifying, d=days: self._on_old_tagged_counted(qualifying, d),
            lambda _act, err: self._on_action_error("count old tagged content", err),
        )

    def _on_old_tagged_counted(self, qualifying, days):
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
        self._start_action_worker(
            "clear_old_tagged",
            days,
            lambda _act, cleared, d=days, vac=do_vacuum: self._on_old_tagged_cleared(cleared, d, vac),
            lambda _act, err: self._on_action_error("clear old tagged content", err),
        )

    def _on_old_tagged_cleared(self, cleared, days, do_vacuum):
        self.main.log_activity(f"Cleared tagged_content from {cleared:,} articles older than {days} days.")
        self.refresh_all_async()
        if hasattr(self.main, "export_tab"):
            self.main.export_tab.refresh_export_ui()
        if hasattr(self.main, "article_maintenance_tab"):
            self.main.article_maintenance_tab.loaded = False
        QMessageBox.information(
            self, "Done",
            f"Cleared tagged content from {cleared:,} article(s)."
        )
        self._run_vacuum_if_requested(do_vacuum)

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
        self._start_action_worker(
            "check_limits",
            new_cfg,
            lambda _act, counts, cfg=new_cfg: self._on_limits_checked(counts, cfg),
        )

    def _on_limits_checked(self, counts, new_cfg):
        model_cnt, stanza_cnt = counts if counts else (0, 0)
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

        self._start_action_worker(
            "apply_limits",
            new_cfg,
            lambda _act, res: self._on_limits_applied(*res),
        )

    def _on_limits_applied(self, saved, deleted_stanza, deleted_model, new_cfg):
        self._saved_limits = saved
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
            self.refresh_all_async()

    def prompt_migrate_old_db(self):
        from AnyQt.QtWidgets import QFileDialog, QDialog, QDialogButtonBox, QProgressBar, QTextEdit
        src_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Old Czech Journals Database",
            database.DB_DIR,
            "SQLite Databases (*.sqlite *.db);;All Files (*)",
        )
        if not src_path:
            return
        dlg = QDialog(self)
        dlg.setWindowTitle("Migrate Database")
        dlg.setMinimumWidth(400)
        dlay = QVBoxLayout(dlg)
        info_lbl = QLabel(
            f"<b>Source:</b> {src_path}<br><b>Target:</b> {database.DB_PATH}<br><br>"
            "Select which data to migrate (if migration fails, the source file is renamed with <code>_old</code>):"
        )
        info_lbl.setWordWrap(True)
        dlay.addWidget(info_lbl)

        chk_articles = QCheckBox("Articles")
        chk_articles.setChecked(True)
        chk_rules = QCheckBox("NER Cleaner Rules")
        chk_rules.setChecked(True)
        chk_stanza = QCheckBox("Stanza Word Cache")
        chk_stanza.setChecked(False)
        chk_model = QCheckBox("Model Cache")
        chk_model.setChecked(False)
        for chk in (chk_articles, chk_rules, chk_stanza, chk_model):
            dlay.addWidget(chk)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        dlay.addWidget(buttons)

        if dlg.exec() != QDialog.Accepted:
            return
        inc_art = chk_articles.isChecked()
        inc_rules = chk_rules.isChecked()
        inc_stanza = chk_stanza.isChecked()
        inc_model = chk_model.isChecked()
        if not any((inc_art, inc_rules, inc_stanza, inc_model)):
            return

        status_dlg = QDialog(self)
        status_dlg.setWindowTitle("Database Migration Progress")
        status_dlg.setMinimumSize(500, 320)
        slay = QVBoxLayout(status_dlg)
        status_lbl = QLabel("Starting migration...")
        slay.addWidget(status_lbl)
        pbar = QProgressBar()
        pbar.setRange(0, 0)
        slay.addWidget(pbar)
        log_view = QTextEdit()
        log_view.setReadOnly(True)
        slay.addWidget(log_view, 1)
        close_btn = QPushButton("Close")
        close_btn.setEnabled(False)
        close_btn.clicked.connect(status_dlg.accept)
        slay.addWidget(close_btn)

        class _MigrateWorker(QThread):
            sig_log = pyqtSignal(str)
            sig_done = pyqtSignal(bool, dict, str)

            def run(self_w):
                ok, info, err = database.migrate_db_selective(
                    src_path,
                    database.DB_PATH,
                    include_articles=inc_art,
                    include_ner_rules=inc_rules,
                    include_stanza_cache=inc_stanza,
                    include_model_cache=inc_model,
                    progress_cb=self_w.sig_log.emit,
                )
                self_w.sig_done.emit(ok, info, err)

        self._migrate_worker = _MigrateWorker()

        def _on_log(msg):
            status_lbl.setText(msg)
            log_view.append(msg)
            self.main.log_activity(msg)

        def _on_done(ok, info, err):
            pbar.setRange(0, 1)
            pbar.setValue(1)
            close_btn.setEnabled(True)
            if ok:
                parts = []
                if inc_art:
                    parts.append(f"{info.get('articles', 0)} article(s)")
                if inc_rules:
                    parts.append(f"{info.get('rules', 0)} NER rule(s)")
                if inc_stanza:
                    parts.append(f"{info.get('stanza_cache', 0)} Stanza cache row(s)")
                if inc_model:
                    parts.append(f"{info.get('model_cache', 0)} Model cache row(s)")
                summary = "Done. Migrated " + ", ".join(parts) + "."
                status_lbl.setText(summary)
                log_view.append(summary)
                self.main.log_activity(summary)
                try:
                    database.init_db()
                except Exception:
                    pass
                self.refresh_all_async()
                for tab_attr in ("export_tab", "article_maintenance_tab", "stats_tab"):
                    tab = getattr(self.main, tab_attr, None)
                    if tab is None:
                        continue
                    if hasattr(tab, "refresh_ui"):
                        tab.refresh_ui()
                    elif hasattr(tab, "refresh_all_async"):
                        tab.refresh_all_async()
                    elif hasattr(tab, "loaded"):
                        tab.loaded = False
            else:
                renamed = info.get("renamed_to")
                tail = f"\nRenamed old DB to: {renamed}" if renamed else ""
                summary = f"Migration failed: {err}{tail}"
                status_lbl.setText("Migration failed.")
                log_view.append(summary)
                self.main.log_activity(summary)

        self._migrate_worker.sig_log.connect(_on_log)
        self._migrate_worker.sig_done.connect(_on_done)
        self._migrate_worker.start()
        status_dlg.exec()
