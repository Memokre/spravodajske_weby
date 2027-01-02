from AnyQt.QtCore import QThread, pyqtSignal
from AnyQt.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QLabel,
    QProgressBar,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
)
from Addons.Czech_journals.utils import database


class _MigrateWorker(QThread):
    sig_log = pyqtSignal(str)
    sig_done = pyqtSignal(bool, dict, str)

    def __init__(self, src_path, include_articles, include_ner_rules, include_stanza_cache, include_model_cache):
        super().__init__()
        self.src_path = src_path
        self.include_articles = include_articles
        self.include_ner_rules = include_ner_rules
        self.include_stanza_cache = include_stanza_cache
        self.include_model_cache = include_model_cache

    def run(self):
        ok, info, err = database.migrate_db_selective(
            self.src_path,
            database.DB_PATH,
            include_articles=self.include_articles,
            include_ner_rules=self.include_ner_rules,
            include_stanza_cache=self.include_stanza_cache,
            include_model_cache=self.include_model_cache,
            progress_cb=self.sig_log.emit,
        )
        self.sig_done.emit(ok, info, err)


def run_migrate_old_db_dialog(tab):
    src_path, _ = QFileDialog.getOpenFileName(
        tab,
        "Select Old Czech Journals Database",
        database.DB_DIR,
        "SQLite Databases (*.sqlite *.db);;All Files (*)",
    )
    if not src_path:
        return
    dlg = QDialog(tab)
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

    status_dlg = QDialog(tab)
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

    tab._migrate_worker = _MigrateWorker(src_path, inc_art, inc_rules, inc_stanza, inc_model)

    def _on_log(msg):
        status_lbl.setText(msg)
        log_view.append(msg)
        tab.main.log_activity(msg)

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
            tab.main.log_activity(summary)
            try:
                database.init_db()
            except Exception:
                pass
            tab.refresh_all_async()
            for tab_attr in ("export_tab", "article_maintenance_tab", "stats_tab"):
                other = getattr(tab.main, tab_attr, None)
                if other is None:
                    continue
                if hasattr(other, "refresh_ui"):
                    other.refresh_ui()
                elif hasattr(other, "refresh_all_async"):
                    other.refresh_all_async()
                elif hasattr(other, "loaded"):
                    other.loaded = False
        else:
            renamed = info.get("renamed_to")
            tail = f"\nRenamed old DB to: {renamed}" if renamed else ""
            summary = f"Migration failed: {err}{tail}"
            status_lbl.setText("Migration failed.")
            log_view.append(summary)
            tab.main.log_activity(summary)

    tab._migrate_worker.sig_log.connect(_on_log)
    tab._migrate_worker.sig_done.connect(_on_done)
    tab._migrate_worker.start()
    status_dlg.exec()
