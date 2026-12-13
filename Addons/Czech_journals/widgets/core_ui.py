import datetime
from AnyQt.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QTextEdit, QPushButton, QLabel
from AnyQt.QtCore import Qt, pyqtSignal, QThread
from Orange.widgets.widget import OWWidget, Msg
from Addons.Czech_journals.widgets.common.style import P, style_button_primary, style_button_disabled

class CzechJournalsWidgetBase(OWWidget, openclass=True):
    class Warning(OWWidget.Warning):
        empty_corpus = Msg("Input corpus is empty.")
        missing_upstream = Msg("{}")
        state_mismatch = Msg("{}")

    class Error(OWWidget.Error):
        worker_failed = Msg("{}")

    class Information(OWWidget.Information):
        info = Msg("{}")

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
                worker.quit()
                if not worker.wait(wait_ms):
                    worker.terminate()
                    worker.wait(1000)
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
        hover = P.ACCENT_HOVER if not color_hex else bg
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

    class Error(OWWidget.Error):
        processing_error = Msg("{}")

    class Warning(OWWidget.Warning):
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
        self.activity_log_box.setStyleSheet(
            "background-color: palette(base); color: palette(text); "
            "font-family: monospace; border: 1px solid palette(mid);"
        )
        self.log_layout.addWidget(self.activity_log_box)

    def log_activity(self, message: str):
        """Safely append a timestamped message to the Activity Log from any thread."""
        timestamp = datetime.datetime.now().strftime("%H:%M:%S")
        formatted_message = f"[{timestamp}] {message}"
        self._log_signal.emit(formatted_message)

    def _append_log_text(self, text: str):
        self.activity_log_box.append(text)
        scrollbar = self.activity_log_box.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())
