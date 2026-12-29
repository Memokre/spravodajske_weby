import datetime
import html
from AnyQt.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTextEdit, QPushButton, QLabel,
    QScrollArea, QFrame, QTabWidget, QTableView,
    QHeaderView, QAbstractItemView
)
from AnyQt.QtCore import Qt, QSize, pyqtSignal, QThread, QTimer, QAbstractTableModel
from Orange.widgets.widget import OWWidget, Msg
from Orange.widgets.settings import Setting
from Addons.Czech_journals.utils.update_checker import check_addon_update_async
from Addons.Czech_journals.widgets.common.style import (
    P, style_button_primary, style_button_disabled, style_button_secondary,
    style_pill_button, build_card, style_tab_widget, make_gear_icon
)
from Addons.Czech_journals.widgets.common.schema_mapper import (
    get_mappable_slots, apply_field_mapping, SchemaMappingDialog
)

class CzechJournalsWidgetBase(OWWidget, openclass=True):
    field_mapping = Setting({}, schema_only=True)

    class Warning(OWWidget.Warning):
        empty_corpus = Msg("Input corpus is empty.")
        missing_upstream = Msg("{}")
        state_mismatch = Msg("{}")

    class Error(OWWidget.Error):
        worker_failed = Msg("{}")
        missing_upstream = Msg("{}")

    class Information(OWWidget.Information):
        info = Msg("{}")
        update_available = Msg("{}")

    corpus_requirements = {}

    def __init__(self):
        super().__init__()
        self._raw_corpus = None
        QTimer.singleShot(1500, lambda: check_addon_update_async(self))

    def apply_input_mapping(self, corpus):
        self._raw_corpus = corpus
        return apply_field_mapping(corpus, getattr(self, "field_mapping", None))

    def open_schema_mapping_dialog(self):
        raw = getattr(self, "_raw_corpus", None) or getattr(self, "corpus", None)
        if raw is None or len(raw) == 0:
            return
        slots = get_mappable_slots(getattr(self, "corpus_requirements", None))
        if not slots:
            return
        dlg = SchemaMappingDialog(raw, slots, current_mapping=getattr(self, "field_mapping", {}), parent=self)
        if dlg.exec():
            self.field_mapping = dlg.get_mapping()
            mapped = apply_field_mapping(raw, self.field_mapping)
            if hasattr(self, "set_corpus"):
                self.set_corpus(mapped)
            elif hasattr(self, "set_data"):
                self.set_data(mapped)

    def _clear_outputs(self):
        outputs_obj = getattr(self, "Outputs", None)
        if outputs_obj is None:
            return
        for attr_name in dir(outputs_obj):
            if attr_name.startswith("_"):
                continue
            signal = getattr(outputs_obj, attr_name, None)
            if signal is not None and hasattr(signal, "send"):
                signal.send(None)

    def _clear_validation_messages(self):
        self.Warning.empty_corpus.clear()
        self.Warning.missing_upstream.clear()
        self.Warning.state_mismatch.clear()
        self.Error.missing_upstream.clear()
        self.Information.info.clear()

    def validate_corpus(self, corpus=None, requirements=None, clear_on_error=True):
        from Addons.Czech_journals.utils.corpus_checks import check_corpus, corpus_capabilities

        target = getattr(self, "corpus", None) if corpus is None else corpus
        reqs = getattr(self, "corpus_requirements", {}) if requirements is None else requirements
        self._clear_validation_messages()

        if target is None:
            self._raw_corpus = None
            self._cached_caps_key = None
            self._cached_caps = None
            if clear_on_error:
                self._clear_outputs()
            return False

        if not getattr(target, "_cj_mapped", False):
            self._raw_corpus = target

        if len(target) == 0:
            self.Warning.empty_corpus()
            if hasattr(self, "log_activity"):
                self.log_activity("[C-02] Input corpus is empty (0 rows).")
            if clear_on_error:
                self._clear_outputs()
            return False

        caps_key = (id(target), len(target))
        if getattr(self, "_cached_caps_key", None) == caps_key and getattr(self, "_cached_caps", None) is not None:
            caps = self._cached_caps
        else:
            caps = corpus_capabilities(target)
            self._cached_caps_key = caps_key
            self._cached_caps = caps

        issues = check_corpus(target, reqs, caps=caps)
        errors = [w for w in issues if w.severity == "error"]
        state_warnings = [w for w in issues if w.severity == "warning" and w.check_id == "C-09"]
        other_warnings = [w for w in issues if w.severity == "warning" and w.check_id != "C-09"]
        infos = [w for w in issues if w.severity == "info"]

        def _format_bucket(bucket):
            from Addons.Czech_journals.utils.corpus_checks import CORPUS_FEATURES
            missing_widgets = []
            others = []
            for w in bucket:
                if w.check_id == "C-06" and w.feature and w.message.startswith("Use "):
                    up = CORPUS_FEATURES.get(w.feature, {}).get("upstream")
                    if up:
                        if up not in missing_widgets:
                            missing_widgets.append(up)
                    else:
                        others.append(w.message)
                else:
                    others.append(w.message)
            parts = []
            if missing_widgets:
                parts.append(f"Use {'; '.join(missing_widgets)} to get missing attributes.")
            parts.extend(others)
            return "; ".join(parts)

        if errors:
            self.Error.missing_upstream(_format_bucket(errors))
        if state_warnings:
            self.Warning.state_mismatch(_format_bucket(state_warnings))
        if other_warnings:
            self.Warning.missing_upstream(_format_bucket(other_warnings))
        if infos:
            self.Information.info(_format_bucket(infos))

        if hasattr(self, "log_activity"):
            for w in issues:
                self.log_activity(f"[{w.check_id}] {w.message}")

        if errors:
            if clear_on_error:
                self._clear_outputs()
            return False

        return True

    def progressBarSet(self, value, *args, **kwargs):
        if getattr(self, "processingState", 0) == 1:
            super().progressBarSet(value, *args, **kwargs)

    def stop_worker(self, worker_attr: str, wait_ms: int = 3000):
        worker = getattr(self, worker_attr, None)
        if worker is None:
            return
        for sig_name in (
            "progress",
            "finished",
            "error",
            "log_msg",
            "sig_progress",
            "sig_status",
            "sig_finished",
            "sig_partial_data",
            "sig_error",
            "sig_log",
        ):
            sig = getattr(worker, sig_name, None)
            if sig is not None and hasattr(sig, "disconnect"):
                try:
                    sig.disconnect()
                except Exception:
                    pass
        try:
            if hasattr(worker, "stop"):
                worker.stop()
            elif hasattr(worker, "cancel"):
                worker.cancel()
        except Exception:
            pass
        proc = getattr(worker, "process", None)
        if proc is not None:
            try:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=1.5)
                    except Exception:
                        proc.kill()
            except Exception:
                pass
        try:
            if worker.isRunning():
                if hasattr(worker, "requestInterruption"):
                    worker.requestInterruption()
                if not hasattr(self, "_dying_workers"):
                    self._dying_workers = set()
                self._dying_workers.add(worker)

                def _cleanup_dying(w=worker):
                    if hasattr(self, "_dying_workers"):
                        self._dying_workers.discard(w)
                    try:
                        w.deleteLater()
                    except Exception:
                        pass

                try:
                    QThread.finished.__get__(worker, QThread).connect(_cleanup_dying)
                except Exception:
                    try:
                        worker.finished.connect(lambda *_a: _cleanup_dying())
                    except Exception:
                        pass
                worker.quit()
        except Exception:
            pass
        setattr(self, worker_attr, None)

    def stop_all_workers(self, *attrs):
        for attr in attrs:
            self.stop_worker(attr)

    def set_partial_output_summary(self, name, partial_summary, *, id=None):
        if partial_summary is not None and getattr(partial_summary, "preview_func", None) is not None:
            from orangewidget.utils.signals import PartialSummary
            partial_summary = PartialSummary(partial_summary.summary, partial_summary.details, None)
        super().set_partial_output_summary(name, partial_summary, id=id)

    def onDeleteWidget(self):
        self._is_deleted = True
        for gen_attr in ("_run_gen", "_scrape_gen", "_query_gen"):
            if hasattr(self, gen_attr):
                setattr(self, gen_attr, getattr(self, gen_attr, 0) + 1)
        for attr, val in list(self.__dict__.items()):
            if isinstance(val, QThread):
                self.stop_worker(attr)
        super().onDeleteWidget()

    def build_action_button(self, text: str, color_hex: str = None) -> QPushButton:
        btn = QPushButton(text)
        bg = color_hex or P.ACCENT
        hover = P.ACCENT if not color_hex else bg
        style = f"""
            QPushButton {{
                background-color: {bg};
                color: white;
                font-weight: bold;
                padding: 10px;
                border: none;
                border-radius: 4px;
            }}
            QPushButton:enabled:hover {{
                background-color: {hover};
            }}
            QPushButton:disabled {{
                background-color: {P.DISABLED_BG};
                color: {P.DISABLED_FG};
                border: 1px solid {P.BORDER};
            }}
        """
        btn.setStyleSheet(style)
        return btn

    def set_action_pending(self, btn: QPushButton, text: str = "Apply Filter", font_size: int = 12):
        if btn is not None:
            btn.setEnabled(True)
            btn.setText(text)
            style_button_primary(btn, font_size=font_size)

    def set_action_applied(self, btn: QPushButton, text: str = "Applied", font_size: int = 12):
        if btn is not None:
            btn.setEnabled(False)
            btn.setText(text)
            style_button_disabled(btn, font_size=font_size)


class CzechJournalsBaseWidget(CzechJournalsWidgetBase, openclass=True):
    want_main_area = False

    class Error(CzechJournalsWidgetBase.Error):
        processing_error = Msg("{}")

    class Warning(CzechJournalsWidgetBase.Warning):
        processing_warning = Msg("{}")

    _log_signal = pyqtSignal(str)

    def __init__(self):
        super().__init__()

        mb = self.menuBar()
        if mb is not None:
            mb.setVisible(False)

        self._log_signal.connect(self._append_log_text)

        # --- Base Layout Configuration ---
        # Clear default layout padding if any
        self.controlArea.layout().setContentsMargins(8, 8, 8, 8)
        
        # Create a horizontal splitter layout
        self.main_h_layout = QHBoxLayout()
        self.controlArea.layout().addLayout(self.main_h_layout)

        # 1. Left Panel (Controls)
        self.controls_panel = QWidget()
        self.controls_layout = QVBoxLayout()
        self.controls_layout.setContentsMargins(0, 0, 8, 0)
        self.controls_panel.setLayout(self.controls_layout)
        
        # 2. Right Panel (Activity Log)
        self.log_panel = QWidget()
        self.log_layout = QVBoxLayout()
        self.log_layout.setContentsMargins(8, 0, 0, 0)
        self.log_panel.setLayout(self.log_layout)

        self.main_h_layout.addWidget(self.controls_panel, stretch=1)
        self.main_h_layout.addWidget(self.log_panel, stretch=1)

        # --- Setup Activity Log ---
        log_title = QLabel("<b>ACTIVITY LOG</b>")
        self.log_layout.addWidget(log_title)

        self.activity_log_box = QTextEdit()
        self.activity_log_box.setReadOnly(True)
        self.activity_log_box.document().setMaximumBlockCount(2000)
        self.activity_log_box.setStyleSheet(
            "background-color: palette(base); color: palette(text); "
            "font-family: monospace; border: 1px solid palette(mid);"
        )
        self.log_layout.addWidget(self.activity_log_box)

    def log_activity(self, message: str):
        """Safely append a timestamped message to the Activity Log from any thread."""
        from Addons.Czech_journals.utils.logger import get_logger
        get_logger("ui").info(str(message))
        timestamp = datetime.datetime.now().strftime("%H:%M:%S")
        formatted_message = f"[{timestamp}] {message}"
        self._log_signal.emit(formatted_message)

    def _append_log_text(self, text: str):
        self.activity_log_box.append(html.escape(str(text)))
        scrollbar = self.activity_log_box.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())


class _ActivityLogMixin:
    def _init_activity_log(self):
        self._log_signal.connect(self._append_log_text)
        self.log_panel = QWidget()
        self.log_layout = QVBoxLayout(self.log_panel)
        self.log_layout.setContentsMargins(6, 6, 6, 6)
        self.activity_log_box = QTextEdit()
        self.activity_log_box.setReadOnly(True)
        self.activity_log_box.document().setMaximumBlockCount(2000)
        self.activity_log_box.setStyleSheet(
            f"background-color: palette(base); color: palette(text); "
            f"font-family: monospace; border: 1px solid {P.SLATE_200}; border-radius: 4px;"
        )
        self.log_layout.addWidget(self.activity_log_box)

    def log_activity(self, message: str):
        from Addons.Czech_journals.utils.logger import get_logger
        get_logger("ui").info(str(message))
        timestamp = datetime.datetime.now().strftime("%H:%M:%S")
        self._log_signal.emit(f"[{timestamp}] {message}")

    def _append_log_text(self, text: str):
        self.activity_log_box.append(html.escape(str(text)))
        scrollbar = self.activity_log_box.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())


class CzechJournalsTwoColumnWidget(CzechJournalsWidgetBase, _ActivityLogMixin, openclass=True):
    want_main_area = False
    has_activity_log = True
    sidebar_min_width = 270
    sidebar_max_width = 300
    default_width = 1080
    default_height = 620
    _log_signal = pyqtSignal(str)

    class Error(CzechJournalsWidgetBase.Error):
        processing_error = Msg("{}")

    class Warning(CzechJournalsWidgetBase.Warning):
        processing_warning = Msg("{}")

    def __init__(self):
        super().__init__()
        mb = self.menuBar()
        if mb is not None:
            mb.setVisible(False)

        self.controlArea.layout().setContentsMargins(8, 8, 8, 8)
        self.main_h_layout = QHBoxLayout()
        self.main_h_layout.setSpacing(10)
        self.controlArea.layout().addLayout(self.main_h_layout)

        self.left_col = QWidget()
        self.left_col.setMinimumWidth(self.sidebar_min_width)
        self.left_col_layout = QVBoxLayout(self.left_col)
        self.left_col_layout.setContentsMargins(0, 0, 0, 0)
        self.left_col_layout.setSpacing(8)

        self.sidebar_scroll = QScrollArea()
        self.sidebar_scroll.setWidgetResizable(True)
        self.sidebar_scroll.setFrameShape(QFrame.NoFrame)
        self.sidebar_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        self.controls_panel = QWidget()
        self.controls_layout = QVBoxLayout(self.controls_panel)
        self.controls_layout.setContentsMargins(0, 0, 4, 0)
        self.controls_layout.setSpacing(8)
        self.sidebar_scroll.setWidget(self.controls_panel)
        self.left_col_layout.addWidget(self.sidebar_scroll, stretch=1)

        self.main_h_layout.addWidget(self.left_col, stretch=0)

        self.right_panel = QWidget()
        self.right_panel.setMinimumWidth(620)
        self.right_layout = QVBoxLayout(self.right_panel)
        self.right_layout.setContentsMargins(0, 0, 0, 0)
        self.right_layout.setSpacing(6)

        self.right_tabs = QTabWidget()
        style_tab_widget(self.right_tabs)
        self._tab_corner_widget = QWidget(self.right_tabs)
        corner_lay = QHBoxLayout(self._tab_corner_widget)
        corner_lay.setContentsMargins(0, 0, 4, 0)
        corner_lay.setSpacing(4)
        compact_css = (
            f"QPushButton {{ padding: 3px 10px; font-size: 11px; font-weight: bold; "
            f"color: {P.SLATE_800}; background: {P.SLATE_100}; "
            f"border: 1px solid {P.SLATE_300}; border-radius: 4px; }}"
            f"QPushButton:hover {{ background: {P.SLATE_200}; }}"
        )
        self.btn_preview_added = QPushButton("SHOW ADDED")
        style_pill_button(self.btn_preview_added, checked=True)
        self.btn_preview_added.setFixedHeight(24)
        self.btn_preview_added.toggled.connect(self._on_preview_show_added_toggled)
        self.btn_preview_all = QPushButton("ALL")
        self.btn_preview_all.setStyleSheet(compact_css)
        self.btn_preview_all.clicked.connect(self._on_preview_select_all)
        self.btn_preview_none = QPushButton("NONE")
        self.btn_preview_none.setStyleSheet(compact_css)
        self.btn_preview_none.clicked.connect(self._on_preview_clear_selection)
        corner_lay.addWidget(self.btn_preview_added)
        corner_lay.addWidget(self.btn_preview_all)
        corner_lay.addWidget(self.btn_preview_none)
        self._tab_corner_widget.setVisible(False)
        self.right_tabs.setCornerWidget(self._tab_corner_widget, Qt.TopRightCorner)
        self.right_tabs.currentChanged.connect(self._update_tab_corner_visibility)
        self.right_layout.addWidget(self.right_tabs)
        self.main_h_layout.addWidget(self.right_panel, stretch=1)

        if self.has_activity_log:
            self._init_activity_log()

        self.resize(self.default_width, self.default_height)

    def fit_sidebar_width(self):
        self.controls_panel.adjustSize()
        sb_w = self.sidebar_scroll.verticalScrollBar().sizeHint().width() or 16
        content_w = self.controls_panel.sizeHint().width() + sb_w + 8
        target_w = max(self.sidebar_min_width, min(content_w, 480))
        self.left_col.setFixedWidth(target_w)

    def showEvent(self, event):
        self.fit_sidebar_width()
        super().showEvent(event)

    def sizeHint(self):
        self.fit_sidebar_width()
        w = max(self.default_width, self.left_col.width() + 650)
        return QSize(w, self.default_height)

    def add_sidebar_card(self, title: str = None, help_text: str = None):
        card, layout = build_card(title=title, parent=self.controls_panel, help_text=help_text)
        self.controls_layout.setAlignment(Qt.AlignTop)
        self.controls_layout.addWidget(card)
        return card, layout

    def set_sidebar_action_button(self, btn: QPushButton):
        slots = get_mappable_slots(getattr(self, "corpus_requirements", None))
        if slots:
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(6)
            row.addWidget(btn, stretch=1)
            self.btn_schema_map = QPushButton("")
            self.btn_schema_map.setIcon(make_gear_icon(P.SLATE_800, size=16))
            style_button_secondary(self.btn_schema_map)
            self.btn_schema_map.setFixedSize(36, 36)
            self.btn_schema_map.setToolTip("Map incoming corpus columns to expected widget inputs")
            self.btn_schema_map.clicked.connect(self.open_schema_mapping_dialog)
            row.addWidget(self.btn_schema_map)
            self.left_col_layout.addLayout(row)
        else:
            self.left_col_layout.addWidget(btn)

    def _update_tab_corner_visibility(self, idx: int = None):
        if not hasattr(self, "_tab_corner_widget"):
            return
        w = self.right_tabs.currentWidget()
        self._tab_corner_widget.setVisible(isinstance(w, CorpusPreviewPanel))

    def _on_preview_show_added_toggled(self, checked: bool):
        for i in range(self.right_tabs.count()):
            w = self.right_tabs.widget(i)
            if isinstance(w, CorpusPreviewPanel):
                w.set_show_added_only(bool(checked))

    def _on_preview_select_all(self):
        w = self.right_tabs.currentWidget()
        if isinstance(w, CorpusPreviewPanel):
            w.select_all()

    def _on_preview_clear_selection(self):
        w = self.right_tabs.currentWidget()
        if isinstance(w, CorpusPreviewPanel):
            w.clear_selection()

    def ensure_log_tab(self, title: str = "Activity Log"):
        if not self.has_activity_log or not hasattr(self, "log_panel"):
            return
        idx = self.right_tabs.indexOf(self.log_panel)
        if idx >= 0:
            self.right_tabs.removeTab(idx)
        self.right_tabs.addTab(self.log_panel, title)
        self._update_tab_corner_visibility()

    def add_preview_tab(self, title: str = "Outputs Preview", max_rows: int = None):
        panel = CorpusPreviewPanel(parent=self.right_tabs, max_rows=max_rows)
        self.right_tabs.addTab(panel, title)
        self._update_tab_corner_visibility()
        return panel


class _CorpusPreviewTableModel(QAbstractTableModel):
    def __init__(self, parent=None, max_rows=None):
        super().__init__(parent)
        self._table = None
        self._priority_cols = []
        self._show_added_only = True
        self._vars = []
        self._row_count = 0
        self._max_rows = max_rows

    def _rebuild_columns(self):
        if self._table is None or len(self._table) == 0:
            self._vars = []
            self._row_count = 0
            return
        all_vars = list(self._table.domain.variables) + list(self._table.domain.metas)
        var_by_name = {v.name: v for v in all_vars}
        chosen = []
        for cname in (self._priority_cols or []):
            if cname in var_by_name and var_by_name[cname] not in chosen:
                chosen.append(var_by_name[cname])
        if not (self._show_added_only and chosen):
            for v in all_vars:
                if v not in chosen:
                    chosen.append(v)
        self._vars = chosen
        self._row_count = len(self._table) if self._max_rows is None else min(len(self._table), self._max_rows)

    def set_show_added_only(self, enabled: bool):
        self.beginResetModel()
        self._show_added_only = bool(enabled)
        self._rebuild_columns()
        self.endResetModel()

    def set_table(self, table, priority_cols=None):
        self.beginResetModel()
        self._table = table
        self._priority_cols = list(priority_cols or [])
        self._rebuild_columns()
        self.endResetModel()

    def rowCount(self, parent=None):
        if parent is not None and parent.isValid():
            return 0
        return self._row_count

    def columnCount(self, parent=None):
        if parent is not None and parent.isValid():
            return 0
        return len(self._vars)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role != Qt.DisplayRole:
            return None
        if orientation == Qt.Horizontal and 0 <= section < len(self._vars):
            return self._vars[section].name
        if orientation == Qt.Vertical:
            return str(section + 1)
        return None

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid() or role != Qt.DisplayRole or self._table is None:
            return None
        r = index.row()
        c = index.column()
        if not (0 <= r < self._row_count and 0 <= c < len(self._vars)):
            return None
        try:
            val = self._table[r][self._vars[c]]
            txt = "" if val is None else str(val)
        except Exception:
            txt = ""
        if len(txt) > 180:
            return txt[:177] + "..."
        return txt


class CorpusPreviewPanel(QWidget):
    def __init__(self, parent=None, max_rows=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(4)
        self._model = _CorpusPreviewTableModel(self, max_rows=max_rows)
        self.table = QTableView(self)
        self.table.setModel(self._model)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.table.setAlternatingRowColors(True)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        lay.addWidget(self.table, 1)

    def clear(self, message: str = ""):
        self._model.set_table(None)

    def set_table(self, table, priority_cols=None):
        self._model.set_table(table, priority_cols=priority_cols)

    def set_show_added_only(self, enabled: bool):
        self._model.set_show_added_only(enabled)

    def select_all(self):
        self.table.selectAll()

    def clear_selection(self):
        self.table.clearSelection()


class CzechJournalsTabbedWidget(CzechJournalsWidgetBase, _ActivityLogMixin, openclass=True):
    want_main_area = False
    has_activity_log = True
    _log_signal = pyqtSignal(str)

    class Error(CzechJournalsWidgetBase.Error):
        processing_error = Msg("{}")

    class Warning(CzechJournalsWidgetBase.Warning):
        processing_warning = Msg("{}")

    def __init__(self):
        super().__init__()
        mb = self.menuBar()
        if mb is not None:
            mb.setVisible(False)

        self.controlArea.layout().setContentsMargins(8, 8, 8, 8)
        self.main_tabs = QTabWidget()
        style_tab_widget(self.main_tabs)
        self.controlArea.layout().addWidget(self.main_tabs)

        if self.has_activity_log:
            self._init_activity_log()

    def add_tab(self, widget: QWidget, title: str):
        return self.main_tabs.addTab(widget, title)

    def ensure_log_tab(self, title: str = "Activity Log"):
        if not self.has_activity_log or not hasattr(self, "log_panel"):
            return
        idx = self.main_tabs.indexOf(self.log_panel)
        if idx >= 0:
            self.main_tabs.removeTab(idx)
        self.main_tabs.addTab(self.log_panel, title)
