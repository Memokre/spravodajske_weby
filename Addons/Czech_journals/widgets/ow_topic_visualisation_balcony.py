import json
import random
from AnyQt.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QListWidget, QListWidgetItem, QLabel, QSizePolicy, QScrollArea, QTextBrowser, QFrame)
from AnyQt.QtGui import QPainter, QColor, QFont, QFontMetrics, QPainterPath, QPen
from AnyQt.QtCore import Qt, QRectF
from Orange.widgets import gui
from Orange.widgets.widget import OWWidget, Input
try:
    from orangecontrib.text.corpus import Corpus
except ImportError:
    Corpus = None
from .topic_balcony_diagram.balcony_diagram import BalconyDiagram

class VisContainer(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        
    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, 'drawer') and self.drawer.isVisible():
            w = self.drawer.expanded_width if self.drawer.expanded else self.drawer.collapsed_width
            self.drawer.setGeometry(self.width() - w, 0, w, self.height())
            self.drawer.raise_()

class OWTopicVisualisationBalcony(OWWidget):
    name = "Topic Balcony Diagram"
    description = "Visualizes article topic distributions as a stylish stacked bar."
    icon = "icons/balcony_diagram.svg"
    priority = 160
    category = "Czech Journals"
    
    want_main_area = False
    resizing_enabled = True

    class Inputs:
        data = Input("Corpus", Corpus) if Corpus else None

    def __init__(self):
        try:
            self._init_impl()
        except Exception as e:
            import traceback, os
            os.makedirs(r'C:\Users\tomas\Desktop\Orange_datamining\PLAYGROUND\datadump', exist_ok=True)
            with open(r'C:\Users\tomas\Desktop\Orange_datamining\PLAYGROUND\datadump\balcony_error.txt', 'w') as f:
                f.write(traceback.format_exc())
            raise

    def _init_impl(self):
        super().__init__()
        self.corpus = None
        self.resize(1100, 600)

        # Clear default layout margins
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
        
        self.btn_random = QPushButton("Choose Random Article")
        self.btn_random.setStyleSheet("""
            QPushButton {
                background-color: #3B82F6;
                color: white;
                font-size: 10pt;
                font-weight: bold;
                padding: 12px;
                border: none;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #2563EB;
            }
            QPushButton:pressed {
                background-color: #1D4ED8;
                padding-top: 14px;
                padding-bottom: 10px;
            }
        """)
        self.btn_random.setCursor(Qt.PointingHandCursor)
        self.btn_random.clicked.connect(self.select_random)
        self.sidebar_layout.addWidget(self.btn_random)
        
        # Scrollable list of articles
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
        self.article_list.currentRowChanged.connect(self.on_article_selected)
        self.sidebar_layout.addWidget(self.article_list)

        # --- CENTER AREA (Visualization) ---
        self.vis_area = VisContainer()
        self.vis_layout = self.vis_area.layout
        
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QScrollArea.NoFrame)
        self.scroll_area.setStyleSheet("background-color: transparent;")
        
        self.balcony = BalconyDiagram()
        self.balcony.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.balcony.setMinimumWidth(400)
        
        self.scroll_area.setWidget(self.balcony)
        self.vis_layout.addWidget(self.scroll_area)
        
        self.lbl_empty = QLabel("No article selected or no data available.")
        self.lbl_empty.setAlignment(Qt.AlignCenter)
        self.lbl_empty.setStyleSheet("color: #9ca3af; font-size: 14pt;")
        self.vis_layout.addWidget(self.lbl_empty)
        
        # --- DRAWER OVERLAY ---
        self.drawer = QFrame(self.vis_area)
        self.vis_area.drawer = self.drawer
        self.drawer.expanded = False
        self.drawer.expanded_width = 400
        self.drawer.collapsed_width = 30
        self.drawer.setStyleSheet("background-color: white; border-left: 1px solid #cbd5e1;")
        
        self.drawer_layout = QHBoxLayout(self.drawer)
        self.drawer_layout.setContentsMargins(0, 0, 0, 0)
        self.drawer_layout.setSpacing(0)
        
        self.btn_drawer_toggle = QPushButton("S\nH\nO\nW\n \nA\nR\nT\nI\nC\nL\nE")
        self.btn_drawer_toggle.setFixedWidth(30)
        self.btn_drawer_toggle.setCursor(Qt.PointingHandCursor)
        self.btn_drawer_toggle.setStyleSheet("""
            QPushButton {
                background-color: #f1f5f9;
                border: none;
                border-right: 1px solid #cbd5e1;
                font-weight: bold;
                color: #475569;
                padding-top: 10px;
            }
            QPushButton:hover { background-color: #e2e8f0; }
        """)
        self.drawer_layout.addWidget(self.btn_drawer_toggle)
        
        self.drawer_content = QWidget()
        self.drawer_content_layout = QVBoxLayout(self.drawer_content)
        self.drawer_content_layout.setContentsMargins(15, 15, 15, 15)
        
        self.lbl_article_title = QLabel("Title")
        self.lbl_article_title.setStyleSheet("font-size: 14pt; font-weight: bold; color: #1e293b; border: none;")
        self.lbl_article_title.setWordWrap(True)
        self.drawer_content_layout.addWidget(self.lbl_article_title)
        
        self.lbl_article_meta = QLabel("Source | Author | Date")
        self.lbl_article_meta.setStyleSheet("font-size: 10pt; color: #64748b; margin-bottom: 10px; border: none;")
        self.lbl_article_meta.setWordWrap(True)
        self.drawer_content_layout.addWidget(self.lbl_article_meta)
        
        self.txt_article_body = QTextBrowser()
        self.txt_article_body.setStyleSheet("""
            QTextBrowser {
                background-color: #f8fafc;
                border: 1px solid #e2e8f0;
                border-radius: 4px;
                padding: 10px;
                font-family: Arial, sans-serif;
                font-size: 11pt;
                color: #334155;
            }
        """)
        self.drawer_content_layout.addWidget(self.txt_article_body)
        
        self.drawer_layout.addWidget(self.drawer_content)
        self.drawer_content.hide()
        
        def toggle_drawer():
            self.drawer.expanded = not self.drawer.expanded
            if self.drawer.expanded:
                self.drawer_content.show()
                self.btn_drawer_toggle.setText("H\nI\nD\nE")
            else:
                self.drawer_content.hide()
                self.btn_drawer_toggle.setText("S\nH\nO\nW\n \nA\nR\nT\nI\nC\nL\nE")
            
            w = self.drawer.expanded_width if self.drawer.expanded else self.drawer.collapsed_width
            self.drawer.setGeometry(self.vis_area.width() - w, 0, w, self.vis_area.height())
            self.drawer.raise_()

        self.btn_drawer_toggle.clicked.connect(toggle_drawer)
        self.main_h_layout.addWidget(self.sidebar, stretch=1)
        self.main_h_layout.addWidget(self.vis_area, stretch=3)
        self.scroll_area.hide()
        self.drawer.hide()

    @Inputs.data
    def set_data(self, data):
        self.corpus = data
        self.article_list.clear()
        self.drawer.hide()
        
        if not self.corpus or len(self.corpus) == 0:
            self.scroll_area.hide()
            self.lbl_empty.show()
            return
            
        all_vars = self.corpus.domain.variables + self.corpus.domain.metas
        var_names = [v.name for v in all_vars]
        
        def find_var(cands):
            for c in cands:
                if c in var_names: return all_vars[var_names.index(c)]
            lowers = [n.lower() for n in var_names]
            for c in cands:
                if c.lower() in lowers: return all_vars[lowers.index(c.lower())]
            return None

        self.var_title = find_var(['title', 'nadpis'])
        self.var_topics_json = find_var(['topics_json'])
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
            
        self.select_random()

    def select_random(self):
        if self.article_list.count() > 0:
            idx = random.randint(0, self.article_list.count() - 1)
            self.article_list.setCurrentRow(idx)

    def on_article_selected(self, row):
        if not self.corpus or row < 0:
            return
            
        item = self.article_list.item(row)
        corpus_idx = item.data(Qt.UserRole)
        inst = self.corpus[corpus_idx]
        
        title = item.text()
        
        def get_val(var, fallback):
            if var:
                val = inst[var]
                if not (isinstance(val, float) and __import__('math').isnan(val)):
                    str_val = var.str_val(val)
                    if str_val != "nan" and str_val != "Unknown":
                        return str_val
            return fallback

        source = get_val(self.var_source, "Unknown Source")
        author = get_val(self.var_author, "Unknown Author")
        date = get_val(self.var_date, "Unknown Date")
        body = get_val(self.var_body, "No text available.")
        
        self.lbl_article_title.setText(title)
        self.lbl_article_meta.setText(f"{source} | {author} | {date}")
        self.txt_article_body.setPlainText(body)
        self.drawer.show()
        
        w = self.drawer.expanded_width if self.drawer.expanded else self.drawer.collapsed_width
        self.drawer.setGeometry(self.vis_area.width() - w, 0, w, self.vis_area.height())
        self.drawer.raise_()
        
        topics_json_str = get_val(self.var_topics_json, "[]")
            
        if topics_json_str == "[]" or not topics_json_str:
            self.scroll_area.hide()
            self.lbl_empty.setText("This article has no assigned topics.")
            self.lbl_empty.show()
        else:
            self.lbl_empty.hide()
            self.balcony.set_data(title, topics_json_str)
            self.scroll_area.show()
