import os
import sys
import json
import random
import re
import traceback
import subprocess
import hashlib
from AnyQt.QtCore import pyqtSignal, QThread, Qt
from AnyQt.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton, 
                             QLabel, QSizePolicy, QRadioButton, QMessageBox, 
                             QTextBrowser, QListWidget, QListWidgetItem)

from Orange.widgets import gui
from Orange.widgets.widget import OWWidget, Input, Output
from Orange.widgets.settings import Setting
from Orange.data import Table, Domain, StringVariable, ContinuousVariable
import numpy as np
try:
    from orangecontrib.text.corpus import Corpus
except ImportError:
    Corpus = None

WIDGETS_DIR = os.path.dirname(os.path.abspath(__file__))
ADDON_ROOT = os.path.abspath(os.path.join(WIDGETS_DIR, '..'))

class InsightWorker(QThread):
    finished = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, model_config, top_words_limit=30):
        super().__init__()
        self.model_config = model_config
        self.top_words_limit = top_words_limit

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
            map_mode = self.model_config.get("map_mode", 1)
        cmd = [sys.executable, worker_script, model_file, model_name, map_file, str(self.top_words_limit), str(map_mode)]
                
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


def compute_corpus_matching(corpus, global_topics, use_weighted=True):
    if not corpus or not global_topics or len(corpus) == 0:
        return global_topics
        
    topic_kw_map = {}
    topic_word_counts = {}
    
    for gt in global_topics:
        tname = gt.get("name")
        if not tname:
            continue
        kw_map = {}
        for kw in gt.get("keywords", []):
            orig_word = kw.get("word", "")
            if orig_word:
                kw_map[orig_word.lower()] = orig_word
        topic_kw_map[tname] = kw_map
        topic_word_counts[tname] = {w: 0.0 for w in kw_map.values()}
        
    meta_names = [m.name for m in corpus.domain.metas]
    filtered_idx = meta_names.index("filtered_content") if "filtered_content" in meta_names else -1
    full_idx = meta_names.index("full_content") if "full_content" in meta_names else -1
    topics_meta_idx = -1
    for cand in ("TOPICS", "topics_json", "topics"):
        if cand in meta_names:
            topics_meta_idx = meta_names.index(cand)
            break
    string_vars = [var for var in corpus.domain.variables + corpus.domain.metas if var.is_string]
    
    tokens_list = getattr(corpus, 'tokens', None)
    documents = getattr(corpus, 'documents', None)
    total = len(corpus)
    
    for i in range(total):
        tokens = []
        if filtered_idx >= 0:
            val = corpus.metas[i, filtered_idx]
            if val and not (isinstance(val, float) and np.isnan(val)):
                tokens = re.findall(r'\w+', str(val).lower())
        if not tokens and full_idx >= 0:
            val = corpus.metas[i, full_idx]
            if val and not (isinstance(val, float) and np.isnan(val)):
                tokens = re.findall(r'\w+', str(val).lower())
        if not tokens:
            if tokens_list is not None and len(tokens_list) > i and tokens_list[i]:
                tokens = [str(t).lower() for t in tokens_list[i]]
            elif documents is not None and len(documents) > i and documents[i]:
                tokens = re.findall(r'\w+', str(documents[i]).lower())
            else:
                parts = []
                for var in string_vars:
                    v = corpus[i][var]
                    if v and not (isinstance(v, float) and np.isnan(v)):
                        parts.append(str(v))
                if parts:
                    tokens = re.findall(r'\w+', " ".join(parts).lower())
                    
        if not tokens:
            continue
            
        doc_topics = {}
        if topics_meta_idx >= 0:
            val = corpus.metas[i, topics_meta_idx]
            if val and not (isinstance(val, float) and np.isnan(val)):
                try:
                    parsed_topics = json.loads(str(val))
                    if use_weighted:
                        for t in parsed_topics:
                            doc_topics[t.get("name")] = float(t.get("value", 0.0))
                    else:
                        if parsed_topics:
                            best_t = max(parsed_topics, key=lambda x: float(x.get("value", 0.0)))
                            doc_topics[best_t.get("name")] = 1.0
                except Exception:
                    pass
                    
        if not doc_topics:
            for gt in global_topics:
                doc_topics[gt.get("name")] = 1.0
                
        token_counts = {}
        for token in tokens:
            token_counts[token] = token_counts.get(token, 0) + 1
            
        for tname, tweight in doc_topics.items():
            if tname not in topic_kw_map or tweight <= 0:
                continue
            kw_map = topic_kw_map[tname]
            for token, count in token_counts.items():
                if token in kw_map:
                    orig_w = kw_map[token]
                    topic_word_counts[tname][orig_w] += count * tweight
                    
    out_topics = []
    for gt in global_topics:
        tname = gt.get("name")
        if not tname:
            continue
        counts = topic_word_counts.get(tname, {})
        new_kws = []
        for kw in gt.get("keywords", []):
            orig_w = kw["word"]
            c = counts.get(orig_w, 0.0)
            new_kws.append({"word": orig_w, "weight": c})
        new_kws.sort(key=lambda x: x["weight"], reverse=True)
        new_gt = gt.copy()
        new_gt["keywords"] = new_kws
        out_topics.append(new_gt)
        
    return out_topics

class VisContainer(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 30, 0)
        
    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'drawer') and self.drawer.isVisible():
            w = self.drawer.expanded_width if self.drawer.expanded else self.drawer.collapsed_width
            self.drawer.setGeometry(self.width() - w, 0, w, self.height())
            self.drawer.raise_()

class OWTopicInsights(OWWidget):
    name = "Topic Insights"
    description = "Topic Anatomy based on connected models."
    icon = "icons/topic_insights.svg" 
    priority = 65
    category = "Czech Journals"
    
    want_main_area = False
    resizing_enabled = True
    
    view_mode = Setting("CORPUS")
    top_words_limit = Setting(30)
    use_weighted = Setting(True)

    class Inputs:
        data = Input("Corpus", Corpus) if Corpus else None
        model_config = Input("Model Config", dict, auto_summary=False)

    class Outputs:
        topic_words = Output("Topic Words", Table)

    def __init__(self):
        super().__init__()
        self.corpus = None
        self.model_config = None
        self.worker = None
        self.current_article_idx = None
        self.global_topics = []
        self.matched_topics = []
        
        self.resize(1100, 600)

        self.controlArea.layout().setContentsMargins(8, 8, 8, 8)
        self.main_h_layout = QHBoxLayout()
        self.controlArea.layout().addLayout(self.main_h_layout)

        self.sidebar = QWidget()
        self.sidebar_layout = QVBoxLayout()
        self.sidebar_layout.setContentsMargins(0, 0, 8, 0)
        self.sidebar.setLayout(self.sidebar_layout)
        self.sidebar.setMinimumWidth(250)
        self.sidebar.setMaximumWidth(350)

        box_status = gui.widgetBox(self.sidebar, "Connection Status")
        self.lbl_corpus = QLabel("Corpus: <b>Disconnected</b>")
        self.lbl_model = QLabel("Model: <b>Disconnected</b>")
        box_status.layout().addWidget(self.lbl_corpus)
        box_status.layout().addWidget(self.lbl_model)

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
        
        gui.separator(box_mode)
        gui.spin(box_mode, self, "top_words_limit", 1, 500, step=1, 
                 label="Words from model:", callback=self.on_limit_changed)
        gui.checkBox(box_mode, self, "use_weighted", "Use weighted counts (probabilities)", callback=self.on_limit_changed)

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

        self.article_list = QListWidget()
        self.article_list.setSpacing(2)
        self.article_list.setStyleSheet("""
            QListWidget::item {
                padding: 5px;
                border-bottom: 1px solid #e5e7eb;
            }
            QListWidget::item:selected {
                background-color: #e0e7ff;
                color: #3730a3;
                font-weight: bold;
            }
        """)
        self.article_list.setWordWrap(True)
        self.article_list.currentRowChanged.connect(self.on_article_selected)
        self.article_list.setEnabled(self.view_mode == "ARTICLE")
        self.sidebar_layout.addWidget(self.article_list)

        self.main_h_layout.addWidget(self.sidebar)

        from Addons.Czech_journals.utils.theme import get_global_css
        self.vis_area = VisContainer()
        self.vis_layout = self.vis_area.layout
        
        self.browser = QTextBrowser()
        self.browser.setOpenExternalLinks(False)
        self.browser.document().setDefaultStyleSheet(get_global_css())
        self.vis_layout.addWidget(self.browser)
        
        from Addons.Czech_journals.widgets.universal_drawer import UniversalDrawer
        self.drawer = UniversalDrawer(self.vis_area)
        self.vis_area.drawer = self.drawer
        
        self.main_h_layout.addWidget(self.vis_area)
        self.drawer.hide()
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
            self.progressBarFinished()

    @Inputs.data
    def set_data(self, data):
        self.corpus = data
        self.article_list.clear()
        self.drawer.hide()
        
        if self.corpus and len(self.corpus) > 0:
            if self.current_article_idx is None or self.current_article_idx >= len(self.corpus):
                self.current_article_idx = 0
                
            all_vars = self.corpus.domain.variables + self.corpus.domain.metas
            var_names = [v.name for v in all_vars]
            
            def find_var(cands):
                for c in cands:
                    if c in var_names:
                        return all_vars[var_names.index(c)]
                lowers = [n.lower() for n in var_names]
                for c in cands:
                    if c.lower() in lowers:
                        return all_vars[lowers.index(c.lower())]
                return None

            self.var_title = find_var(['title', 'nadpis'])
            self.var_source = find_var(['source', 'zdroj', 'domain'])
            self.var_author = find_var(['author', 'autor', 'by'])
            self.var_date = find_var(['date_published', 'date', 'datum', 'published', 'time'])
            self.var_body = find_var(['full_content', 'filtered_content', 'text', 'content', 'body', 'obsah', 'clanek'])
            
            for i in range(len(self.corpus)):
                inst = self.corpus[i]
                val = inst[self.var_title] if self.var_title else None
                if val and not (isinstance(val, float) and __import__('math').isnan(val)) and str(val) != 'nan':
                    title = str(val)
                else:
                    title = f"Article {i+1}"
                    
                item = QListWidgetItem(title)
                item.setData(Qt.UserRole, i)
                self.article_list.addItem(item)
        else:
            self.current_article_idx = None
            
        self.update_status()

    @Inputs.model_config
    def set_model_config(self, config):
        if config != self.model_config:
            self.model_config = config
            self.global_topics = []
            self.update_status()

    def choose_random_article(self):
        if self.corpus and len(self.corpus) > 0:
            idx = __import__('random').randint(0, len(self.corpus) - 1)
            self.article_list.setCurrentRow(idx)
            
    def on_article_selected(self, row):
        if row >= 0:
            self.current_article_idx = row
            self.render_anatomy()

    def on_limit_changed(self):
        self.global_topics = []
        self.matched_topics = []
        if self.model_config and self.model_config.get("model_file"):
            self.fetch_global_topics()
            
    def on_mode_changed(self):
        self.view_mode = "CORPUS" if self.radio_corpus.isChecked() else "ARTICLE"
        self.btn_random.setEnabled(self.view_mode == "ARTICLE")
        self.article_list.setEnabled(self.view_mode == "ARTICLE")
        
        if self.view_mode == "CORPUS":
            self.drawer.hide()
            if not self.matched_topics and self.corpus and self.global_topics:
                self.update_corpus_matching()
            else:
                self.render_anatomy()
        else:
            if self.article_list.currentRow() >= 0:
                self.on_article_selected(self.article_list.currentRow())
            else:
                self.article_list.setCurrentRow(0)

    def get_cache_key(self, model_file):
        if not os.path.exists(model_file):
            return None
        file_name = os.path.basename(model_file)
        mtime = os.path.getmtime(model_file)
        raw_str = f"{file_name}_{mtime}_{self.top_words_limit}_{self.use_weighted}"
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
        
        self.progressBarInit()
            
        model_file = self.model_config.get("model_file")
        cache_key = self.get_cache_key(model_file)
        
        if cache_key:
            cache = self.load_cache()
            if cache_key in cache:
                self.global_topics = cache[cache_key].get("data", [])
                self.matched_topics = []
                self.update_corpus_matching()
                return

        if self.worker and self.worker.isRunning():
            self.worker.terminate()
            self.worker.wait()

        self.browser.setHtml(f"<h1>Processing Topics...</h1><p>Extracting global data from {self.model_config.get('model_name')} in the background. Please wait...</p>")

        self.worker = InsightWorker(model_config=self.model_config, top_words_limit=self.top_words_limit)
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
                
        self.matched_topics = []
        self.update_corpus_matching()


    def update_corpus_matching(self):
        if not self.corpus or not self.global_topics:
            self.matched_topics = self.global_topics
            self.render_anatomy()
            self.send_output_data()
            self.progressBarFinished()
            return
            
        self.matched_topics = compute_corpus_matching(self.corpus, self.global_topics, self.use_weighted)
        self.render_anatomy()
        self.send_output_data()
        self.progressBarFinished()

    def send_output_data(self):
        if not self.matched_topics:
            self.Outputs.topic_words.send(None)
            return
            
        max_words = 0
        for t in self.matched_topics:
            valid_words = [kw for kw in t.get("keywords", []) if kw.get("weight", 0) > 0]
            if len(valid_words) > max_words:
                max_words = len(valid_words)
                
        metas = [StringVariable("Topic")]
        for i in range(1, max_words + 1):
            metas.append(StringVariable(f"Word {i}"))
            
        domain = Domain([], metas=metas)
        
        data_metas = []
        for t in self.matched_topics:
            tname = t.get("name", "Unknown")
            valid_words = [kw for kw in t.get("keywords", []) if kw.get("weight", 0) > 0]
            
            row = [tname]
            for kw in valid_words:
                row.append(f"{kw['word']}, {round(kw['weight'], 4)}")
                
            while len(row) < max_words + 1:
                row.append("")
                
            data_metas.append(row)
            
        if data_metas:
            import numpy as np
            M = np.array(data_metas, dtype=object)
            table = Table.from_numpy(domain, np.empty((len(data_metas), 0)), metas=M)
        else:
            table = Table.from_list(domain, [])
            
        self.Outputs.topic_words.send(table)

    def render_anatomy(self):
        if not self.global_topics:
            return
            
        topics_to_render = []
        
        if self.view_mode == "CORPUS":
            topics_to_render = self.matched_topics if self.matched_topics else self.global_topics
        else:
            if not self.corpus or self.current_article_idx is None:
                self.render_empty("Please connect a Corpus to view Article-level anatomy.")
                return
                
            doc = self.corpus[self.current_article_idx]
            
            article_topics = []
            for meta in self.corpus.domain.metas:
                if meta.name in ("TOPICS", "topics_json", "topics"):
                    val = doc[meta]
                    if val and not str(val) == "nan":
                        try:
                            article_topics = json.loads(str(val))
                        except:
                            pass
                    break
                    
            inst = self.corpus[self.current_article_idx]
            val = inst[self.var_title] if self.var_title else None
            if val and not (isinstance(val, float) and __import__('math').isnan(val)) and str(val) != 'nan':
                title = str(val)
            else:
                title = f"Article {self.current_article_idx+1}"
                
            self.drawer.render_from_corpus(
                inst, 
                self.var_title, 
                self.var_source, 
                self.var_author, 
                self.var_date, 
                self.var_body, 
                title
            )
            
            self.drawer.show()
            self.drawer.update_geometry()
            
            if not article_topics:
                self.render_empty(f"No topics found for the selected article. Did you run Topic Map Labeler on this corpus first?")
                return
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

        html = "<table style='border-collapse: collapse; width: 100%; border: 1px solid #e2e8f0;'>"
        html += "<tr style='background-color: #334155; color: white;'><th width='30%' style='padding: 10px; text-align: left;'>Topic</th><th style='padding: 10px; text-align: left;'>Keywords</th></tr>"
        
        for idx, topic in enumerate(topics_to_render):
            name = topic.get("name", "Unknown")
            prob = topic.get("prob")
            
            row_bg = "#f1f5f9" if idx % 2 == 0 else "#ffffff"
            
            topic_col = f"<div class='topic-name' style='background: transparent; font-weight: bold;'>{name}</div>"
            if self.view_mode == "ARTICLE" and prob is not None:
                topic_col += f"<div class='topic-prob'>Weight: {(prob * 100):.1f}%</div>"
                
            keywords_html = ""
            for kw in topic.get("keywords", []):
                word = kw.get("word", "")
                weight = kw.get("weight", 0)
                keywords_html += f"<span class='keyword-box'>{word} <span class='keyword-weight'>({weight:.2f})</span></span>"
                
            html += f"<tr style='background-color: {row_bg}; border-bottom: 1px solid #e2e8f0;'><td style='padding: 10px; vertical-align: top;'>{topic_col}</td><td style='padding: 10px; vertical-align: top;'>{keywords_html}</td></tr>"
            
        html += "</table>"
        self.browser.setHtml(html)

    def on_worker_error(self, err):
        self.progressBarFinished()
        self.browser.setHtml(f"<h1>Error Occurred</h1><pre style='color:red'>{err}</pre><p>Check PLAYGROUND/datadump/insights_debug.txt for more details.</p>")
        QMessageBox.critical(self, "Error", f"An error occurred while extracting topics.\nPlease check the UI window for details.")
