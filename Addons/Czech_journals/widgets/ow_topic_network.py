import os
import json
from AnyQt.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout
from AnyQt.QtCore import Qt, QUrl
from AnyQt.QtWebEngineWidgets import QWebEngineView, QWebEnginePage
from AnyQt.QtWebEngineCore import QWebEngineSettings
from Orange.widgets.widget import OWWidget, Input, Msg
from Orange.widgets.settings import Setting
from Orange.widgets import gui

try:
    from orangecontrib.text.corpus import Corpus
except ImportError:
    Corpus = None

from .topic_network.data_processor import generate_network_data

class NetworkWebPage(QWebEnginePage):
    def __init__(self, widget):
        super().__init__(widget)
        self.widget = widget

    def javaScriptConsoleMessage(self, level, message, lineNumber, sourceID):
        if message.startswith("ZOOM:"):
            parts = message[5:].split(",")
            if len(parts) == 3:
                try:
                    self.widget.zoom_k = float(parts[0])
                    self.widget.zoom_x = float(parts[1])
                    self.widget.zoom_y = float(parts[2])
                except ValueError:
                    pass
        else:
            super().javaScriptConsoleMessage(level, message, lineNumber, sourceID)

class OWTopicNetwork(OWWidget):
    name = "Topic Network Graph"
    help = "widgets/topic_network"
    description = "Visualizes topic co-occurrences using a force-directed network."
    icon = "icons/network_graph.svg"
    priority = 85
    
    # Settings
    probability_threshold = Setting(0.1)
    coocc_mode = Setting(0) # 0: Percentage, 1: Raw
    threshold_pct = Setting(2.0)
    threshold_raw = Setting(5)
    
    # Saved JS Viewport state
    zoom_k = Setting(1.0)
    zoom_x = Setting(0.0)
    zoom_y = Setting(0.0)
    
    class Inputs:
        data = Input("Corpus", Corpus) if Corpus else None

    class Warning(OWWidget.Warning):
        no_topics = Msg("Input Corpus lacks 'topics_json' metadata.")

    def __init__(self):
        super().__init__()
        self.corpus = None
        self._html_loaded = False
        self.network_data = {"nodes": [], "links": []}
        
        self.resize(1100, 700)
        self.mainArea.hide()
        
        self.controlArea.layout().setContentsMargins(8, 8, 8, 8)
        
        self.main_h_layout = QHBoxLayout()
        self.controlArea.layout().addLayout(self.main_h_layout)
        
        # --- LEFT SIDEBAR ---
        self.sidebar = QWidget()
        self.sidebar_layout = QVBoxLayout()
        self.sidebar_layout.setContentsMargins(0, 0, 8, 0)
        self.sidebar.setLayout(self.sidebar_layout)
        self.sidebar.setMinimumWidth(250)
        self.sidebar.setMaximumWidth(350)
        
        box_filters = gui.widgetBox(self.sidebar, "Data Settings")
        gui.doubleSpin(
            box_filters, self, "probability_threshold", 0.0, 1.0, 0.05,
            label="Topic Probability Threshold:",
            callback=self._update_network
        )
        
        box_graph = gui.widgetBox(self.sidebar, "Graph Controls")
        
        gui.radioButtons(
            box_graph, self, "coocc_mode",
            ["Percentage of Total Articles", "Raw Connection Count"],
            callback=self._on_mode_change
        )
        
        self.box_pct = gui.widgetBox(box_graph)
        self.spin_pct = gui.doubleSpin(
            self.box_pct, self, "threshold_pct", 0.0, 100.0, 0.5,
            label="Min % of Articles:",
            callback=self._on_threshold_changed
        )
        
        self.box_raw = gui.widgetBox(box_graph)
        self.spin_raw = gui.spin(
            self.box_raw, self, "threshold_raw", 1, 100000, 1,
            label="Min Co-occurrence:",
            callback=self._on_threshold_changed
        )
        
        gui.button(box_graph, self, "RESET CANVAS", callback=self._on_reset_clicked)
        
        self.sidebar_layout.addStretch()
        self.main_h_layout.addWidget(self.sidebar)
        
        # --- WEBVIEW ---
        self.webview = QWebEngineView()
        self.webpage = NetworkWebPage(self)
        self.webview.setPage(self.webpage)
        self.webview.settings().setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, True)
        self.main_h_layout.addWidget(self.webview, 1)
        
        # Initial state setup
        if self.coocc_mode == 0:
            self.box_raw.hide()
        else:
            self.box_pct.hide()

    @Inputs.data
    def set_data(self, corpus):
        self.corpus = corpus
        self.Warning.no_topics.clear()
        
        if corpus is None:
            self.network_data = {"nodes": [], "links": []}
            self._render_html()
            return
            
        domain = corpus.domain
        has_topics = any(meta.name in ["topics_json", "topics"] for meta in domain.metas)
        if not has_topics:
            self.Warning.no_topics()
            self.network_data = {"nodes": [], "links": []}
            self._render_html()
            return
            
        self._update_network()

    def _update_network(self):
        if self.corpus is None:
            return
            
        self.network_data = generate_network_data(self.corpus, self.probability_threshold)
        
        # Auto-adjust the slider's max based on data for the Raw spinbox
        links = self.network_data.get("links", [])
        if links:
            max_val = max(l["value"] for l in links)
            if max_val > 1:
                self.spin_raw.setMaximum(max_val)
            else:
                self.spin_raw.setMaximum(2)
        else:
            self.spin_raw.setMaximum(2)
            
        self._sync_thresholds()
        self._render_html()

    def _sync_thresholds(self):
        if getattr(self, '_syncing', False):
            return
        self._syncing = True
        try:
            total = len(self.corpus) if self.corpus else 1
            if self.coocc_mode == 0:
                # Mode is percent, update raw to match
                new_raw = max(1, int(round((self.threshold_pct / 100.0) * total)))
                self.threshold_raw = new_raw
            else:
                # Mode is raw, update percent to match
                new_pct = max(0.0, min(100.0, (self.threshold_raw / total) * 100.0))
                self.threshold_pct = round(new_pct, 2)
        finally:
            self._syncing = False

    def _on_mode_change(self):
        if self.coocc_mode == 0:
            self.box_pct.show()
            self.box_raw.hide()
            val = self.threshold_pct
        else:
            self.box_pct.hide()
            self.box_raw.show()
            val = self.threshold_raw
            
        if self._html_loaded:
            self.webview.page().runJavaScript(f"if (typeof updateFilter === 'function') updateFilter({self.coocc_mode}, {val});")

    def _on_threshold_changed(self):
        self._sync_thresholds()
        self._on_mode_change()

    def _on_reset_clicked(self):
        if self._html_loaded:
            self.webview.page().runJavaScript("if (typeof untangleNodes === 'function') untangleNodes();")

    def _render_html(self):
        base_dir = os.path.dirname(__file__)
        template_path = os.path.join(base_dir, "topic_network", "template.html")
        
        if not os.path.exists(template_path):
            self.webview.setHtml(f"<html><body><h2>Template missing: {template_path}</h2></body></html>")
            return
            
        with open(template_path, 'r', encoding='utf-8') as f:
            html = f.read()
            
        nodes_json = json.dumps(self.network_data["nodes"])
        links_json = json.dumps(self.network_data["links"])
        
        total_articles = len(self.corpus) if self.corpus else 1
        curr_thresh = self.threshold_pct if self.coocc_mode == 0 else self.threshold_raw
        
        html = html.replace("{{NODES_JSON}}", nodes_json)
        html = html.replace("{{LINKS_JSON}}", links_json)
        html = html.replace("{{TOTAL_ARTICLES}}", str(total_articles))
        html = html.replace("{{COOCC_MODE}}", str(self.coocc_mode))
        html = html.replace("{{CURRENT_THRESHOLD}}", str(curr_thresh))
        html = html.replace("{{ZOOM_K}}", str(self.zoom_k))
        html = html.replace("{{ZOOM_X}}", str(self.zoom_x))
        html = html.replace("{{ZOOM_Y}}", str(self.zoom_y))
        
        self.webview.setHtml(html, QUrl.fromLocalFile(base_dir + "/"))
        self._html_loaded = True
