import os
import json
import urllib.parse
from AnyQt.QtCore import pyqtSignal
from AnyQt.QtWidgets import QWidget, QVBoxLayout
from AnyQt.QtWebEngineWidgets import QWebEngineView, QWebEnginePage


class _DistributionWebPage(QWebEnginePage):
    def __init__(self, parent=None, on_bridge_url=None):
        super().__init__(parent)
        self._on_bridge_url = on_bridge_url

    def acceptNavigationRequest(self, url, nav_type, is_main_frame):
        url_str = url.toString()
        if url_str.startswith("bridge://"):
            if self._on_bridge_url:
                self._on_bridge_url(url_str)
            return False
        return super().acceptNavigationRequest(url, nav_type, is_main_frame)


class UniversalDistributionDiagram(QWidget):
    selectionChanged = pyqtSignal(list)

    DEFAULT_PALETTE = [
        "#3B82F6", "#10B981", "#F59E0B", "#EF4444",
        "#8B5CF6", "#EC4899", "#06B6D4", "#F97316",
        "#14B8A6", "#6366F1", "#84CC16", "#E11D48",
        "#0EA5E9", "#D97706", "#A855F7", "#64748B",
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
        self._page = _DistributionWebPage(self.webview, on_bridge_url=self._handle_bridge_url)
        self.webview.setPage(self._page)
        self.webview.setHtml(html_content)
        self.webview.loadFinished.connect(self._on_load_finished)
        layout.addWidget(self.webview)

        self.setMinimumHeight(160)

    def _handle_bridge_url(self, url_str):
        try:
            parsed = urllib.parse.urlparse(url_str)
            if parsed.netloc == "selection":
                params = urllib.parse.parse_qs(parsed.query)
                raw = params.get("names", ["[]"])[0]
                names = json.loads(urllib.parse.unquote(raw))
                if isinstance(names, list):
                    self.selectionChanged.emit(names)
        except Exception:
            pass

    def _on_load_finished(self, ok):
        if ok:
            self._html_loaded = True
            if self._pending_payload:
                self._send_to_web(self._pending_payload)
                self._pending_payload = None

    def set_data(self, title, segments_data, subtitle="", selected_names=None):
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

        web_segments = []
        for i, seg in enumerate(self.segments):
            color = seg.get("color") or self.DEFAULT_PALETTE[i % len(self.DEFAULT_PALETTE)]
            seg["color"] = color
            web_seg = {
                "name": seg.get("name", ""),
                "value": seg.get("value", 0.0),
                "color": color,
            }
            if "count" in seg and seg["count"] is not None:
                web_seg["count"] = seg["count"]
            web_segments.append(web_seg)

        payload = {
            "title": self.title,
            "subtitle": self.subtitle,
            "segments": web_segments,
            "selected": list(selected_names) if selected_names else [],
        }

        if self._html_loaded:
            self._send_to_web(payload)
        else:
            self._pending_payload = payload

    def set_selection(self, names):
        if self._html_loaded:
            json_names = json.dumps(list(names) if names else [])
            self.webview.page().runJavaScript(f"if (window.setSelection) window.setSelection({json_names});")

    def _send_to_web(self, payload):
        json_data = json.dumps(payload)
        self.webview.page().runJavaScript(f"window.updateDistribution({json_data});")
