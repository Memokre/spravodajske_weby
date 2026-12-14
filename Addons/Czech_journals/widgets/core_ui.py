import datetime
import html
from AnyQt.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QTextEdit, QPushButton, QLabel
from AnyQt.QtCore import Qt, pyqtSignal, QThread, QTimer
from Orange.widgets.widget import OWWidget, Msg
from Addons.Czech_journals.utils.update_checker import check_addon_update_async
from Addons.Czech_journals.widgets.common.style import P, style_button_primary, style_button_disabled

class CzechJournalsWidgetBase(OWWidget, openclass=True):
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
        QTimer.singleShot(1500, lambda: check_addon_update_async(self))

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
            self._cached_caps_key = None
            self._cached_caps = None
            if clear_on_error:
                self._clear_outputs()
            return False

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

    def onDeleteWidget(self):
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
