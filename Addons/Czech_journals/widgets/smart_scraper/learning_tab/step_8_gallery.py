from AnyQt.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QFrame, QTextEdit, QLineEdit
from AnyQt.QtCore import Qt
from AnyQt.QtGui import QColor
from urllib.parse import urlparse
from datetime import datetime

class StepGallery(QWidget):
    def __init__(self, parent):
        super().__init__()
        self.parent = parent
        self.main_layout = QVBoxLayout(self)
        self.main_layout.addWidget(QLabel("<h2>STEP 8: Final Review</h2>"))
        self.main_layout.addWidget(QLabel("Review the results below. Separate cards are shown for each tested article."))
        
        # Name input for the source
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("Source Friendly Name (e.g., iDnes News)")
        self.main_layout.addWidget(QLabel("<b>Give this profile a name:</b>"))
        self.main_layout.addWidget(self.name_input)
        
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.container = QWidget()
        self.vbox = QVBoxLayout(self.container)
        self.scroll.setWidget(self.container)
        self.main_layout.addWidget(self.scroll)
        
        # Combined Action Row: Back and Save
        btn_row = QHBoxLayout()
        self.btn_back = QPushButton("< Back to Settings", clicked=lambda: self.parent.go_to(6))
        self.btn_back.setStyleSheet("padding: 10px;")
        btn_row.addWidget(self.btn_back)
        
        self.btn_save = QPushButton("Looks Good - Save Profile")
        self.btn_save.setStyleSheet("padding: 15px; background-color: #4CAF50; color: white; font-weight: bold;")
        self.btn_save.clicked.connect(self.parent.on_save_all)
        btn_row.addWidget(self.btn_save)
        self.main_layout.addLayout(btn_row)

    def populate(self, test_map, articles):
        """Displays every tested article as a separate card, grouped by category."""
        # Clear previous
        for i in reversed(range(self.vbox.count())):
            it = self.vbox.itemAt(i)
            if it and it.widget(): it.widget().setParent(None)
            
        def clean_url(u):
            if not isinstance(u, str): return ""
            return u.split('?')[0].rstrip('/')
            
        results_by_url = {clean_url(a['url']): a for a in articles}
        
        if self.parent.step_finalize.name_input.text():
            self.name_input.setText(self.parent.step_finalize.name_input.text())
        
        source_name = self.name_input.text() or "Unknown Source"
        
        for category, urls in test_map.items():
            # Section Header for the Category/Prefix
            cat_header = QLabel(f"<h3>Folder: {category}</h3>")
            cat_header.setStyleSheet("color: #1976D2; margin-top: 10px; border-bottom: 1px solid #ddd;")
            self.vbox.addWidget(cat_header)
            
            for url in urls:
                res = results_by_url.get(clean_url(url))
                
                card = QFrame()
                card.setFrameShape(QFrame.StyledPanel)
                cvbox = QVBoxLayout(card)
                
                status = "✓ SUCCESS"
                color = "#4CAF50" # Green
                
                body_content = ""
                if res:
                    body_content = res.get('body', res.get('full_content', '')) or ""

                if not res or len(body_content) < 100:
                    status = "✗ FAILED (Content Missing)"
                    color = "#f44336" # Red
                elif res.get('author_fallback') or res.get('date_fallback'):
                    status = "⚠ FALLBACK USED"
                    color = "#FF9800" # Orange
                
                card.setStyleSheet(f"background-color: white; margin-bottom: 8px; border: 1px solid {color}; border-left: 5px solid {color}; border-radius: 4px;")
                
                header = QLabel(f"<b>{status}</b> | {url}")
                header.setStyleSheet(f"color: {color}; font-size: 9pt;")
                cvbox.addWidget(header)
                
                if res:
                    # Metadata summary
                    meta_layout = QHBoxLayout()
                    
                    title_box = QVBoxLayout()
                    title_box.addWidget(QLabel("<b>Title:</b>"))
                    title_box.addWidget(QLabel(res.get('title', 'N/A')))
                    meta_layout.addLayout(title_box, 2)
                    
                    auth_box = QVBoxLayout()
                    auth_box.addWidget(QLabel("<b>Author:</b>"))
                    auth_lbl = QLabel(res.get('author', 'N/A'))
                    if res.get('author_fallback'): auth_lbl.setStyleSheet("color: #E65100; font-weight: bold;")
                    auth_box.addWidget(auth_lbl)
                    meta_layout.addLayout(auth_box, 1)
                    
                    date_box = QVBoxLayout()
                    date_box.addWidget(QLabel("<b>Date:</b>"))
                    date_lbl = QLabel(res.get('date', 'N/A'))
                    if res.get('date_fallback'): date_lbl.setStyleSheet("color: #E65100; font-weight: bold;")
                    date_box.addWidget(date_lbl)
                    meta_layout.addLayout(date_box, 1)
                    
                    cvbox.addLayout(meta_layout)
                    
                    # Content snippet
                    body = QTextEdit()
                    body.setPlainText(body_content[:400] + "...")
                    body.setReadOnly(True); body.setMaximumHeight(100)
                    body.setStyleSheet("QTextEdit { border: 1px solid #eee; background-color: #fafafa; font-size: 9pt; }")
                    cvbox.addWidget(body)
                else:
                    cvbox.addWidget(QLabel("No data returned for this article."))
                
                self.vbox.addWidget(card)
            
        self.vbox.addStretch()
