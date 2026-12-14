from AnyQt.QtWidgets import QWidget, QVBoxLayout
try:
    from AnyQt.QtWebEngineWidgets import QWebEnginePage
    HAVE_WEBENGINE = True
except ImportError:
    QWebEnginePage = object
    HAVE_WEBENGINE = False


class BridgeWebPage(QWebEnginePage):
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


class VisContainer(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 30, 0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "drawer") and self.drawer.isVisible():
            w = self.drawer.expanded_width if self.drawer.expanded else self.drawer.collapsed_width
            self.drawer.setGeometry(self.width() - w, 0, w, self.height())
            self.drawer.raise_()
