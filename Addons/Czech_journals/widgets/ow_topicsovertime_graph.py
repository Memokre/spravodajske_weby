import json
import os
from AnyQt.QtWidgets import QVBoxLayout, QHBoxLayout, QScrollArea, QFrame, QLabel, QWidget
from AnyQt.QtCore import Qt
from AnyQt.QtWebEngineWidgets import QWebEngineView
from Orange.widgets.widget import OWWidget, Input, Msg
from Orange.widgets.settings import Setting
from Orange.widgets import gui

from .topicsovertime_graph.data_processor import process_corpus

try:
    from orangecontrib.text.corpus import Corpus
except ImportError:
    Corpus = None

class OWTopicsOvertimeGraph(OWWidget):
    name = "Topics Over Time Visual"
    help = "widgets/topicsovertime_graph"
    description = "Visualize topic probability distribution over time."
    icon = "icons/topic_trends.svg" 
    priority = 80
    
    # --- Settings ---
    time_mode = Setting(1)
    use_dominant_topic = Setting(True)
    remove_empty = Setting(True)
    normalize_days = Setting(True)
    
    class Warning(OWWidget.Warning):
        no_topics = Msg("Input Corpus lacks 'TOPICS' metadata.")
        no_date = Msg("Input Corpus lacks a recognizable date metadata (e.g., 'published', 'date').")

    class Inputs:
        corpus = Input("Corpus", Corpus) if Corpus else None
        
    def __init__(self):
        super().__init__()
        self.corpus = None
        self._html_loaded = False
        self.chart_data = {"topics": [], "hourly": [], "daily": [], "weekly": []}
        
        self.resize(1100, 600)
        self.mainArea.hide()
        
        self.controlArea.layout().setContentsMargins(8, 8, 8, 8)
        
        self.main_h_layout = QHBoxLayout()
        self.controlArea.layout().addLayout(self.main_h_layout)
        
        # --- LEFT SIDEBAR (Controls) ---
        self.sidebar = QWidget()
        self.sidebar_layout = QVBoxLayout()
        self.sidebar_layout.setContentsMargins(0, 0, 8, 0)
        self.sidebar.setLayout(self.sidebar_layout)
        self.sidebar.setMinimumWidth(250)
        self.sidebar.setMaximumWidth(350)
        
        # --- Time Window Control ---
        box_time = gui.widgetBox(self.sidebar, "Time Window", orientation=Qt.Horizontal)
        gui.radioButtons(
            box_time, self, "time_mode",
            btnLabels=["Daily", "Weekly"],
            orientation=Qt.Horizontal,
            callback=self._update_chart
        )
        
        # --- Filters ---
        box_filters = gui.widgetBox(self.sidebar, "Filters")
        gui.checkBox(
            box_filters, self, "use_dominant_topic",
            "Use dominant topic as label",
            callback=self._on_filter_changed
        )
        gui.checkBox(
            box_filters, self, "remove_empty",
            "Remove empty time frames",
            callback=self._on_filter_changed
        )
        gui.checkBox(
            box_filters, self, "normalize_days",
            "Normalize to 100%",
            callback=self._on_filter_changed
        )
        
        # --- Legend List ---
        box_legend = gui.widgetBox(self.sidebar, "Tracked Topics")
        self.legend_layout = QVBoxLayout()
        
        # Make legend scrollable
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        
        legend_container = QWidget()
        legend_container.setLayout(self.legend_layout)
        scroll.setWidget(legend_container)
        box_legend.layout().addWidget(scroll)

        self.main_h_layout.addWidget(self.sidebar)

        # --- MAIN AREA (Visualization) ---
        # Load HTML Template
        template_path = os.path.join(os.path.dirname(__file__), "topicsovertime_graph", "template.html")
        
        with open(template_path, 'r', encoding='utf-8') as f:
            html_content = f.read()
            
        self.webview = QWebEngineView()
        self.webview.setHtml(html_content)
        self.webview.loadFinished.connect(self._on_load_finished)
        
        self.main_h_layout.addWidget(self.webview)
        
    def _on_load_finished(self, ok):
        if ok:
            self._html_loaded = True
            self._update_chart()
            
    @Inputs.corpus
    def set_corpus(self, corpus):
        self.corpus = corpus
        self._reprocess_data()
        
    def _on_filter_changed(self):
        self._reprocess_data()
        
    def _reprocess_data(self):
        self.Warning.clear()
        
        if not self.corpus:
            self.chart_data = {"topics": [], "hourly": [], "daily": [], "weekly": []}
            self._update_chart()
            return
            
        all_vars = self.corpus.domain.variables + self.corpus.domain.metas
        
        topics_var = next((v for v in all_vars if v.name in ("TOPICS", "topics_json", "topics")), None)
        if not topics_var:
            self.Warning.add_message("Missing 'TOPICS' variable in corpus.")
            self.chart_data = {"topics": [], "hourly": [], "daily": [], "weekly": []}
            self._update_chart()
            return
            
        date_candidates = ["published", "date", "datum", "čas", "time", "created"]
        date_var = None
        for v in all_vars:
            if any(cand in v.name.lower() for cand in date_candidates):
                date_var = v
                break
                
        if not date_var:
            self.Warning.add_message("Missing date variable in corpus.")
            self.chart_data = {"topics": [], "hourly": [], "daily": [], "weekly": []}
            self._update_chart()
            return
            
        # Extract data using the helper module
        self.chart_data = process_corpus(
            self.corpus, topics_var, date_var, 
            use_dominant=self.use_dominant_topic,
            remove_empty=getattr(self, 'remove_empty', True),
            normalize=getattr(self, 'normalize_days', True)
        )
        self._update_chart()
        
    def _update_chart(self):
        if self._html_loaded and hasattr(self, 'chart_data'):
            import json
            # Update Python Legend
            self._clear_legend()
            
            topics = self.chart_data.get("topics", [])
            for t in topics:
                row = QWidget()
                row_layout = QHBoxLayout(row)
                row_layout.setContentsMargins(4, 4, 4, 4)
                
                color_box = QLabel()
                color_box.setFixedSize(12, 12)
                color_box.setStyleSheet(f"background-color: {t['color']}; border-radius: 6px;")
                row_layout.addWidget(color_box)
                
                label = QLabel(t['name'])
                label.setToolTip(t['name'])
                row_layout.addWidget(label)
                
                row_layout.addStretch()
                self.legend_layout.addWidget(row)
                
            self.legend_layout.addStretch()
            
            # Send to Webview
            json_data = json.dumps(self.chart_data)
            mode_str = "weekly" if self.time_mode == 1 else "daily"
            self.webview.page().runJavaScript(f"if (window.updateData) window.updateData({json_data}, '{mode_str}');")

    def _clear_legend(self):
        while self.legend_layout.count():
            item = self.legend_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

if __name__ == "__main__":
    from AnyQt.QtWidgets import QApplication
    import sys
    app = QApplication(sys.argv)
    ow = OWTopicsOvertimeGraph()
    ow.show()
    sys.exit(app.exec())
