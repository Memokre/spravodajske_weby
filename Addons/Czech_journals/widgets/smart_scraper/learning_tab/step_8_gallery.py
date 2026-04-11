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
        self.main_layout.addWidget(QLabel("Review the results. Use <b>Block</b> to blacklist junk paths or <b>Customize</b> for specific layouts."))
        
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
            card = QFrame()
            card.setFrameShape(QFrame.StyledPanel)
            
            # Find the best result for this category
            # If multiple articles were tested, we look for any success
            res = None
            for url in urls:
                candidate = results_by_url.get(clean_url(url))
                if candidate:
                    res = candidate
                    # If we found one WITH an author, we stop looking
                    if res.get('author') and res.get('author') != "N/A":
                        break
            
            status = "✓ SUCCESS"
            color = "#4CAF50" # Green
            
            if not res or len(res.get('body', res.get('full_content', ''))) < 100:
                status = "✗ FAILED (Content Missing)"
                color = "#f44336" # Red
            elif not res.get('author') or res.get('author') == "N/A":
                status = "⚠ AUTHOR MISSING (Using Fallback)"
                color = "#FF9800" # Orange
                res['author'] = source_name
            
            # Apply Date Fallback if missing
            if not res.get('date') or res.get('date') == "N/A":
                res['date'] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            
            card.setStyleSheet(f"background-color: white; margin-bottom: 10px; border: 2px solid {color}; border-radius: 5px;")
            cvbox = QVBoxLayout(card)
            header = QLabel(f"<b>{status} | Category: {category}</b>")
            header.setStyleSheet(f"color: white; background-color: {color}; padding: 5px;")
            cvbox.addWidget(header)
            
            if res:
                content = res.get('body', res.get('full_content', ''))
                cvbox.addWidget(QLabel(f"<b>Title:</b> {res.get('title')}<br><b>Author:</b> {res.get('author')}<br><b>Date:</b> {res.get('date')}"))
                body = QTextEdit()
                body.setPlainText(content[:500] + "...")
                body.setReadOnly(True); body.setMinimumHeight(100); body.setMaximumHeight(150); body.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
                body.setStyleSheet("QTextEdit { border: 1px solid #eee; background-color: #fafafa; } QScrollBar:vertical { width: 8px; background: #f0f0f0; } QScrollBar::handle:vertical { background: #ccc; border-radius: 4px; }")
                cvbox.addWidget(body)
            else:
                cvbox.addWidget(QLabel(f"No successful data found for category: {category}"))
            
            # Action button for this category
            btn_row_card = QHBoxLayout()
            
            btn_block = QPushButton("Block this Path")
            btn_block.setStyleSheet("color: #f44336;")
            btn_block.clicked.connect(lambda chk, c=category: self.parent.on_block_path_from_gallery(c))
            btn_row_card.addWidget(btn_block)
            
            cvbox.addLayout(btn_row_card)
            self.vbox.addWidget(card)
            
        self.vbox.addStretch()
