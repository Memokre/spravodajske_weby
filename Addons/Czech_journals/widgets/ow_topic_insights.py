import os
import sys
import json
import random
import traceback
import subprocess
import hashlib
from AnyQt.QtCore import pyqtSignal, QThread
from AnyQt.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton, 
                             QLabel, QSizePolicy, QRadioButton, QMessageBox, QTextBrowser)

from Orange.widgets import gui
from Orange.widgets.widget import OWWidget, Input
from Orange.widgets.settings import Setting
try:
    from orangecontrib.text.corpus import Corpus
except ImportError:
    Corpus = None

WIDGETS_DIR = os.path.dirname(os.path.abspath(__file__))
ADDON_ROOT = os.path.abspath(os.path.join(WIDGETS_DIR, '..'))

class InsightWorker(QThread):
    finished = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, model_config):
        super().__init__()
        self.model_config = model_config

    def run(self):
        try:
            os.makedirs(os.path.join(ADDON_ROOT, "..", "PLAYGROUND", "datadump"), exist_ok=True)
            debug_log_path = os.path.join(ADDON_ROOT, "..", "PLAYGROUND", "datadump", "insights_debug.txt")
            
            with open(debug_log_path, "w", encoding='utf-8') as f:
                f.write(f"Starting InsightWorker...\n")
                f.write(f"Model Config: {self.model_config}\n")
            
            model_name = self.model_config.get("model_name")
            model_file = self.model_config.get("model_file")
            map_file = self.model_config.get("map_file")
            
            if not model_file or not os.path.exists(model_file):
                self.error.emit(f"Invalid model file path for {model_name}")
                return

            worker_script = os.path.join(WIDGETS_DIR, "topic_insights", "topic_insights_worker.py")
            cmd = [sys.executable, worker_script, model_file, model_name, map_file]
                
            with open(debug_log_path, "a", encoding='utf-8') as f:
                f.write(f"Running Command: {' '.join(cmd)}\n")
                
            process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            stdout, stderr = process.communicate()
            
            with open(debug_log_path, "a", encoding='utf-8') as f:
                f.write(f"Return Code: {process.returncode}\n")
                f.write(f"STDOUT:\n{stdout}\n")
                f.write(f"STDERR:\n{stderr}\n")
            
            if process.returncode != 0:
                self.error.emit(f"Worker failed:\n{stderr}")
                return
                
            try:
                output = stdout.strip()
                start = output.find('[')
                end = output.rfind(']')
                if start != -1 and end != -1:
                    json_str = output[start:end+1]
                    data = json.loads(json_str)
                    self.finished.emit(data)
                else:
                    self.error.emit(f"No JSON found in stdout.\nSTDOUT:\n{stdout}")
            except Exception as e:
                self.error.emit(f"Failed to parse worker output: {str(e)}\nRaw output: {stdout}")

        except Exception as e:
            self.error.emit(traceback.format_exc())


class OWTopicInsights(OWWidget):
    name = "Topic Insights"
    description = "Topic Anatomy based on connected models."
    icon = "icons/topic_insights.svg" 
    priority = 65
    category = "Czech Journals"
    
    want_main_area = False
    resizing_enabled = True
    
    view_mode = Setting("CORPUS")

    class Inputs:
        data = Input("Corpus", Corpus, auto_summary=False) if Corpus else None
        model_config = Input("Model Config", dict, auto_summary=False)

    def __init__(self):
        super().__init__()
        self.corpus = None
        self.model_config = None
        self.worker = None
        self.current_article_idx = None
        self.global_topics = [] # Cached global topics
        
        self.resize(1100, 600)

        self.controlArea.layout().setContentsMargins(8, 8, 8, 8)
        self.main_h_layout = QHBoxLayout()
        self.controlArea.layout().addLayout(self.main_h_layout)

        # --- LEFT SIDEBAR (Controls) ---
        self.sidebar = QWidget()
        self.sidebar_layout = QVBoxLayout()
        self.sidebar_layout.setContentsMargins(0, 0, 8, 0)
        self.sidebar.setLayout(self.sidebar_layout)
        self.sidebar.setMinimumWidth(250)
        self.sidebar.setMaximumWidth(300)

        # Connect Status
        box_status = gui.widgetBox(self.sidebar, "Connection Status")
        self.lbl_corpus = QLabel("Corpus: <b>Disconnected</b>")
        self.lbl_model = QLabel("Model: <b>Disconnected</b>")
        box_status.layout().addWidget(self.lbl_corpus)
        box_status.layout().addWidget(self.lbl_model)

        # Mode Selection
        box_mode = gui.widgetBox(self.sidebar, "View Mode")
        hbox_mode = gui.hBox(box_mode)
        self.radio_corpus = QRadioButton("CORPUS Level")
        self.radio_article = QRadioButton("ARTICLE Level")
        
        if self.view_mode == "CORPUS":
            self.radio_corpus.setChecked(True)
        else:
            self.radio_article.setChecked(True)
            
        self.radio_corpus.toggled.connect(self.on_mode_changed)
        hbox_mode.layout().addWidget(self.radio_corpus)
        hbox_mode.layout().addWidget(self.radio_article)

        self.btn_random = QPushButton("Choose Random Article")
        self.btn_random.setStyleSheet("""
            QPushButton {
                background-color: #f1f5f9;
                border: 1px solid #cbd5e1;
                border-radius: 4px;
                padding: 8px;
                font-weight: bold;
                color: #334155;
            }
            QPushButton:hover { background-color: #e2e8f0; }
            QPushButton:disabled { color: #94a3b8; background-color: #f8fafc; }
        """)
        self.btn_random.clicked.connect(self.choose_random_article)
        self.btn_random.setEnabled(self.view_mode == "ARTICLE")
        self.sidebar_layout.addWidget(self.btn_random)

        self.sidebar_layout.addStretch(1)
        self.main_h_layout.addWidget(self.sidebar)

        from Addons.Czech_journals.utils.theme import get_global_css
        # --- RIGHT MAIN AREA (Native PyQt Browser) ---
        self.browser = QTextBrowser()
        self.browser.setOpenExternalLinks(False)
        self.browser.document().setDefaultStyleSheet(get_global_css())
        self.main_h_layout.addWidget(self.browser)
        self.render_empty()

    def render_empty(self, msg="Awaiting valid Model and Corpus..."):
        self.browser.setHtml(f"<h1>Topic Anatomy ({self.view_mode})</h1><p>{msg}</p>")

    def update_status(self):
        if self.corpus:
            self.lbl_corpus.setText(f"Corpus: <b style='color:green'>Connected ({len(self.corpus)} docs)</b>")
        else:
            self.lbl_corpus.setText("Corpus: <b style='color:red'>Disconnected</b>")
            
        if self.model_config and self.model_config.get("model_file"):
            name = self.model_config.get("model_name", "Unknown")
            self.lbl_model.setText(f"Model: <b style='color:green'>Connected ({name})</b>")
        else:
            self.lbl_model.setText("Model: <b style='color:red'>Disconnected</b>")
            
        if self.model_config and self.model_config.get("model_file"):
            self.fetch_global_topics()
        else:
            self.global_topics = []
            self.render_empty()

    @Inputs.data
    def set_data(self, data):
        self.corpus = data
        if self.corpus and len(self.corpus) > 0:
            if self.current_article_idx is None or self.current_article_idx >= len(self.corpus):
                self.current_article_idx = 0
        else:
            self.current_article_idx = None
        self.update_status()
        if self.global_topics:
            self.render_anatomy()

    @Inputs.model_config
    def set_model_config(self, config):
        if config != self.model_config:
            self.model_config = config
            self.global_topics = []
            self.update_status()

    def on_mode_changed(self):
        self.view_mode = "CORPUS" if self.radio_corpus.isChecked() else "ARTICLE"
        self.btn_random.setEnabled(self.view_mode == "ARTICLE")
        self.render_anatomy()

    def choose_random_article(self):
        if self.corpus and len(self.corpus) > 0:
            self.current_article_idx = random.randint(0, len(self.corpus) - 1)
            self.render_anatomy()

    def get_cache_key(self, model_file):
        if not os.path.exists(model_file):
            return None
        file_name = os.path.basename(model_file)
        mtime = os.path.getmtime(model_file)
        raw_str = f"{file_name}_{mtime}"
        return hashlib.md5(raw_str.encode('utf-8')).hexdigest()

    def get_cache_path(self):
        return os.path.abspath(os.path.join(ADDON_ROOT, "..", "PLAYGROUND", "datadump", "topic_maps_cache.json"))

    def load_cache(self):
        cache_path = self.get_cache_path()
        if os.path.exists(cache_path):
            try:
                with open(cache_path, "r", encoding='utf-8') as f:
                    return json.load(f)
            except Exception:
                return {}
        return {}

    def save_cache(self, cache_data):
        cache_path = self.get_cache_path()
        os.makedirs(os.path.dirname(cache_path), exist_ok=True)
        try:
            with open(cache_path, "w", encoding='utf-8') as f:
                json.dump(cache_data, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def fetch_global_topics(self):
        if not self.model_config or not self.model_config.get("model_file"):
            return
            
        model_file = self.model_config.get("model_file")
        cache_key = self.get_cache_key(model_file)
        
        if cache_key:
            cache = self.load_cache()
            if cache_key in cache:
                self.global_topics = cache[cache_key].get("data", [])
                self.render_anatomy()
                return

        if self.worker and self.worker.isRunning():
            self.worker.terminate()
            self.worker.wait()

        self.browser.setHtml(f"<h1>Processing Topics...</h1><p>Extracting global data from {self.model_config.get('model_name')} in the background. Please wait...</p>")

        self.worker = InsightWorker(model_config=self.model_config)
        self.worker.finished.connect(self.on_worker_finished)
        self.worker.error.connect(self.on_worker_error)
        self.worker.start()

    def on_worker_finished(self, data):
        self.global_topics = data
        
        model_file = self.model_config.get("model_file")
        if model_file:
            cache_key = self.get_cache_key(model_file)
            if cache_key:
                cache = self.load_cache()
                cache[cache_key] = {
                    "file_name": os.path.basename(model_file),
                    "last_updated": os.path.getmtime(model_file),
                    "data": data
                }
                self.save_cache(cache)
                
        self.render_anatomy()

    def render_anatomy(self):
        if not self.global_topics:
            return
            
        topics_to_render = []
        
        if self.view_mode == "CORPUS":
            topics_to_render = self.global_topics
            msg = "<p>Showing all merged topics and their most prominent keywords across the corpus.</p>"
        else:
            if not self.corpus or self.current_article_idx is None:
                self.render_empty("Please connect a Corpus to view Article-level anatomy.")
                return
                
            doc = self.corpus[self.current_article_idx]
            
            article_topics = []
            for meta in self.corpus.domain.metas:
                if meta.name == "topics_json":
                    val = doc[meta]
                    if val and not str(val) == "nan":
                        try:
                            article_topics = json.loads(str(val))
                        except:
                            pass
                    break
                    
            if not article_topics:
                self.render_empty(f"No topics found for article #{self.current_article_idx}. Did you run Topic Map Labeler on this corpus first?")
                return
                
            msg = f"<p>Showing topics and exact keywords matched in random article #{self.current_article_idx}.</p>"
            for at in article_topics:
                name = at.get("name")
                val = at.get("value", 0.0)
                for gt in self.global_topics:
                    if gt["name"] == name:
                        t_copy = gt.copy()
                        t_copy["prob"] = val
                        topics_to_render.append(t_copy)
                        break
                        
            topics_to_render.sort(key=lambda x: x.get("prob", 0), reverse=True)

        if not topics_to_render:
            self.render_empty(f"No matching topics could be rendered for this view.")
            return

        html = f"<h1>Topic Anatomy ({self.view_mode})</h1>" + msg
        html += "<table><tr><th width='30%'>Topic</th><th>Keywords</th></tr>"
        
        for topic in topics_to_render:
            bg_color = topic.get("color", "#cbd5e1")
            name = topic.get("name", "Unknown")
            prob = topic.get("prob")
            
            topic_col = f"<div class='topic-name' style='background-color: {bg_color};'>{name}</div>"
            # Only show prob if we are in ARTICLE mode
            if self.view_mode == "ARTICLE" and prob is not None:
                topic_col += f"<div class='topic-prob'>Weight: {(prob * 100):.1f}%</div>"
                
            keywords_html = ""
            for kw in topic.get("keywords", []):
                word = kw.get("word", "")
                weight = kw.get("weight", 0)
                keywords_html += f"<span class='keyword-box'>{word} <span class='keyword-weight'>({weight:.2f})</span></span>"
                
            html += f"<tr><td>{topic_col}</td><td>{keywords_html}</td></tr>"
            
        html += "</table>"
        self.browser.setHtml(html)

    def on_worker_error(self, err):
        self.browser.setHtml(f"<h1>Error Occurred</h1><pre style='color:red'>{err}</pre><p>Check PLAYGROUND/datadump/insights_debug.txt for more details.</p>")
        QMessageBox.critical(self, "Error", f"An error occurred while extracting topics.\nPlease check the UI window for details.")
