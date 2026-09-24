import os
import json
from AnyQt.QtWidgets import QWidget, QVBoxLayout
from AnyQt.QtWebEngineWidgets import QWebEngineView


class UniversalDistributionDiagram(QWidget):
    DEFAULT_PALETTE = [
        "#3B82F6", "#10B981", "#F59E0B", "#EF4444",
        "#8B5CF6", "#EC4899", "#06B6D4", "#F97316",
        "#14B8A6", "#6366F1", "#84CC16", "#E11D48",
        "#0EA5E9", "#D97706", "#A855F7", "#64748B"
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.title = ""
        self.subtitle = ""
        self.segments = []
        self._html_loaded = False
        self._pending_payload = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        template_path = os.path.join(os.path.dirname(__file__), "template.html")
        with open(template_path, "r", encoding="utf-8") as f:
            html_content = f.read()

        self.webview = QWebEngineView()
        self.webview.setHtml(html_content)
        self.webview.loadFinished.connect(self._on_load_finished)
        layout.addWidget(self.webview)

        self.setMinimumHeight(160)

    def _on_load_finished(self, ok):
        if ok:
            self._html_loaded = True
            if self._pending_payload:
                self._send_to_web(self._pending_payload)
                self._pending_payload = None

    def set_data(self, title, segments_data, subtitle=""):
        self.title = title
        self.subtitle = subtitle
        if isinstance(segments_data, str):
            try:
                self.segments = json.loads(segments_data)
            except Exception:
                self.segments = []
        elif isinstance(segments_data, list):
            self.segments = segments_data
        else:
            self.segments = []

        for i, seg in enumerate(self.segments):
            if not seg.get("color"):
                seg["color"] = self.DEFAULT_PALETTE[i % len(self.DEFAULT_PALETTE)]

        payload = {
            "title": self.title,
            "subtitle": self.subtitle,
            "segments": self.segments
        }

        if self._html_loaded:
            self._send_to_web(payload)
        else:
            self._pending_payload = payload

    def _send_to_web(self, payload):
        json_data = json.dumps(payload)
        self.webview.page().runJavaScript(f"window.updateDistribution({json_data});")
